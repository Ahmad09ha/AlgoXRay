"""Canonical execution model for the existing declarative input domain.

The persisted V1/V2 formats remain unchanged. All runtime consumers resolve
field extents and dependent value ranges through this module; constructor
policies select values, never reinterpret constraints. A compiled plan owns
a private snapshot of its manifest and indexes incoming relations once.
No source/AI supplied executable predicates are accepted.
"""
from dataclasses import dataclass
from copy import deepcopy
from .v4_domain_shapes import (
    word_extents, word_valid, matrix_binary, matrix_valid, positive_decimal_steps,
    flow_fields, flow_peak, flow_rows, decimal_bounds,
)

FLAGS=("sorted","descending","unique")
ELEMENT_BOUNDS=("min_from","max_from","max_from_factor")

def legacy_body(m):
    # Edge lists have their own validator (v4_domain_graph); the legacy body
    # keeps every other field exactly as before. R6: record blocks likewise (v4_records).
    graph={f["name"] for f in m["fields"] if f.get("kind") in ("edges","records")}
    # R7: "allowed" (ints) and "char_counts" (word) are checked by the V2 runtime as well.
    body={**{k:v for k,v in m.items() if k not in ("schema_version","repeat","relations","fields","constraints")},
            "fields":[{k:v for k,v in f.items() if k not in FLAGS + ELEMENT_BOUNDS + ("source_max","allowed") and not (f["kind"]=="word" and k in ("length_from","separator","required_groups","exclude_repeated_token","decimal_min","decimal_max","declared_max","char_counts","subsequence_of")) and not (f["kind"]=="matrix" and k=="ones") and not (f["kind"]=="int" and k in ("positive_steps_from","flow_role","declared_max"))} for f in m["fields"] if f["name"] not in graph]}
    if graph:body["lines"]=[row for row in m["lines"] if not set(row)&graph]
    return body

def _scalar_interval(f,values,incoming):
    low,high=f["min"],f["max"]
    if "positive_steps_from" in f:
        high=min(high,positive_decimal_steps(values[f["positive_steps_from"]]))
    for r in incoming:
        op=r["op"]
        if op=="ne":continue  # R7: a single excluded value, see excluded()
        x=values[r["left"]]+r.get("offset",0)
        if op in ("le","lt","eq"):low=max(low,x+(op=="lt"))
        if op in ("ge","gt","eq"):high=min(high,x-(op=="gt"))
    return low,high

def excluded(values,incoming):
    """R7: the values that "ne" relations forbid for this scalar (left + offset != right)."""
    return frozenset(values[r["left"]]+r.get("offset",0) for r in incoming if r["op"]=="ne")

def avoid(value,lo,hi,exclude):
    """The nearest value in [lo, hi] outside `exclude` (value itself when allowed); None if none."""
    if not exclude:return value
    for step in range(len(exclude)+1):
        for v in (value+step,value-step):
            if lo<=v<=hi and v not in exclude:return v
    return None

def bounds(m,f,values):
    return _scalar_interval(f,values,(r for r in m.get("relations",[]) if r["right"]==f["name"]))

def word_bounds(field,values):
    if "length_from" not in field:return word_extents(field)
    v=values[field["length_from"]]
    n=len(v) if type(v) is str else v
    return n,n

def element_bounds(field,values):
    low,high=field["min"],field["max"]
    if "min_from" in field:low=max(low,values[field["min_from"]])
    if "max_from" in field:high=min(high,values[field["max_from"]]*field.get("max_from_factor",1))
    return low,high

def dimension(f,axis,c):
    # R6: "n-1 integers" is length_from n with length_offset -1.
    return f[axis] if axis in f else c[f[axis+"_from"]]+f.get(axis+"_offset",0)

