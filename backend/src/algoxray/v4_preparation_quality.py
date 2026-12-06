"""Bounded, observable quality of a prepared suite.

Origin, generation strategy and actual domain coverage are distinct. All
proposed inputs still pass the normal reviewed contract and repeated oracle.
Relation hypotheses are never new student-verdict authorities.
"""
from copy import deepcopy
from itertools import product
from math import prod
from .v4_contracts import parse_stdin, serialize, GrammarPlan
from .v4_domain_runtime import DomainRuntime,bounds,element_bounds,word_bounds
from .v4_domain_shapes import matrix_binary,flow_fields,flow_peak
from .v4_run_report import sha

LEVELS=("published","minimum","maximum","near_limits","middle","varied")
# Version of the extent rule behind coverage_levels. An artifact is always checked
# with the rule it was prepared under: 1 resolved dependent bounds against the
# whole body and never counted edge lists; 2 resolves them against the fields
# read so far and counts edge lists (AX-R2 graph preparation).
COVERAGE_DEFINITION=2

def identity(manifest, case):
    return sha(serialize(manifest,case))

def extent_matches(manifest, case, side, definition=COVERAGE_DEFINITION):
    """Whole input at conditional lower/upper bounds, not just one field."""
    if definition not in (1,2):raise ValueError("Unknown coverage definition")
    if type(manifest) is GrammarPlan:return manifest.extent_matches(case,side)
    minimum=side=="minimum"
    bodies=case["cases"] if "repeat" in manifest else [case]
    if "repeat" in manifest and case["t"]!=manifest["repeat"]["min" if minimum else "max"]:
        return False
    if flow_fields(manifest):
        _,_,cap=flow_fields(manifest)
        peak=flow_peak(manifest,bodies)
        return peak==(0 if minimum else (case["t"]//2)*cap)
    # R7 (checker 6): boundaries are the declared bounds, never the generation plan's narrowing.
    runtime=DomainRuntime(manifest,generation=False)
    for body in bodies:
        prefix={}
        for f in runtime.fields:
            name=f["name"];v=body[name];kind=f["kind"]
            d=runtime.resolve(f,prefix if definition>=2 else body);lo,hi=d.lo,d.hi
            prefix[name]=v
            if kind=="int":
                if v!=(lo if minimum else hi):return False
            elif kind=="word":
                if "decimal_min" in f:
                    if v!=f["decimal_min" if minimum else "decimal_max"]:return False
                elif len(v)!=(lo if minimum else hi):return False
            elif kind=="ints":
                if f.get("unique"):
                    expected=range(lo,lo+len(v)) if minimum else range(hi-len(v)+1,hi+1)
                    if sorted(v)!=list(expected):return False
                elif any(x!=(lo if minimum else hi) for x in v):return False
            elif kind=="matrix":
                if "ones" in f:
                    if v!=matrix_binary(f,None,side):return False
                elif any(x!=(lo if minimum else hi) for row in v for x in row):return False
            elif kind=="edges" and definition>=2:
                from .v4_domain_graph import check_edges
                try:check_edges(f,v,body)
                except ValueError:return False
                weights=f.get("weights")
                if weights and any(row[2]!=weights["min" if minimum else "max"] for row in v):return False
            elif kind=="records":
                # R6: every cell at its column's resolved bound.
                if any(x!=(a if minimum else b) for row in v for x,(a,b) in zip(row,d.columns)):return False
            else:return False
    return True

def row_levels(manifest,row,definition=COVERAGE_DEFINITION):
    # Minimum/maximum require actual values, even when a generator intended
    # a different level. Other labels describe strategies, not full semantics.
    out={row["level"]} if row["level"] not in ("minimum","maximum") else set()
    for level in ("minimum","maximum"):
        if extent_matches(manifest,row["case"],level,definition):out.add(level)
    return out

def coverage(manifest, rows, definition=COVERAGE_DEFINITION):
    result=dict.fromkeys(LEVELS,0)
    for row in rows:
        for level in row_levels(manifest,row,definition):result[level]+=1
    return result

def finite_bodies(manifest, cap=16):
    """Exact Cartesian product for small scalar/finite-token bodies only."""
    if flow_fields(manifest):return []  # rows have dependent state, not a Cartesian product
    names=[];domains=[]
    for f in manifest["fields"]:
        if f["kind"]=="int" and f["max"]-f["min"]+1<=cap:
            domain=list(range(f["min"],f["max"]+1))
        elif f["kind"]=="word" and "choices" in f:
            domain=list(f["choices"])
        else:return []
        names.append(f["name"]);domains.append(domain)
        if prod(map(len,domains))>cap:return []
    if not domains:return []
    out=[]
    for values in product(*domains):
        body=dict(zip(names,values))
        # For repeated inputs, per-body validity is verified again on the
        # fully assembled count/body input. Never ignore scalar relations.
        if any(not bounds(manifest,f,body)[0]<=body[f["name"]]<=bounds(manifest,f,body)[1]
               for f in manifest["fields"] if f["kind"]=="int"):continue
        # R7: "ne" relations exclude single values.
        if any(body[r["right"]]==body[r["left"]]+r.get("offset",0) for r in manifest.get("relations",[]) if r["op"]=="ne"):continue
        out.append(body)
    return out

def finite_coverage(manifest,rows):
    if type(manifest) is GrammarPlan:
        cases=manifest.finite_cases()
        if cases is None:return {"applicable":False}
        seen={identity(manifest,row["case"]) for row in rows}
        missing=[c for c in cases if identity(manifest,c) not in seen]
        return {"applicable":True,"scope":"exact complete legal composed inputs; not independent body combinations",
                "possible":len(cases),"covered":len(cases)-len(missing),"missing":missing,
                "isolated":len(cases)-len(missing),"missing_isolated":missing}
    bodies=finite_bodies(manifest)
    if not bodies:return {"applicable":False}
    seen=set();isolated=set()
    repeated="repeat" in manifest
    for row in rows:
        items=row["case"]["cases"] if repeated else [row["case"]]
        keys=[tuple((k,body[k]) for k in bodies[0]) for body in items]
        seen.update(keys)
        if (not repeated or row["case"]["t"]==manifest["repeat"]["min"]) and len(set(keys))==1:
            isolated.add(keys[0])
    missing=[b for b in bodies if tuple(b.items()) not in seen]
    missing_isolated=[b for b in bodies if tuple(b.items()) not in isolated]
    return {"applicable":True,"scope":"distinct legal scalar body combinations; isolation uses minimum repeat count; not complete sequences",
            "possible":len(bodies),"covered":len(bodies)-len(missing),"missing":missing,
            "isolated":len(bodies)-len(missing_isolated),"missing_isolated":missing_isolated}

def finite_cases(manifest,rows):
    """Test each small-domain body in isolation, then ensure mixed coverage."""
    info=finite_coverage(manifest,rows)
    if not info["applicable"]:return
    if type(manifest) is GrammarPlan:
        yield from info["missing"];return
    if "repeat" not in manifest:
        yield from info["missing"]
        return
    low,high=manifest["repeat"]["min"],manifest["repeat"]["max"]
    for body in info["missing_isolated"]:
        yield {"t":low,"cases":[deepcopy(body) for _ in range(low)]}
    missing=info["missing"]
    for i in range(0,len(missing),high):
        group=deepcopy(missing[i:i+high])
        group.extend(deepcopy(group[-1]) for _ in range(max(0,low-len(group))))
        yield {"t":len(group),"cases":group}

def relation_proposals(manifest,rows,existing):
    """Propose falsifiable transformations from small, already saved inputs."""
    # A native repeat is not evidence of independent test-case semantics.
    if type(manifest) is GrammarPlan or "repeat" not in manifest:return
    seen={(r["kind"],r["source_test"],r["followup_test"]) for r in existing}
    kinds={r["kind"] for r in existing}
    ordered=sorted(rows,key=lambda r:(r["case"]["t"],r["id"]))
    aggregate=manifest["output"]=="tokens" and any(r["case"]["t"]>1 and _integer_output(r) is not None for r in ordered)
    singleton=next((r for r in ordered if r["case"]["t"]==1 and _integer_output(r) is not None),None) if aggregate else None
    for r in ordered:
        case=r["case"];bodies=case["cases"];n=case["t"]
        lines=r["expected"].splitlines()
        candidates=[]
        if n>=2 and len(lines)==n and "reverse_repeated_output_lines" not in kinds:
            candidates.append(("reverse_repeated_output_lines",{"t":n,"cases":list(reversed(bodies))},"\n".join(reversed(lines)),{}))
        if aggregate and n>=2 and _integer_output(r) is not None and "reverse_rows_aggregate_invariant" not in kinds:
            candidates.append(("reverse_rows_aggregate_invariant",{"t":n,"cases":list(reversed(bodies))},r["expected"],{}))
        # A column swap is only proposed when all body fields have identical
        # binary scalar domains. Validation checks any additional constraints.
        fields=manifest["fields"]
        if aggregate and _integer_output(r) is not None and len(fields)>=2 and all(f["kind"]=="int" and f["min"]==0 and f["max"]==1 for f in fields) and "swap_binary_columns_invariant" not in kinds:
            a,b=fields[0]["name"],fields[-1]["name"]
            swapped=[{**body,a:body[b],b:body[a]} for body in bodies]
            candidates.append(("swap_binary_columns_invariant",{"t":n,"cases":swapped},r["expected"],{"columns":[a,b]}))
        # Additivity is a hypothesis, tested against a separately executed
        # single-row input; no semantic assumption about the reference.
        if singleton and _integer_output(r) is not None and n<manifest["repeat"]["max"] and "append_row_additive" not in kinds:
            c={"t":n+1,"cases":[*bodies,*singleton["case"]["cases"]]}
            candidates.append(("append_row_additive",c,str(_integer_output(r)+_integer_output(singleton)),{"addend_test":singleton["id"]}))
        for kind,c,expected,extra in candidates:
            if c==case:continue
            try:
                stdin=serialize(manifest,c)
                if parse_stdin(manifest,stdin)!=c:continue
            except (ValueError,TypeError,KeyError,OverflowError):continue
            follow=sha(stdin)
            if (kind,r["id"],follow) in seen:continue
            yield {"kind":kind,"source":r,"case":c,"follow":follow,"predicted":expected,**extra}

def verified_relation_prediction(relation,by_test):
    """Reconstruct the observed transformation/prediction for new relation kinds."""
    base=by_test[relation["source_test"]];follow=by_test[relation["followup_test"]]
    n=base["case"]["t"];bodies=base["case"]["cases"];kind=relation["kind"]
    if kind=="reverse_rows_aggregate_invariant":
        case={"t":n,"cases":list(reversed(bodies))};prediction=base["expected"]
    elif kind=="swap_binary_columns_invariant":
        a,b=relation["columns"]
        if a==b:raise ValueError("Duplicate column in relation")
        case={"t":n,"cases":[{**body,a:body[b],b:body[a]} for body in bodies]};prediction=base["expected"]
    elif kind=="append_row_additive":
        extra=by_test[relation["addend_test"]]
        if extra["case"]["t"]!=1:raise ValueError("Addend must be a single-body observation")
        case={"t":n+1,"cases":[*bodies,*extra["case"]["cases"]]}
        x,y=_integer_output(base),_integer_output(extra)
        if x is None or y is None:raise ValueError("Non-scalar relation output")
        prediction=str(x+y)
    else:return None
    if case!=follow["case"] or base["case"]==case:raise ValueError("Relation transformation does not match saved input")
    return prediction

AGGREGATE_RELATIONS={"reverse_rows_aggregate_invariant","swap_binary_columns_invariant","append_row_additive"}

def _integer_output(row):
    text=row["expected"].strip()
    if len(text)>100 or not text.lstrip("-+").isdigit():return None
    try:return int(text)
    except ValueError:return None

def relation_summary(relations):
    candidates=[r for r in relations if r["authority"]=="unreviewed_candidate"]
    return {"supported_on_observed_pair":sum(r["reference_observation"]=="accepted" for r in candidates),
            "falsified_on_observed_pair":sum(r["reference_observation"]=="rejected" for r in candidates),
            "inconclusive":sum(r["reference_observation"] not in ("accepted","rejected") for r in candidates),
            "scope":"finite observations; no independent verdict authority"}

def mutation_summary(candidates):
    families={}
    for m in candidates:
        r=families.setdefault(m["family"],{"proposed":0,"confirmed":0})
        r["proposed"]+=1;r["confirmed"]+=int(m["status"]=="KILLED_WRONG_ANSWER")
    return families

def action_summary(decisions):
    """Current-run feedback, not cross-problem approved knowledge."""
    out={}
    for d in decisions:
        tool=d.get("decision",{}).get("tool")
        if not tool or d.get("status") not in ("executed","rejected_or_unavailable"):continue
        r=out.setdefault(tool,{"attempts":0,"new_tests":0,"new_kills":0,"no_progress":0})
        r["attempts"]+=1
        r["new_tests"]+=d.get("new_tests",0);r["new_kills"]+=d.get("new_kills",0)
        r["no_progress"]+=int(not(d.get("new_tests") or d.get("new_kills")))
    return out
