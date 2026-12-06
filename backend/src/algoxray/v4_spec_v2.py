"""Bounded version 2 stdin grammar: repeated bodies, list constraints, scalar and element bounds.

Legacy contracts retain their original shape. Aggregate cross-case constraints
and arbitrary predicates are unsupported, not silently approximated.
"""
import random,re
from .v4_domain_codec import MAX_INTEGER
from .v4_domain_shapes import word_extents, repair_word, flow_fields, flow_reductions, decimal_token

VERSION=2
# Many statements allow t <= 10^4 test cases; serialized bytes and item
# counts stay bounded independently by MAX_INPUT and the 250000-item budget.
MAX_CASES=10000
MAX_SHORT_TOKEN_ROWS=100000

def repeat_capacity(m):
    fields=m.get('fields',[])
    if len(fields)==1 and fields[0].get('kind')=='word' and fields[0].get('choices') and fields[0].get('max',101)<=2:
        return MAX_SHORT_TOKEN_ROWS
    return MAX_CASES

OPS={"le","lt","ge","gt","eq"}

from .v4_domain_runtime import DomainRuntime,FLAGS,ELEMENT_BOUNDS,legacy_body,bounds,word_bounds,element_bounds,construct as construct_domain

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

def validate_manifest(m):
    from .v4_contracts import MAX_LIST_LENGTH, validate_manifest as legacy_validate
    from .v4_isolation import MAX_INPUT
    if type(m.get("schema_version")) is not int or m["schema_version"]!=VERSION:
        raise ValueError("Unsupported schema_version; use legacy or 2")
    if type(m.get("fields")) is not list or any(type(f) is not dict for f in m["fields"]):
        raise ValueError("Invalid fields")
    legacy_validate(legacy_body(m), list_limit=MAX_LIST_LENGTH, word_limit=1000, input_limit=MAX_INPUT, offsets=True)
    prior={}
    for f in m["fields"]:
        if f.get("kind")=="records":
            # R6: count rows of the same k integer columns (v4_records).
            from .v4_records import validate_records_field
            if type(f.get("name")) is not str or not re.fullmatch("[a-z][a-z0-9_]{0,30}",f["name"]) or f["name"] in prior:
                raise ValueError("Invalid field name")
            # Column names share the field namespace with every other field and block column.
            taken={g.get("name") for g in m["fields"] if g is not f}|{c.get("name") for g in m["fields"] if g is not f and g.get("kind")=="records"
                   for c in (g.get("columns") if type(g.get("columns")) is list else []) if type(c) is dict}
            validate_records_field(f,prior,taken)
            if [f["name"]] not in m["lines"]:raise ValueError("A record block must occupy its own line group")
            prior[f["name"]]=f
            continue
        if f.get("kind")=="edges":
            from .v4_domain_graph import validate_edges_field
            validate_edges_field(f,prior)
            if [f["name"]] not in m["lines"]:raise ValueError("An edge list must occupy its own line group")
            from .v4_domain_graph import implied_predicates
            from .v4_domain_constraints import field_env
            from .v4_domain_expr import compile_pred
            if any(compile_pred(p,field_env(list(prior.values()))).decide()=="never" for p in implied_predicates(f)):
                raise ValueError("The declared graph guarantees are impossible for every allowed n and m")
            prior[f["name"]]=f
            continue
        if any(k in f for k in FLAGS) and (f["kind"] != "ints" or any(type(f[k]) is not bool for k in FLAGS if k in f)):
            raise ValueError("List ordering/uniqueness require integer list and boolean flags")
        if f.get("sorted") and f.get("descending"):
            raise ValueError("Conflicting ascending and descending list order")
        low, high = f["min"], f["max"]
        # DE-16: a free word's length may also be generated below its declared maximum.
        if "declared_max" in f and (f["kind"] not in ("int","word") or (f["kind"]=="word" and "alphabet" not in f)
                                    or type(f["declared_max"]) is not int or not high<f["declared_max"]<=MAX_INTEGER):
            raise ValueError("A generation cap needs an integer field whose declared maximum is larger than its generated maximum")
        # R6: source_max records the statement's bound of a list element or a dependent word length
        # lowered to follow a capped size; it only lets a parser report such a value as capacity.
        if "source_max" in f:
            follows=f.get("max_from") if f["kind"]=="ints" else f.get("length_from") if f["kind"]=="word" else None
            if (type(f["source_max"]) is not int or not high<f["source_max"]<=MAX_INTEGER or type(follows) is not str
                    or "declared_max" not in prior.get(follows,{})):
                raise ValueError("A source_max needs a larger value on a list or word that follows a capped integer")
        # R7: element value sets of a list and exact character counts of a word (v4_value_sets).
        if "allowed" in f:
            from .v4_value_sets import validate_allowed
            validate_allowed(f)
        if "char_counts" in f:
            from .v4_value_sets import validate_counts
            src=prior.get(f.get("length_from")) if type(f.get("length_from")) is str else None
            validate_counts(f,*((src["min"],src.get("declared_max",src["max"])) if src else (low,f.get("declared_max",high))))
        if "subsequence_of" in f:
            from .v4_value_sets import validate_subsequence
            validate_subsequence(f,prior)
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
            if ("alphabet" in f or type(f["ones"]) is not int or "rows" not in f or "cols" not in f or (low,high)!=(0,1)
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
        prior[f["name"]]=f
    repeat=m.get("repeat")
    if any(f.get("kind") in ("edges","records") for f in m["fields"]) and [n for row in m["lines"] for n in row]!=[f["name"] for f in m["fields"]]:
        raise ValueError("Lines must list every field exactly once in field order")
    if "repeat" in m:
        if type(repeat) is not dict or not {"min","max"}<=set(repeat)<={"min","max","declared_max","total"} or any(type(v) is not int for k,v in repeat.items() if k!="total") or not 1<=repeat["min"]<=repeat["max"]<=repeat_capacity(m) or ("declared_max" in repeat and not repeat["max"]<repeat["declared_max"]<=MAX_INTEGER):
            raise ValueError(f"repeat requires min/max within 1..{repeat_capacity(m)}")
        total=repeat.get("total")
        if total is not None:
            body={f["name"]:f for f in m["fields"]}
            # DE-26: several fields can each be bounded over all cases (sum of n, sum of q).
            items=total if type(total) is list else [total]
            if type(total) is list and (not 2<=len(total)<=4 or len({x.get("of") for x in total if type(x) is dict})!=len(total)):
                raise ValueError("Invalid repeated total")
            for item in items:
                of=body.get(item.get("of")) if type(item) is dict else None
                if (type(item) is not dict or set(item)!={"of","max"} or type(item["max"]) is not int or not 1<=item["max"]<=MAX_INTEGER
                        or of is None or of["kind"] not in ("int","ints","word")):
                    raise ValueError("Invalid repeated total")
                peak=(of["max"] if of["kind"] in ("int","word") else of["length"] if "length" in of
                      else body.get(of.get("length_from"),{}).get("max",item["max"]+1)+of.get("length_offset",0))
                if peak*repeat["max"]>item["max"]:
                    raise ValueError("Repeated total exceeds the generation budget: %d cases of up to %d over %d"%(repeat["max"],peak,item["max"]))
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
    # A cap below the declared bound is only for sizes (lengths, counts, vertex
    # numbers); a value field keeps its full declared domain.
    sizes={f.get(k) for f in m["fields"] for k in ("length_from","count_from","vertices_from","rows_from","cols_from")}
    if any("declared_max" in f and f["name"] not in sizes and f["kind"]!="word" for f in m["fields"]):
        raise ValueError("Only fields that set a size may be generated below their declared maximum")
    if type(relations) is not list or len(relations)>16:
        raise ValueError("Invalid scalar relations")
    positions={f["name"]:i for i,f in enumerate(m["fields"])}
    seen=set()
    for r in relations:
        # R7: op "ne" and an integer offset ("k <= n-1" is n + (-1) >= k) are optional.
        if (type(r) is not dict or not {"left","right","op"}<=set(r)<={"left","right","op","offset"} or
                any(type(r[k]) is not str for k in ("left","right","op")) or r["op"] not in OPS|{"ne"} or
                ("offset" in r and (type(r["offset"]) is not int or r["offset"]==0 or abs(r["offset"])>MAX_INTEGER)) or
                r["left"] not in prior or r["right"] not in prior or
                prior[r["left"]]["kind"]!="int" or prior[r["right"]]["kind"]!="int" or
                positions[r["left"]]>=positions[r["right"]]):
            raise ValueError("Relations must compare earlier and later integer fields")
        key=(r["left"],r["right"],r["op"],r.get("offset",0))
        if key in seen:raise ValueError("Duplicate relation")
        seen.add(key)
    # Prove totality over the legal scalar prefix rather than treating
    # correlated bounds as independent or using per-problem exceptions.
    # R7: values with no legal completion (a = 1 in "1 <= a, b", "a > b") are left to
    # generation_bounds, which the constructor uses; the declared bounds stay as stated.
    from .v4_domain_proof import generation_bounds
    generation_bounds([f for f in m["fields"] if f["kind"]!="edges"],relations)
    # Conservative serialized bytes including empty list lines and separators.
    total=len(m["lines"])+len(m["fields"]);cells=0
    for f in m["fields"]:
        width=max(len(str(f["min"])),len(str(f["max"])))+1
        if f["kind"]=="int":total+=width
        elif f["kind"]=="word":total+=f["max"]
        elif f["kind"]=="ints":
            length=f["length"] if "length" in f else prior[f["length_from"]]["max"]+f.get("length_offset",0)
            total+=width*length;cells+=length
        elif f["kind"]=="records":
            from .v4_records import max_rows,wire_bytes
            total+=wire_bytes(f,prior);cells+=max_rows(f,prior)*len(f["columns"])
        elif f["kind"]=="edges":
            from .v4_domain_graph import max_count,wire_bytes
            total+=wire_bytes(f,prior)+max_count(f,prior);cells+=max_count(f,prior)*(3 if "weights" in f else 2)
        else:
            dims=[f[a] if a in f else prior[f[a+"_from"]]["max"] for a in ("rows","cols")]
            total+=(dims[1]+1)*dims[0] if "alphabet" in f else width*dims[0]*dims[1]+dims[0];cells+=dims[0]*dims[1]
    if repeat is not None:
        total=total*repeat["max"]+len(str(repeat["max"]))+1
        cells=(cells+len(m["fields"]))*repeat["max"]
    if cells>250000:raise ValueError("Maximum input item count exceeds worker budget")
    if total>MAX_INPUT:raise ValueError("Maximum input size exceeds worker budget")
    if "constraints" in m:
        from .v4_domain_constraints import compile_constraints
        compile_constraints(m)
    return m

def validate_body(m,c):
    # R6 "separate limits": a concrete input is legal up to the declared limits;
    # generate/strategy/construct below keep the generation caps.
    return DomainRuntime(m,declared=True).validate_body(c)

def validate_case(m,c):
    return DomainRuntime(m,declared=True).validate(c)

def serialize(m,c):
    return DomainRuntime(m,declared=True).serialize(c)

def generate(m,seed,count,*,random_only=False):
    runtime=DomainRuntime(m)
    rng=random.Random(seed)
    start=2 if random_only else 0
    for i in range(start,start+count):
        level="minimum" if i==0 else "maximum" if i==1 else "varied"
        yield runtime.validate(construct_domain(runtime,rng,level,edge_biased=True))

# DE-17: one Hypothesis example holds a bounded number of draws; beyond it
# the health check rejects the strategy, so seeded construction is used.
HYPOTHESIS_DRAWS=1000

def draw_volume(m):
    """Upper bound of the scalars and list elements one example of m draws."""
    maxima={f["name"]:f["max"] for f in m["fields"]}
    body=sum((f["length"] if "length" in f else maxima.get(f.get("length_from"),1)+f.get("length_offset",0)) if f["kind"]=="ints"
             else (maxima.get(f["count_from"],1)+f.get("count_offset",0))*len(f["columns"]) if f["kind"]=="records" else 1 for f in m["fields"])
    r=m.get("repeat")
    return body*(r["max"] if type(r) is dict else 1)

def strategy(m):
    from hypothesis import strategies as st
    maxima={f["name"]:f["max"] for f in m["fields"]}
    # R7: value sets and character counts are imposed by the seeded constructor.
    if any("allowed" in f or "char_counts" in f or "subsequence_of" in f for f in m["fields"]):
        return st.integers(0,2**32-1).map(lambda seed:next(generate(m,seed,1,random_only=True)))
    if ("repeat" in m and draw_volume(m)>HYPOTHESIS_DRAWS) or m.get("repeat",{}).get("max",0)>1000 or any(f["kind"] in ("edges","records") for f in m["fields"]) or any(f["kind"]=="ints" and (f["length"] if "length" in f else maxima[f["length_from"]])>1000 for f in m["fields"]):
        return st.integers(0,2**32-1).map(lambda seed:next(generate(m,seed,1,random_only=True)))
    runtime=DomainRuntime(m)
    @st.composite
    def cases(draw):
        def choose(f,d):
            lo,hi=d.lo,d.hi;kind=f["kind"];numbers=st.integers(lo,hi)
            if kind=="int":
                v=draw(numbers)
                if d.exclude:
                    from .v4_domain_runtime import avoid
                    v=avoid(v,lo,hi,d.exclude)
            elif kind=="word":
                if d.decimal:v=str(draw(st.integers(*d.decimal)))
                elif "separator" in f:
                    v=f["separator"].join(draw(st.lists(st.sampled_from(list(f["alphabet"].replace(f["separator"],""))),min_size=(lo+1)//2,max_size=(hi+1)//2)))
                elif "required_groups" in f:
                    size=draw(numbers);groups=f["required_groups"]
                    chars=draw(st.lists(st.sampled_from(list(f["alphabet"])),min_size=size,max_size=size))
                    positions=draw(st.lists(st.integers(0,size-1),min_size=len(groups),max_size=len(groups),unique=True))
                    for pos,group in zip(positions,groups):chars[pos]=draw(st.sampled_from(list(group)))
                    v="".join(chars)
                else:v=repair_word(f,draw(st.sampled_from(f["choices"]) if "choices" in f else st.text(alphabet=f["alphabet"],min_size=lo,max_size=hi)))
            elif kind=="matrix":
                rows,cols=d.rows,d.cols
                if "ones" in f:
                    chosen=set(draw(st.lists(st.integers(0,rows*cols-1),min_size=f["ones"],max_size=f["ones"],unique=True)))
                    v=[[int(i*cols+j in chosen) for j in range(cols)] for i in range(rows)]
                else:v=draw(st.lists(st.lists(numbers,min_size=cols,max_size=cols),min_size=rows,max_size=rows))
            else:
                v=draw(st.lists(numbers,min_size=d.length,max_size=d.length,unique=f.get("unique",False)))
                if f.get("sorted") or f.get("descending"):v.sort(reverse=bool(f.get("descending")))
            return v
        return runtime.validate(runtime.build(choose,lambda lo,hi:draw(st.integers(lo,hi)),lambda lo,hi:draw(st.integers(lo,hi))))
    return cases()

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
    guarded="constraints" in m
    for x in options():
        try:serialize(m,x)
        except ValueError:continue
        if guarded:
            try:validate_case(m,x)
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
        if f["kind"]=="records":
            row={"type":"array","items":{"type":"integer","minimum":f["min"],"maximum":f["max"]},
                 "minItems":len(f["columns"]),"maxItems":len(f["columns"])}
            schema["properties"][f["name"]]={"type":"array","items":row}
            schema.setdefault("required",[]).append(f["name"])
    if "repeat" not in m:return schema
    r=m["repeat"]
    return {"type":"object","properties":{"t":{"type":"integer","minimum":r["min"],"maximum":r["max"]},
            "cases":{"type":"array","items":schema,"minItems":r["min"],"maxItems":r["max"]}},
            "required":["t","cases"],"additionalProperties":False}
