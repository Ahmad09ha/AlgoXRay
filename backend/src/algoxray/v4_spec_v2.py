"""Bounded version 2 stdin grammar: repeated bodies, list constraints, scalar and element bounds.

Legacy contracts retain their original shape. Aggregate cross-case constraints
and arbitrary predicates are unsupported, not silently approximated.
"""
import random
from .v4_domain_shapes import word_extents, word_valid, matrix_binary, matrix_valid, repair_word, positive_decimal_steps, flow_fields, flow_peak, flow_rows, flow_reductions, decimal_bounds, decimal_token

VERSION=2
MAX_CASES=1000
MAX_SHORT_TOKEN_ROWS=100000

def repeat_capacity(m):
    fields=m.get('fields',[])
    if len(fields)==1 and fields[0].get('kind')=='word' and fields[0].get('choices') and fields[0].get('max',101)<=2:
        return MAX_SHORT_TOKEN_ROWS
    return MAX_CASES

FLAGS=("sorted","descending","unique")
ELEMENT_BOUNDS=("min_from","max_from","max_from_factor")
OPS={"le","lt","ge","gt","eq"}

def legacy_body(m):
    return {**{k:v for k,v in m.items() if k not in ("schema_version","repeat","relations","fields")},
            "fields":[{k:v for k,v in f.items() if k not in FLAGS + ELEMENT_BOUNDS and not (f["kind"]=="word" and k in ("length_from","separator","required_groups","exclude_repeated_token","decimal_min","decimal_max")) and not (f["kind"]=="matrix" and k=="ones") and not (f["kind"]=="int" and k in ("positive_steps_from","flow_role"))} for f in m["fields"]]}

def bounds(m,f,values):
    low,high=f["min"],f["max"]
    if "positive_steps_from" in f:high=min(high,positive_decimal_steps(values[f["positive_steps_from"]]))
    for r in m.get("relations",[]):
        if r["right"]!=f["name"]:continue
        x=values[r["left"]];op=r["op"]
        if op in ("le","lt","eq"):low=max(low,x+(op=="lt"))
        if op in ("ge","gt","eq"):high=min(high,x-(op=="gt"))
    return low,high

def word_bounds(field,values):
    """A word may depend on an earlier scalar or word's exact length."""
    if "length_from" not in field:return word_extents(field)
    v=values[field["length_from"]]
    n=len(v) if type(v) is str else v
    return n,n

def reflow_words(fields,case):
    """Synchronize only deterministic transformations, never raw model inputs."""
    case=dict(case)
    for f in fields:
        if f["kind"]=="word" and "length_from" in f:
            n,_=word_bounds(f,case)
            if not f["min"]<=n<=f["max"]:raise ValueError("Dependent word length out of range")
            old=case[f["name"]]
            case[f["name"]]=old[:n]+f["alphabet"][0]*max(0,n-len(old))
    return case

def element_bounds(field, values):
    low, high = field["min"], field["max"]
    if "min_from" in field:
        low = max(low, values[field["min_from"]])
    if "max_from" in field:
        high = min(high, values[field["max_from"]]*field.get("max_from_factor",1))
    return low, high