def declared_view(manifest):
    """R6, owner decision "separate limits": the manifest an INPUT is judged by.

    A generation cap (max below declared_max, on a size field or the repeat
    count) bounds only what the generator makes; samples, student and
    reference inputs and prepared tests are legal up to the statement's
    declared maximum. Only what declared_max records is restored, plus the
    edge endpoint range, which is derived from the vertex count alone. A bound
    lowered to follow a cap without a record of its source value (an element
    bound by a capped n, a dependent word length) stays at the cap: the input
    domain may stay narrower than the statement there, never wider. A repeat
    total (sum over test cases) is kept and still checked. Without caps the
    manifest itself is returned.
    """
    fields=manifest.get("fields") if type(manifest) is dict else None
    repeat=manifest.get("repeat") if type(manifest) is dict else None
    if type(fields) is not list or not (any(type(f) is dict and "declared_max" in f for f in fields)
                                        or (type(repeat) is dict and "declared_max" in repeat)):
        return manifest
    m=deepcopy(manifest)
    for f in m["fields"]:
        if "declared_max" in f:f["max"]=f.pop("declared_max")
    if type(m.get("repeat")) is dict and "declared_max" in m["repeat"]:m["repeat"]["max"]=m["repeat"].pop("declared_max")
    by_name={f["name"]:f for f in m["fields"]}
    for f in m["fields"]:
        parent=by_name.get(f.get("vertices_from")) if f.get("kind")=="edges" else None
        if parent and parent.get("kind")=="int":f["min"]=f.get("base",1);f["max"]=f.get("base",1)+parent["max"]-1
    return m

def source_view(manifest):
    """declared_view plus every bound lowered to follow a cap at its recorded source value (source_max).

    Only for telling a capacity limit from an illegal value: an input legal here but
    not under declared_view is legal for the statement and above the worker capacity.
    It never admits an input. Without lowered bounds the declared view is returned.
    """
    m=declared_view(manifest)
    def lowered(f):
        return "source_max" in f or any(type(c) is dict and "source_max" in c for c in (f.get("columns") or []) if f.get("kind")=="records")
    if type(m) is not dict or not any(type(f) is dict and lowered(f) for f in m.get("fields") or []):return m
    m=deepcopy(m)
    for f in m["fields"]:
        if "source_max" in f:f["max"]=f.pop("source_max")
        if f.get("kind")=="records":
            for c in f["columns"]:
                if "source_max" in c:c["max"]=c.pop("source_max")
            f["min"],f["max"]=min(c["min"] for c in f["columns"]),max(c["max"] for c in f["columns"])
    return m

@dataclass(frozen=True)
class Extent:
    """Resolved field interval and shape at a particular prefix of input."""
    lo:int
    hi:int
    length:int|None=None
    rows:int|None=None
    cols:int|None=None
    decimal:tuple[int,int]|None=None
    columns:tuple|None=None
    exclude:frozenset|None=None  # R7: values "ne" relations forbid for a scalar
    relations:tuple|None=None    # R7: row relations generation applies (declared and implied)
    source:str|None=None         # R7: the word a subsequence is drawn from

