"""Evidence review for internal composed grammar drafts.

Exact quotations and literal matches are review aids, not semantic proof.
The projection is deliberately read-only, never an owner approval or a
public package. It binds the full grammar, output policy and source text.
"""
import hashlib,re
from .v4_contracts import digest
from .v4_domain_grammar import GrammarPlan
from .v4_draft_review import literal_numbers
from .v4_isolation import MAX_INPUT, MAX_OUTPUT
from .v4_provider import validated_result

SCOPE="private_composed_source_review_v1"
MAX_QUOTE=1200
MAX_EVIDENCE=1024

def _sections(statement):
    if type(statement) is not str or not 1<=len(statement)<=8000:
        raise ValueError("Invalid statement")
    # Sample headings must never stand in for the actual specification.
    tail=re.search(r"(?m)^(?:Examples?|Note|Notes)[ \t]*\r?$",statement)
    limit=tail.start() if tail else len(statement)
    source=statement[:limit]
    starts=list(re.finditer(r"(?m)^Input[ \t]*\r?$",source))
    ends=list(re.finditer(r"(?m)^Output[ \t]*\r?$",source))
    if len(starts)!=1 or len(ends)!=1 or starts[0].end()>=ends[0].start():
        raise ValueError("Explicit Input and Output sections required before examples")
    a,b=starts[0],ends[0]
    if not source[a.end():b.start()].strip() or not source[b.end():].strip():
        raise ValueError("Empty Input or Output section")
    return {"input":(a.end(),b.start()),"output":(b.end(),limit)}

def claims_for(plan,output):
    if type(plan) is not GrammarPlan or output not in ("tokens","exact"):
        raise ValueError("Unsupported composed review policy")
    claims=[]
    def add(path,kind,value,section="input"):
        claims.append({"path":path,"kind":kind,"value":value,"section":section})
    def walk(steps,path):
        for index,step in enumerate(steps):
            base=f"{path}/{index}"
            if "repeat" in step:
                r=step["repeat"];p=base+"/repeat"
                add(p+"/count","repeat_count",r["count"])
                walk(r["body"],p+"/body")
            else:
                add(base+"/line","line_layout",[f["name"] for f in step["line"]])
                for j,field in enumerate(step["line"]):
                    p=f"{base}/line/{j}"
                    # Interval union membership is independent of endpoint matches.
                    if len(field["ranges"])>1:add(p+"/ranges","interval_union",field["ranges"])
                    for k,(lo,hi) in enumerate(field["ranges"]):
                        add(f"{p}/ranges/{k}/0","lower_bound",lo)
                        add(f"{p}/ranges/{k}/1","upper_bound",hi)
                    for key,kind in (("length","list_length"),("upper","dependent_upper"),("sum_max","sum_ceiling")):
                        if key in field:add(p+"/"+key,kind,field[key])
    walk(plan.describe()["steps"],"/steps")
    add("/output","output_policy",output,"output")
    return claims

def review_draft(statement,grammar,output,evidence=(),*,samples=()):
    sections=_sections(statement)
    plan=GrammarPlan.compile(grammar)
    claims=claims_for(plan,output)
    known={c["path"]:c for c in claims}
    if type(evidence) not in (list,tuple) or len(evidence)>min(MAX_EVIDENCE,3*len(claims)):
        raise ValueError("Invalid composed evidence count")
    by_path={c["path"]:[] for c in claims}
    seen=set()
    for item in evidence:
        if type(item) is not dict or set(item)!={"path","quote"} or type(item["path"]) is not str or item["path"] not in known:
            raise ValueError("Unknown composed evidence claim")
        path=item["path"];quote=item["quote"]
        if type(quote) is not str or not 1<=len(quote)<=MAX_QUOTE or not quote.strip():
            raise ValueError("Invalid composed quotation")
        if (path,quote) in seen or len(by_path[path])>=3:
            raise ValueError("Duplicate or excessive composed quotation")
        seen.add((path,quote))
        c=known[path];lo,hi=sections[c["section"]]
        pos=statement.find(quote,lo,hi)
        ambiguous=pos>=0 and statement.find(quote,pos+1,hi)>=0
        exact=pos>=0 and not ambiguous
        literal=(str(c["value"]) in literal_numbers(quote)) if type(c["value"]) is int else None
        by_path[path].append({"quote":quote,"start":pos if exact else None,
             "end":pos+len(quote) if exact else None,
             "status":"ambiguous_quote" if ambiguous else "quote_not_in_section" if not exact else
                 "literal_unmatched_requires_review" if literal is False else
                 "literal_present_requires_semantic_review" if literal is True else "quote_present_requires_semantic_review"})
    checked=[]
    for c in claims:
        items=by_path[c["path"]]
        matched=any(x["status"] in ("literal_present_requires_semantic_review","quote_present_requires_semantic_review") for x in items)
        checked.append({**c,"quotations":items,"status":"pending_semantic_review" if matched else "missing_or_unmatched_evidence"})
    if type(samples) not in (list,tuple) or len(samples)>8:
        raise ValueError("Invalid source samples")
    observations=[]
    for index,sample in enumerate(samples,1):
        if type(sample) is not dict or not {"stdin","stdout"}<=set(sample) or type(sample["stdin"]) is not str or type(sample["stdout"]) is not str or len(sample["stdin"].encode("utf-8"))>MAX_INPUT or len(sample["stdout"].encode("utf-8"))>MAX_OUTPUT:
            raise ValueError("Invalid source sample")
        try:
            case=plan.parse(sample["stdin"])
            if plan.parse(plan.serialize(case))!=case:raise ValueError("Sample roundtrip mismatch")
        except ValueError as exc:
            observations.append({"index":index,"input_sha256":hashlib.sha256(sample["stdin"].encode()).hexdigest(),"status":"rejected","detail":str(exc)[:400]})
        else:
            observations.append({"index":index,"input_sha256":hashlib.sha256(sample["stdin"].encode()).hexdigest(),"status":"input_roundtrip_only"})
    return {"scope":SCOPE,"statement_sha256":hashlib.sha256(statement.encode("utf-8")).hexdigest(),
            "grammar_sha256":digest(plan.describe()),"output_policy":output,
            "sections":{key:{"start":lo,"end":hi} for key,(lo,hi) in sections.items()},
            "claims":checked,"missing_evidence":[x["path"] for x in checked if x["status"]=="missing_or_unmatched_evidence"],
            "samples":observations,"requires_semantic_review":True,"public_admission":False,
            "limitations":["Quotes cannot prove direction, scope, completeness or derived bounds.",
                           "Sample parsing does not verify expected outputs.",
                           "No owner approval or reference provenance is inferred."]}