def validate_manifest(m):
    from .v4_contracts import MAX_LIST_LENGTH, validate_manifest as legacy_validate
    from .v4_isolation import MAX_INPUT
    if type(m.get("schema_version")) is not int or m["schema_version"]!=VERSION:
        raise ValueError("Unsupported schema_version; use legacy or 2")
    if type(m.get("fields")) is not list or any(type(f) is not dict for f in m["fields"]):
        raise ValueError("Invalid fields")
    legacy_validate(legacy_body(m), list_limit=MAX_LIST_LENGTH, word_limit=1000, input_limit=MAX_INPUT)
    prior={}
    for f in m["fields"]:
        if any(k in f for k in FLAGS) and (f["kind"] != "ints" or any(type(f[k]) is not bool for k in FLAGS if k in f)):
            raise ValueError("List ordering/uniqueness require integer list and boolean flags")
        if f.get("sorted") and f.get("descending"):
            raise ValueError("Conflicting ascending and descending list order")
        low, high = f["min"], f["max"]
        if f["kind"]=="int" and "positive_steps_from" in f:
            key=f["positive_steps_from"]
            source=prior.get(key) if type(key) is str else None
            # For all n>=2 at least one positive step exists. Do not combine
            # with arbitrary incoming inequalities or permit an empty interval.
            if (not source or source["kind"]!="int" or source["min"]<2 or low!=1
                or not 1<=high<=150 or (type(m.get("relations",[])) is not list or any(type(r) is dict and r.get("right")==f["name"] for r in m.get("relations",[])))):
                raise ValueError("Positive-step bound requires an earlier positive integer and a constructible iteration domain")
        if f["kind"]=="word" and ("decimal_min" in f or "decimal_max" in f):
            if ("decimal_min" not in f or "decimal_max" not in f or
                not decimal_token(f["decimal_min"]) or not decimal_token(f["decimal_max"]) or
                int(f["decimal_min"])>int(f["decimal_max"]) or
                (low,high)!=(len(f["decimal_min"]),len(f["decimal_max"])) or
                f.get("alphabet")!="0123456789" or any(k in f for k in ("choices","length_from","separator","required_groups","exclude_repeated_token"))):
                raise ValueError("Exact positive decimal range requires canonical string bounds, matching lengths and decimal alphabet")
        if f["kind"]=="word" and "required_groups" in f:
            groups=f["required_groups"]
            if ("alphabet" not in f or "separator" in f or "length_from" in f or type(groups) is not list or not 1<=len(groups)<=8
                or any(type(g) is not str or not g or len(g)!=len(set(g)) or not set(g)<=set(f["alphabet"]) for g in groups)
                or sum(map(len,groups))!=len(set("".join(groups))) or len(groups)>high):
                raise ValueError("Required word groups must be disjoint nonempty alphabet subsets within the word length")
        if f["kind"]=="word" and "separator" in f:
            sep=f["separator"]
            lo,hi=word_extents(f)
            if (type(sep) is not str or len(sep)!=1 or "alphabet" not in f or sep not in f["alphabet"]
                or len(f["alphabet"])<2 or "length_from" in f or lo<1 or lo>hi):
                raise ValueError("Separated words require a delimiter, term alphabet and nonempty odd length domain")
        if f["kind"]=="matrix" and "ones" in f:
            if (type(f["ones"]) is not int or "rows" not in f or "cols" not in f or (low,high)!=(0,1)
                or not 0<=f["ones"]<=f["rows"]*f["cols"]):
                raise ValueError("Exact ones count requires a fixed binary matrix")
        if f["kind"]=="word" and "length_from" in f:
            name=f["length_from"]
            src=prior.get(name) if type(name) is str else None
            if not src or src["kind"] not in ("int","word") or "alphabet" not in f:
                raise ValueError("Dependent word length requires an earlier integer or word and an alphabet")
            if (low,high)!=(src["min"],src["max"]):
                raise ValueError("Dependent word length bounds must equal the source domain")
        if "exclude_repeated_token" in f:
            token=f["exclude_repeated_token"]
            if (f["kind"]!="word" or "alphabet" not in f or any(k in f for k in ("separator","required_groups","length_from")) or
                type(token) is not str or not 1<=len(token)<=16 or not set(token)<=set(f["alphabet"]) or len(f["alphabet"])<2 or low<1):
                raise ValueError("Excluded repeated token requires independent nonempty alphabet word")
        if "max_from_factor" in f:
            factor=f["max_from_factor"]
            if f["kind"]!="ints" or "max_from" not in f or type(factor) is not int or not 1<=factor<=16:
                raise ValueError("Dependent element factor requires max_from and integer factor in 1..16")
        for key in ("min_from","max_from"):
            if key not in f:
                continue
            name = f[key]
            if f["kind"] != "ints" or type(name) is not str or prior.get(name, {}).get("kind") != "int":
                raise ValueError("Element bounds require an earlier integer field")
            if key == "min_from":
                low = max(low, prior[name]["max"])
            else:
                high = min(high, prior[name]["min"]*f.get("max_from_factor",1))
        if low > high:
            raise ValueError("Element bounds do not guarantee a constructible interval")
        if f.get("unique"):
            largest = f["length"] if "length" in f else prior[f["length_from"]]["max"]
            if largest > high - low + 1:
                # The global minimum of an upper bound is not independent
                # of the list length when both derive from a count. Prove
                # the narrow common shape 1..bound with length <= bound.
                length_name=f.get("length_from");upper_name=f.get("max_from")
                count=prior.get(upper_name,{})
                rels=m.get("relations",[])
                correlated=(type(rels) is list and any(type(r) is dict and
                    r.get("left")==upper_name and r.get("right")==length_name and
                    r.get("op") in ("ge","gt","eq") for r in rels))
                guaranteed=("min_from" not in f and low==1 and upper_name and length_name
                    and count.get("min",0)>=1 and f["max"]>=count.get("max",f["max"]+1)
                    and (length_name==upper_name or correlated))
                if not guaranteed:raise ValueError("Unique list length exceeds available values")
        prior[f["name"]]=f
    repeat=m.get("repeat")
    if "repeat" in m:
        if type(repeat) is not dict or set(repeat)!={"min","max"} or any(type(v) is not int for v in repeat.values()) or not 1<=repeat["min"]<=repeat["max"]<=repeat_capacity(m):
            raise ValueError(f"repeat requires min/max within 1..{repeat_capacity(m)}")
        # Unordered tokens can hide answers swapped between cases.
        if m["output"]=="unordered_tokens":
            raise ValueError("Repeated cases require order-preserving output policy")
    if any("flow_role" in f for f in m["fields"]):
        fields=m["fields"]
        if ("repeat" not in m or repeat["min"]<2 or len(fields)!=2 or
            [f.get("flow_role") for f in fields]!=["out","in"] or
            any(f["kind"]!="int" or f["min"]!=0 or "positive_steps_from" in f for f in fields)
            or fields[0]["max"]!=fields[1]["max"] or not 1<=fields[0]["max"]<=1000
            or m["lines"]!=[[f["name"] for f in fields]] or m.get("relations")):
            raise ValueError("Balanced flow requires two repeated bounded integer columns (out, in), zero lower bounds and equal caps")
    relations=m.get("relations",[])
    if type(relations) is not list or len(relations)>16:
        raise ValueError("Invalid scalar relations")
    positions={f["name"]:i for i,f in enumerate(m["fields"])}
    seen=set()
    for r in relations:
        if (type(r) is not dict or set(r)!={"left","right","op"} or
                any(type(x) is not str for x in r.values()) or r["op"] not in OPS or
                r["left"] not in prior or r["right"] not in prior or
                prior[r["left"]]["kind"]!="int" or prior[r["right"]]["kind"]!="int" or
                positions[r["left"]]>=positions[r["right"]]):
            raise ValueError("Relations must compare earlier and later integer fields")
        key=(r["left"],r["right"],r["op"])
        if key in seen:raise ValueError("Duplicate relation")
        seen.add(key)
    # Conservative totality: every earlier allowed value admits a later value.
    for f in m["fields"]:
        if f["kind"]!="int":continue
        incoming=[r for r in relations if r["right"]==f["name"]]
        if len(incoming)==1 and incoming[0]["op"]=="eq":
            source=prior[incoming[0]["left"]]
            if source["min"]>=f["min"] and source["max"]<=f["max"]:continue
        low,high=f["min"],f["max"]
        for r in incoming:
            source=prior[r["left"]]
            if r["op"] in ("le","lt","eq"):low=max(low,source["max"]+(r["op"]=="lt"))
            if r["op"] in ("ge","gt","eq"):high=min(high,source["min"]-(r["op"]=="gt"))
        if low>high:raise ValueError("Relations do not guarantee a constructible interval; revise bounds")
    # Conservative serialized bytes including empty list lines and separators.
    total=len(m["lines"])+len(m["fields"]);cells=0
    for f in m["fields"]:
        width=max(len(str(f["min"])),len(str(f["max"])))+1
        if f["kind"]=="int":total+=width
        elif f["kind"]=="word":total+=f["max"]
        elif f["kind"]=="ints":
            length=f["length"] if "length" in f else prior[f["length_from"]]["max"]
            total+=width*length;cells+=length
        else:
            dims=[f[a] if a in f else prior[f[a+"_from"]]["max"] for a in ("rows","cols")]
            total+=width*dims[0]*dims[1]+dims[0];cells+=dims[0]*dims[1]
    if repeat is not None:
        total=total*repeat["max"]+len(str(repeat["max"]))+1
        cells=(cells+len(m["fields"]))*repeat["max"]
    if cells>250000:raise ValueError("Maximum input item count exceeds worker budget")
    if total>MAX_INPUT:raise ValueError("Maximum input size exceeds worker budget")
    return m