class DomainRuntime:
    """Internal plan; callers must pass an admitted manifest.

    This is not a replacement for static schema/constructibility/capacity
    admission. Validation of all concrete values remains mandatory.
    With declared=True concrete inputs are judged by declared_view (the
    statement's limits); construction always uses the generation caps.
    """
    def __init__(self,manifest,*,declared=False,generation=True):
        view=declared_view(manifest) if declared else manifest
        self._manifest=deepcopy(view)
        self._base=legacy_body(self._manifest)
        from .v4_domain_adapter import project_simple_v2
        # A capped manifest never took the composed path; its declared view keeps the same validator.
        self._composed=project_simple_v2(self._manifest) if view is manifest else None
        self.fields=tuple(self._manifest["fields"])
        self.repeat=self._manifest.get("repeat")
        self.flow=flow_fields(self._manifest)
        from .v4_domain_constraints import compile_constraints
        self.constraints=compile_constraints(self._manifest)
        self.edges=tuple(f for f in self.fields if f["kind"]=="edges")
        # Fields with their own validator, outside the legacy body: edge lists and record blocks.
        self._edge_names=frozenset(f["name"] for f in self.fields if f["kind"] in ("edges","records"))
        if self.edges:
            from .v4_domain_graph import implied_predicates
            from .v4_domain_constraints import field_env
            from .v4_domain_expr import compile_pred
            env=field_env(self.fields)
            self.constraints=tuple(self.constraints)+tuple(compile_pred(p,env) for f in self.edges for p in implied_predicates(f))
        self._incoming={f["name"]:[] for f in self.fields}
        for r in self._manifest.get("relations",[]):self._incoming[r["right"]].append(r)
        # R7: the constructor avoids values that have no legal completion (generation_plan);
        # empty for every manifest whose prefix proof holds as declared, and never used to validate.
        self._generation={};self._rows={}
        # Boundary judgements (generation=False) use the declared bounds only.
        if generation and not declared and (self._manifest.get("relations") or any(f["kind"]=="records" and f.get("relations") for f in self.fields)):
            from .v4_domain_proof import generation_bounds
            try:plan=generation_bounds(list(self.fields),self._manifest.get("relations",[]))
            except (ValueError,KeyError):plan={}
            if plan:
                self._generation=plan["bounds"];self._rows=plan["rows"]
                for r in plan["relations"]:self._incoming[r["right"]].append(r)

    def resolve(self,f,values):
        kind=f["kind"];lo,hi=f["min"],f["max"]
        if kind=="edges":
            from .v4_domain_graph import edge_count
            n=values[f["vertices_from"]];base=f.get("base",1)
            return Extent(base,base+n-1,rows=edge_count(f,values),cols=n)
        if kind=="records":
            from .v4_records import row_count,column_bounds
            columns=column_bounds(f,values)
            if f["name"] not in self._rows:
                return Extent(lo,hi,rows=row_count(f,values),columns=columns)
            # R7: the generation plan narrows columns by the values drawn so far (x <= n-1 in
            # "1 <= x < y <= n") and adds the implied relations between columns of a row.
            names=[c["name"] for c in f["columns"]];bounds=[list(x) for x in columns]
            for j,c in enumerate(f["columns"]):
                g=self._generation.get(c["name"])
                if g:bounds[j]=[max(bounds[j][0],g[0]),min(bounds[j][1],g[1])]
            inner=[]
            for r in self._rows[f["name"]]:
                if r["left"] in names:inner.append(r);continue
                x=values[r["left"]]+r.get("offset",0);j=names.index(r["right"])
                if r["op"]=="le":bounds[j][0]=max(bounds[j][0],x)
                if r["op"]=="ge":bounds[j][1]=min(bounds[j][1],x)
            return Extent(lo,hi,rows=row_count(f,values),columns=tuple(map(tuple,bounds)),relations=tuple(f["relations"])+tuple(inner))
        if kind=="int":
            lo,hi=_scalar_interval(f,values,self._incoming[f["name"]])
            if f["name"] in self._generation:
                lo,hi=max(lo,self._generation[f["name"]][0]),min(hi,self._generation[f["name"]][1])
            # Graph size constraints must shape scalar draws before allocating
            # edges. In particular n=1 implies m=0 for a simple graph.
            from .v4_domain_graph import count_interval,vertex_interval,GraphInfeasible
            for edge in self.edges:
                if edge.get("tree"):continue
                name=f["name"];vertex=edge["vertices_from"];count=edge.get("count_from")
                if count==name:
                    if vertex in values:
                        lower,upper=count_interval(edge,values[vertex])
                    else:
                        parent=next(x for x in self.fields if x["name"]==vertex)
                        lower=count_interval(edge,parent["min"])[0]
                        upper=count_interval(edge,parent["max"])[1]
                    lo,hi=max(lo,lower),min(hi,upper)
                elif vertex==name:
                    if count in values:mlo=mhi=values[count]
                    elif count:
                        target=next(x for x in self.fields if x["name"]==count)
                        mlo,mhi=target["min"],target["max"]
                    else:mlo=mhi=edge["count"]
                    lo,hi=vertex_interval(edge,lo,hi,mlo,mhi)
            if lo>hi:raise GraphInfeasible("No feasible graph edge count for selected vertex count")
            if any(r["op"]=="ne" for r in self._incoming[f["name"]]):
                return Extent(lo,hi,exclude=excluded(values,self._incoming[f["name"]]))
        elif kind=="word":
            lo,hi=word_bounds(f,values)
            if "subsequence_of" in f:
                return Extent(lo,hi,source=values[f["subsequence_of"]])
            return Extent(lo,hi,decimal=decimal_bounds(f) if "decimal_min" in f else None)
        elif kind=="ints":
            lo,hi=element_bounds(f,values)
            return Extent(lo,hi,length=dimension(f,"length",values))
        elif kind=="matrix":
            return Extent(lo,hi,rows=dimension(f,"rows",values),cols=dimension(f,"cols",values))
        return Extent(lo,hi)

    def validate_body(self,c):
        # Keep legacy structural/type checks and error behavior, but reuse the
        # normalized schema instead of rebuilding it for each repeated row.
        from .v4_contracts import validate_case as legacy_validate
        legacy_validate(self._base,{k:v for k,v in c.items() if k not in self._edge_names} if self._edge_names and type(c) is dict else c)
        if self._edge_names and (type(c) is not dict or not self._edge_names<=set(c)):raise ValueError("Wrong case fields")
        for f in self.fields:
            name=f["name"];v=c[name];d=self.resolve(f,c)
            if f["kind"]=="edges":
                from .v4_domain_graph import check_edges
                check_edges(f,v,c)
            elif f["kind"]=="records":
                from .v4_records import check_records
                check_records(f,v,c)
            elif f["kind"]=="ints":
                if any(not d.lo<=item<=d.hi for item in v):raise ValueError("Element bound violated: "+name)
                if f.get("sorted") and any(a>b for a,b in zip(v,v[1:])):raise ValueError("List must be non-decreasing: "+name)
                if f.get("descending") and any(a<b for a,b in zip(v,v[1:])):raise ValueError("List must be non-increasing: "+name)
                if f.get("unique") and len(set(v))!=len(v):raise ValueError("List must be unique: "+name)
                if "allowed" in f:
                    from .v4_value_sets import allowed_ok
                    if not all(allowed_ok(f["allowed"],x) for x in v):raise ValueError("Element value not allowed: "+name)
            elif f["kind"]=="matrix":
                if not matrix_valid(f,v):raise ValueError("Matrix ones count violated: "+name)
            elif f["kind"]=="word":
                if not word_valid(f,v):
                    raise ValueError(("Exact decimal range violated: " if "decimal_min" in f else "Separated word syntax violated: " if "separator" in f else "Repeated-token-only word forbidden: " if "exclude_repeated_token" in f else "Required word group missing: ")+name)
                if "length_from" in f and not d.lo<=len(v)<=d.hi:raise ValueError("Dependent word length violated: "+name)
                if "char_counts" in f:
                    from .v4_value_sets import counts_ok
                    if not counts_ok(f,v):raise ValueError("Character count violated: "+name)
                if "subsequence_of" in f:
                    from .v4_value_sets import is_subsequence
                    if not is_subsequence(v,c[f["subsequence_of"]]):raise ValueError("Not a subsequence of %s: %s"%(f["subsequence_of"],name))
            elif f["kind"]=="int" and (not d.lo<=v<=d.hi or (d.exclude and v in d.exclude)):raise ValueError("Scalar relation violated: "+name)
        if self.constraints:
            from .v4_domain_constraints import check
            check(self.constraints,self.fields,c)
        return c

    def validate(self,c):
        if self._composed is not None:return self._composed.validate(c)
        if self.repeat is None:return self.validate_body(c)
        if type(c) is not dict or set(c)!={"t","cases"} or type(c["t"]) is not int or type(c["cases"]) is not list:
            raise ValueError("Repeated case requires t and cases")
        if c["t"]!=len(c["cases"]) or not self.repeat["min"]<=c["t"]<=self.repeat["max"]:
            raise ValueError("Invalid repeated case count")
        for item in c["cases"]:self.validate_body(item)
        total=self.repeat.get("total")
        for item in (total if type(total) is list else [total] if total else []):
            of=item["of"]
            if sum(x[of] if type(x[of]) is int else len(x[of]) for x in c["cases"])>item["max"]:
                raise ValueError("Repeated total exceeds its bound")
        if self.flow:flow_peak(self._manifest,c["cases"])
        return c

    def serialize(self,c):
        if self._composed is not None:return self._composed.serialize(c)
        from .v4_contracts import _format_body
        from .v4_isolation import MAX_INPUT
        self.validate(c)
        layout={"lines":self._manifest["lines"],"fields":self._base["fields"]} if self._edge_names else self._base
        if self.repeat is None:s=_format_body(layout,c,self._edge_names)
        else:s=str(c["t"])+"\n"+"".join(_format_body(layout,x,self._edge_names) for x in c["cases"])
        if len(s.encode("utf-8"))>MAX_INPUT:raise ValueError("Input too large")
        return s

    def build_body(self,choose,retry=None):
        if not self.constraints:
            c={}
            for f in self.fields:
                c[f["name"]]=choose(f,self.resolve(f,c))
            return c
        # Declared guarantees: keep the constructive policy, retry a bounded
        # number of times, and fail explicitly rather than emit illegal input.
        from .v4_domain_constraints import GENERATION_ATTEMPTS,satisfied,scope_of
        from .v4_domain_graph import GraphInfeasible
        from .v4_domain_scan import scan_rules,shape_list,shape_word
        rules=scan_rules(self.constraints)
        for attempt in range(GENERATION_ATTEMPTS):
            c={}
            try:
                for i,f in enumerate(self.fields):
                    d=self.resolve(f,c);value=choose(f,d)
                    if f["name"] in rules:
                        # Prefix-scan guarantees: reshape constructively; the
                        # full check below still decides whether c is kept.
                        scope=scope_of(self.fields[:i],c)
                        if f["kind"]=="word":value=shape_word(f,value,rules[f["name"]],scope)
                        elif f["kind"]=="ints":value=shape_list(f,value,rules[f["name"]],scope,d.lo,d.hi)
                    c[f["name"]]=value
            except GraphInfeasible:
                c=None
            if c is not None and satisfied(self.constraints,self.fields,c):return c
            if retry is not None:retry(attempt)
        raise ValueError("Input guarantees not satisfied within the bounded generation budget")

    def build(self,choose,choose_count,flow_pick,flow_mode=None,retry=None):
        if self.repeat is None:return self.build_body(choose,retry)
        t=choose_count(self.repeat["min"],self.repeat["max"])
        rows=flow_rows(self._manifest,t,flow_pick,flow_mode) if self.flow else [self.build_body(choose,retry) for _ in range(t)]
        return {"t":t,"cases":rows}