def review_package(package,evidence=()):
    from .v4_composed_package import validate_composed_package
    plan=validate_composed_package(package)
    manifest=package["manifest"]
    report=review_draft(manifest["statement"],plan.describe(),manifest["output"],evidence,
                        samples=package.get("intake",{}).get("samples",[]))
    return {**report,"package_sha256":digest(package)}

def validate_review_report(package,report):
    """Recompute a stored private projection; reject stale/altered claims.

    This is a consistency check, not authentication or approval.
    """
    if type(report) is not dict or report.get("scope")!=SCOPE:
        raise ValueError("Invalid private review report")
    claims=report.get("claims")
    if type(claims) is not list or len(claims)>MAX_EVIDENCE:
        raise ValueError("Invalid review claims")
    evidence=[]
    for row in claims:
        if type(row) is not dict or type(row.get("quotations")) is not list or len(row["quotations"])>3:
            raise ValueError("Invalid review quotations")
        for q in row["quotations"]:
            if type(q) is not dict or "quote" not in q or "path" not in row:
                raise ValueError("Invalid review quotation")
            evidence.append({"path":row["path"],"quote":q["quote"]})
            if len(evidence)>MAX_EVIDENCE:raise ValueError("Excessive review quotations")
    expected=review_package(package,evidence)
    if report!=expected:raise ValueError("Stale or modified private review report")
    return expected

def source_excerpts(statement):
    """Exact bounded excerpts; IDs are local to the given statement."""
    sections=_sections(statement);result=[]
    for section,(start,end) in sections.items():
        for match in re.finditer(r"[^\r\n]+",statement[start:end]):
            quote=match.group().strip()
            if not quote or len(quote)>MAX_QUOTE:continue
            offset=start+match.start()+match.group().index(quote)
            result.append({"id":f"e{len(result)}","section":section,"quote":quote,
                           "start":offset,"end":offset+len(quote)})
    return result

def evidence_schema(claims,excerpts):
    paths=[c["path"] for c in claims]
    item={"type":"object","properties":{"path":{"enum":paths},"excerpt":{"enum":[e["id"] for e in excerpts]}},
          "required":["path","excerpt"],"additionalProperties":False}
    return {"type":"object","properties":{"mappings":{"type":"array","items":item,"maxItems":min(MAX_EVIDENCE,3*len(paths))}},
            "required":["mappings"],"additionalProperties":False}

def propose_evidence(provider,statement,grammar,output,*,samples=()):
    """One bounded advisory model proposal over exact source excerpt IDs.

    The provider cannot create or modify a quotation. A structurally valid
    mapping is not a valid mathematical interpretation; review_draft
    rechecks section and literal support, and preserves semantic review.
    """
    plan=GrammarPlan.compile(grammar);claims=claims_for(plan,output)
    excerpts=source_excerpts(statement)
    if not excerpts:return review_draft(statement,plan.describe(),output,samples=samples)
    schema=evidence_schema(claims,excerpts)
    data={"excerpts":[{k:e[k] for k in ("id","section","quote")} for e in excerpts],"claims":claims,
          "instruction":"Map each claim to a relevant exact excerpt ID in its section. Omit unsupported claims. An excerpt is not proof. Never change a constraint or claim approval. Return mappings only."}
    result=validated_result(provider.propose("contract_draft",data,schema),schema)
    by_id={e["id"]:e for e in excerpts}
    evidence=[{"path":m["path"],"quote":by_id[m["excerpt"]]["quote"]} for m in result["mappings"]]
    return review_draft(statement,plan.describe(),output,evidence,samples=samples)