def validate_body(m,c):
    from .v4_contracts import validate_case as legacy_validate
    legacy_validate(legacy_body(m),c)
    for f in m["fields"]:
        v=c[f["name"]]
        if f["kind"]=="ints":
            lo, hi = element_bounds(f, c)
            if any(not lo <= item <= hi for item in v):
                raise ValueError("Element bound violated: " + f["name"])
            if f.get("sorted") and any(a>b for a,b in zip(v,v[1:])):raise ValueError("List must be non-decreasing: "+f["name"])
            if f.get("descending") and any(a<b for a,b in zip(v,v[1:])):raise ValueError("List must be non-increasing: "+f["name"])
            if f.get("unique") and len(set(v))!=len(v):raise ValueError("List must be unique: "+f["name"])
        if f["kind"]=="matrix" and not matrix_valid(f,v):
            raise ValueError("Matrix ones count violated: "+f["name"])
        if f["kind"]=="word" and not word_valid(f,v):
            raise ValueError(("Exact decimal range violated: " if "decimal_min" in f else "Separated word syntax violated: " if "separator" in f else "Repeated-token-only word forbidden: " if "exclude_repeated_token" in f else "Required word group missing: ")+f["name"])
        if f["kind"]=="word" and "length_from" in f:
            lo,hi=word_bounds(f,c)
            if not lo<=len(v)<=hi:raise ValueError("Dependent word length violated: "+f["name"])
        if f["kind"]=="int":
            lo,hi=bounds(m,f,c)
            if not lo<=v<=hi:raise ValueError("Scalar relation violated: "+f["name"])
    return c