def position(lo,hi,level,rng):
    if level=="minimum":return lo
    if level=="maximum":return hi
    if level=="near_limits":return rng.choice((lo+1,hi-1)) if hi-lo>=2 else rng.randint(lo,hi)
    if level=="middle":return (lo+hi)//2
    return rng.randint(lo,hi)

def _ordered(values,f,pattern=None):
    if f.get("descending"):values.sort(reverse=True)
    elif f.get("sorted") or pattern=="ascending":values.sort()
    elif pattern=="descending":values.sort(reverse=True)
    return values

def _list_values(n,lo,hi,level,rng,f,pattern,number,edge_biased):
    if f.get("unique"):
        if level=="minimum":values=list(range(lo,lo+n))
        elif level=="maximum":values=list(range(hi-n+1,hi+1))
        else:
            values=rng.sample(range(lo,hi+1),n)
            if edge_biased and not (f.get("sorted") or f.get("descending")):rng.shuffle(values)
    else:
        start,end=lo,hi;span=(hi-lo)//8
        if pattern=="left_cluster":end=lo+span
        elif pattern=="right_cluster":start=hi-span
        elif pattern=="interior_cluster":start,end=(lo+hi)//2-span,(lo+hi)//2+span
        if pattern=="duplicate":values=[rng.randint(lo,hi)]*n
        elif pattern=="dominant_inner_gap":
            values=[rng.randint(lo,lo+span) if i%2==0 else rng.randint(hi-span,hi) for i in range(n)]
        else:values=[number(start,end) for _ in range(n)]
    return _ordered(values,f,pattern)

def construct(runtime,rng,level,patterns=None,*,edge_biased=False,scalar_overrides=None):
    """One constructor, distinct sampling policies retaining prior seeds."""
    from .v4_contracts import word_value
    patterns=patterns or {};scalar_overrides=scalar_overrides or {}
    def number(lo,hi):
        if edge_biased and level=="varied":return rng.choice([lo,hi,rng.randint(lo,hi)])
        return position(lo,hi,level,rng)
    def choose(f,d):
        kind=f["kind"]
        value=_choose(f,d)
        # R7: value sets and character counts are imposed constructively on the drawn value.
        if kind=="ints" and "allowed" in f:
            from .v4_value_sets import shape_list
            return shape_list(f,value,d.lo,d.hi)
        if kind=="word" and "char_counts" in f:
            from .v4_value_sets import shape_word
            return shape_word(f,value,rng)
        if kind=="word" and "subsequence_of" in f:
            from .v4_value_sets import shape_subsequence
            return shape_subsequence(value,d.source,rng)
        return value
    def _choose(f,d):
        kind=f["kind"]
        if kind=="edges":
            from .v4_domain_graph import build_edges,extent_values
            return build_edges(f,extent_values(f,d),level,rng)
        if kind=="records":
            if d.rows<0:raise ValueError("Negative record count")
            from .v4_records import has_order,build_rows
            if has_order(f):return build_rows(f,d,level,rng,number,edge_biased)
            return [[number(lo,hi) for lo,hi in d.columns] for _ in range(d.rows)]
        if kind=="int":
            if f["name"] in scalar_overrides:
                value=scalar_overrides[f["name"]]
                if not d.lo<=value<=d.hi or (d.exclude and value in d.exclude):raise ValueError("Scalar override outside legal interval")
                return value
            value=number(d.lo,d.hi)
            # R7: a value a "ne" relation forbids moves to the nearest allowed one (no extra draw).
            return avoid(value,d.lo,d.hi,d.exclude) if d.exclude else value
        if kind=="word":
            if edge_biased:
                return str(number(*d.decimal)) if d.decimal else word_value(f,rng,number(d.lo,d.hi))
            # The original planned sampler consumes a length draw even when
            # the numeric representation or finite choices determines value.
            size=number(d.lo,d.hi)
            if d.decimal:return str(number(*d.decimal))
            if "choices" in f:
                choices=sorted(f["choices"],key=lambda v:(len(v),v))
                return choices[0] if level=="minimum" else choices[-1] if level=="maximum" else rng.choice(choices)
            return word_value(f,rng,size)
        if kind=="matrix":
            return matrix_binary(f,rng,(None if edge_biased and level=="varied" else level)) if "ones" in f else [[number(d.lo,d.hi) for _ in range(d.cols)] for _ in range(d.rows)]
        options=patterns.get(f["name"],[])
        pattern=rng.choice(options) if level=="varied" and options else None
        return _list_values(d.length,d.lo,d.hi,level,rng,f,pattern,number,edge_biased)
    def retry(attempt):
        # A boundary level that violates a guarantee is retried as varied.
        nonlocal level
        level="varied"
    return runtime.build(choose,number,rng.randint,None if edge_biased and level=="varied" else level,retry if runtime.constraints else None)