def validate_case(m,c):
    if "repeat" not in m:return validate_body(m,c)
    if type(c) is not dict or set(c)!={"t","cases"} or type(c["t"]) is not int or type(c["cases"]) is not list:
        raise ValueError("Repeated case requires t and cases")
    if c["t"]!=len(c["cases"]) or not m["repeat"]["min"]<=c["t"]<=m["repeat"]["max"]:
        raise ValueError("Invalid repeated case count")
    for item in c["cases"]:validate_body(m,item)
    if flow_fields(m):flow_peak(m,c["cases"])
    return c

def serialize(m,c):
    from .v4_contracts import serialize as legacy_serialize
    from .v4_isolation import MAX_INPUT
    validate_case(m,c);base=legacy_body(m)
    if "repeat" not in m:return legacy_serialize(base,c)
    s=str(c["t"])+"\n"+"".join(legacy_serialize(base,x) for x in c["cases"])
    if len(s.encode("utf-8"))>MAX_INPUT:raise ValueError("Input too large")
    return s

def generate(m,seed,count,*,random_only=False):
    from .v4_contracts import dimension
    rng=random.Random(seed)
    def number(lo,hi,i):
        return lo if i==0 else hi if i==1 else rng.choice([lo,hi,rng.randint(lo,hi)])
    def one(i):
        c={}
        for f in m["fields"]:
            lo,hi=f["min"],f["max"];kind=f["kind"]
            if kind=="int":v=number(*bounds(m,f,c),i)
            elif kind=="word":
                from .v4_contracts import word_value
                v=str(number(*decimal_bounds(f),i)) if "decimal_min" in f else word_value(f,rng,number(*word_bounds(f,c),i))
            elif kind=="matrix":
                v=matrix_binary(f,rng,"minimum" if i==0 else "maximum" if i==1 else None) if "ones" in f else [[number(lo,hi,i) for _ in range(dimension(f,"cols",c))] for _ in range(dimension(f,"rows",c))]
            else:
                lo, hi = element_bounds(f, c)
                n=f["length"] if "length" in f else c[f["length_from"]]
                if f.get("unique"):
                    v=list(range(lo,lo+n)) if i==0 else list(range(hi-n+1,hi+1)) if i==1 else rng.sample(range(lo,hi+1),n)
                    if not (f.get("sorted") or f.get("descending")) and i>1:rng.shuffle(v)
                else:v=[number(lo,hi,i) for _ in range(n)]
                if f.get("sorted") or f.get("descending"):v.sort(reverse=bool(f.get("descending")))
            c[f["name"]]=v
        return c
    for i in range(2 if random_only else 0,count+(2 if random_only else 0)):
        if "repeat" in m:
            t=number(m["repeat"]["min"],m["repeat"]["max"],i)
            c={"t":t,"cases":flow_rows(m,t,rng.randint,"minimum" if i==0 else "maximum" if i==1 else None) if flow_fields(m) else [one(i) for _ in range(t)]}
        else:c=one(i)
        yield validate_case(m,c)

def strategy(m):
    from hypothesis import strategies as st
    from .v4_contracts import dimension
    maxima={f["name"]:f["max"] for f in m["fields"]}
    if m.get("repeat",{}).get("max",0)>1000 or any(f["kind"]=="ints" and (f["length"] if "length" in f else maxima[f["length_from"]])>1000 for f in m["fields"]):
        return st.integers(0,2**32-1).map(lambda seed:next(generate(m,seed,1,random_only=True)))
    @st.composite
    def one(draw):
        c={}
        for f in m["fields"]:
            lo,hi=f["min"],f["max"];kind=f["kind"];numbers=st.integers(lo,hi)
            if kind=="int":v=draw(st.integers(*bounds(m,f,c)))
            elif kind=="word":
                lo,hi=word_bounds(f,c)
                if "decimal_min" in f:v=str(draw(st.integers(*decimal_bounds(f))))
                elif "separator" in f:
                    v=f["separator"].join(draw(st.lists(st.sampled_from(list(f["alphabet"].replace(f["separator"],""))),min_size=(lo+1)//2,max_size=(hi+1)//2)))
                elif "required_groups" in f:
                    size=draw(st.integers(lo,hi));groups=f["required_groups"]
                    chars=draw(st.lists(st.sampled_from(list(f["alphabet"])),min_size=size,max_size=size))
                    positions=draw(st.lists(st.integers(0,size-1),min_size=len(groups),max_size=len(groups),unique=True))
                    for pos,group in zip(positions,groups):chars[pos]=draw(st.sampled_from(list(group)))
                    v="".join(chars)
                else:v=repair_word(f,draw(st.sampled_from(f["choices"]) if "choices" in f else st.text(alphabet=f["alphabet"],min_size=lo,max_size=hi)))
            elif kind=="matrix":
                rows,cols=dimension(f,"rows",c),dimension(f,"cols",c)
                if "ones" in f:
                    chosen=set(draw(st.lists(st.integers(0,rows*cols-1),min_size=f["ones"],max_size=f["ones"],unique=True)))
                    v=[[int(i*cols+j in chosen) for j in range(cols)] for i in range(rows)]
                else:v=draw(st.lists(st.lists(numbers,min_size=cols,max_size=cols),min_size=rows,max_size=rows))
            else:
                lo, hi = element_bounds(f, c)
                n=f["length"] if "length" in f else c[f["length_from"]]
                v=draw(st.lists(st.integers(lo, hi),min_size=n,max_size=n,unique=f.get("unique",False)))
                if f.get("sorted") or f.get("descending"):v.sort(reverse=bool(f.get("descending")))
            c[f["name"]]=v
        return c
    if "repeat" not in m:return one()
    @st.composite
    def repeated(draw):
        t=draw(st.integers(m["repeat"]["min"],m["repeat"]["max"]))
        rows=flow_rows(m,t,lambda lo,hi:draw(st.integers(lo,hi))) if flow_fields(m) else draw(st.lists(one(),min_size=t,max_size=t))
        return {"t":t,"cases":rows}
    return repeated()

def complexity(m,c):
    from .v4_shrinking import complexity as measure
    if "repeat" not in m:return measure(m,c)
    sizes=[measure(m,x) for x in c["cases"]]
    return (c["t"],sum(x[0] for x in sizes),sum(x[1] for x in sizes))

def smaller(m,c):
    from .v4_shrinking import candidates,deletion_windows
    from .v4_contracts import digest
    validate_case(m,c)
    def options():
        if "repeat" not in m:
            yield from candidates(m,c);return
        for a,b in deletion_windows(c["t"],m["repeat"]["min"]):
            cases=c["cases"][:a]+c["cases"][b:]
            yield {"t":len(cases),"cases":cases}
        if flow_fields(m):
            for rows in flow_reductions(m,c["cases"]):yield {"t":c["t"],"cases":rows}
            return
        indices=range(c["t"]) if c["t"]<=1000 else sorted({0,c["t"]//4,c["t"]//2,c["t"]-1})
        for i in indices:
            item=c["cases"][i]
            for x in candidates({k: v for k, v in m.items() if k != "repeat"},item):
                yield {"t":c["t"],"cases":c["cases"][:i]+[x]+c["cases"][i+1:]}
    seen=set();original=complexity(m,c)
    for x in options():
        try:serialize(m,x)
        except ValueError:continue
        key=digest(x)
        if key not in seen and complexity(m,x)<original:
            seen.add(key);yield x

def case_schema(m):
    from .v4_guidance import case_schema as legacy_schema
    schema=legacy_schema(legacy_body(m))
    for f in m["fields"]:
        if f["kind"]=="ints" and f.get("unique"):
            schema["properties"][f["name"]]["uniqueItems"]=True
    if "repeat" not in m:return schema
    r=m["repeat"]
    return {"type":"object","properties":{"t":{"type":"integer","minimum":r["min"],"maximum":r["max"]},
            "cases":{"type":"array","items":schema,"minItems":r["min"],"maxItems":r["max"]}},
            "required":["t","cases"],"additionalProperties":False}

def capabilities():
    return {"schema_versions":[1,2],"legacy_version":"implicit when schema_version is absent",
            "field_kinds":["int","word","ints","matrix"],
            "v2":{"repeat":{"min":1,"max":MAX_CASES,"max_short_token_rows":MAX_SHORT_TOKEN_ROWS,"shape":{"t":"integer","cases":"array of body cases"}},
                  "word_choices":{"max_choices":64,"token_length":100},"word_length_from":"Exact length from an earlier integer or word; alphabet only.","word_separator":"Single-character terms separated by a single alphabet delimiter; nonempty.","matrix_ones":"Exact ones count for a fixed binary matrix.","list_flags":["sorted","descending","unique"],"list_element_bounds":["min_from","max_from"],"max_list_length":150000,"max_word_length":1000,"scalar_relation_ops":sorted(OPS),
                  "relations":"Earlier integer compared to later integer; conservative constructible intervals.",
                  "generation":["boundary_random","hypothesis"],"shrinking":"Validate every candidate."},
            "semantic_checkers":[{"kind":"two_sum_indices","version":1,"scope":"Single body, two distinct indices summing to target or explicit no-solution token; owner review required."}],
            "unsupported":["nested repeats","cross-case aggregate constraints","arbitrary predicates",
                           "graph/tree invariants","interactive problems","arbitrary semantic checker code"],
            "review_required":True}
