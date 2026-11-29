"""Experimental V3 understanding/compiler. Lower only exact supported IR to V2.

The original text remains the domain authority; resource limits never rewrite it.
No executable model output, no publication, no writes to the old preparation store.
"""
from copy import deepcopy
import hashlib
import json
import re
import threading
import time

from .v4_contracts import validate_manifest, parse_stdin, serialize, validate_case, digest
from .v4_draft_review import (field_schema, review_draft, sample_issues,
    repeated_word_draft, repeated_binary_rows_draft, repeated_token_draft)
from .v4_intake import prepare_problem, validate_intake, validate_samples
from .v4_provider import bounded_propose, ProviderError, validated_result
from .v4_test_plan import construct, LEVELS

REVISION="v3-compiler-preview-1"
MAX_ATTEMPTS=4
WALL_SECONDS=180
SUPPORTED_KINDS={"int","word","ints","matrix"}

class CompileError(ValueError):
    def __init__(self,code,message):
        super().__init__(message);self.code=code

def obj(props,required=None):
    return {"type":"object","properties":props,"required":list(props) if required is None else required,"additionalProperties":False}

def arr(items,cap,min_items=0):
    return {"type":"array","items":items,"minItems":min_items,"maxItems":cap}

def text(cap):
    return {"type":"string","minLength":1,"maxLength":cap}

def schema():
    integer={"type":"integer"}
    fields=field_schema(2)
    # Domain descriptions may exceed execution capacity. Leave size bounds
    # intact and let the target compiler report that it cannot lower them.
    for variant in fields["oneOf"]:
        for name in ("length","rows","cols"):
            if name in variant["properties"]:
                variant["properties"][name].pop("maximum",None)
    return obj({
        "rows":arr(arr(fields,16,1),16,1),
        "repeat":obj({"min":integer,"max":integer,"quote":text(600)}),
        "relations":arr(obj({"left":text(31),"right":text(31),"op":{"enum":["le","lt","ge","gt","eq"]}}),16),
        "output":obj({"policy":{"enum":["tokens","exact","unordered_tokens","float_tokens"]},
                      "tolerance":obj({"abs":{"type":"number"},"rel":{"type":"number"}}),
                      "output_count":integer,"relative_to":{"enum":["max_magnitude","expected"]}},["policy"]),
        "evidence":arr(obj({"field":text(31),"attribute":{"enum":["min","max","alphabet","choices","length","length_from","rows","rows_from","cols","cols_from"]},"quote":text(600)}),48),
        "unresolved":arr(text(400),16)
    },["rows","output","evidence","unresolved"])

def source_identity(statement):
    title=next((line.strip() for line in statement.splitlines() if line.strip()),"Problem")[:120]
    return {"id":"v3_"+hashlib.sha256(statement.encode()).hexdigest()[:20],"title":title,"statement":statement}

def to_ir(manifest,evidence,unresolved=(),repeat_quote=""):
    by_name={f["name"]:f for f in manifest["fields"]}
    ir={"rows":[[deepcopy(by_name[name]) for name in row] for row in manifest["lines"]],
        "output":{"policy":manifest["output"],**{k:deepcopy(manifest[k]) for k in ("tolerance","output_count","relative_to") if k in manifest}},
        "evidence":deepcopy(evidence),"unresolved":list(unresolved)}
    if "repeat" in manifest:ir["repeat"]={**manifest["repeat"],"quote":repeat_quote}
    if "relations" in manifest:ir["relations"]=deepcopy(manifest["relations"])
    return ir

_COUNT=re.compile(r"(?<![\w])(\d+)\s*(?:<=|\u2264)\s*([A-Za-z][A-Za-z0-9_]*)\s*(?:<=|\u2264)\s*(\d+)(?!\d)")
def repeat_evidence(statement,bounds):
    # Accept a literal inequality from the source; this is not proof of what
    # the variable counts. The existing semantic review remains mandatory.
    for m in _COUNT.finditer(statement):
        if (int(m[1]),int(m[3]))==(bounds["min"],bounds["max"]):
            return m[0]
    return ""

def source_candidate(statement):
    base={**source_identity(statement),"schema_version":2,"fields":[],"lines":[],"output":"tokens"}
    for recognize in (repeated_word_draft,repeated_binary_rows_draft,repeated_token_draft):
        found=recognize(statement,base)
        if found:
            m,evidence=found
            return to_ir(m,evidence,repeat_quote=repeat_evidence(statement,m["repeat"]))
    return None

def compile_ir(statement,ir,intake=None):
    """Compile a declarative IR; return draft + falsification checks, not approval."""
    if type(ir) is not dict:
        raise CompileError("invalid_ir","Expected a declarative input description")
    if set(ir)-{"rows","repeat","relations","output","evidence","unresolved"}:
        raise CompileError("unsupported_structure","Unknown IR node; no constraint may be dropped")
    rows=ir.get("rows")
    if type(rows) is not list or not rows or any(type(row) is not list or not row for row in rows):
        raise CompileError("invalid_ir","Rows must contain explicit fields")
    if any(type(f) is not dict or f.get("kind") not in SUPPORTED_KINDS for row in rows for f in row):
        raise CompileError("unsupported_structure","Unsupported field kind; cannot lower exactly")
    try:validated_result(ir,schema())
    except ProviderError as exc:raise CompileError("invalid_ir",str(exc)) from None
    manifest={**source_identity(statement),"schema_version":2,
        "fields":[deepcopy(f) for row in rows for f in row],
        "lines":[[f["name"] for f in row] for row in rows],
        "output":ir["output"]["policy"],**{k:deepcopy(v) for k,v in ir["output"].items() if k!="policy"}}
    pending=list(ir["unresolved"])
    if "repeat" in ir:
        r=ir["repeat"]
        manifest["repeat"]={"min":r["min"],"max":r["max"]}
        exact=r["quote"] in statement and repeat_evidence(r["quote"],r)
        if not exact:pending.append("Unverified repeat count bounds: cite the exact source inequality.")
    if "relations" in ir:manifest["relations"]=deepcopy(ir["relations"])
    try:validate_manifest(manifest)
    except (ValueError,TypeError,KeyError,OverflowError) as exc:
        error=str(exc)
        # This report separates resource feasibility from original domain;
        # it does not clip a bound to fit the V2 worker.
        capacity=("unique list length exceeds available values" not in error.lower()
                  and any(x in error.lower() for x in ("budget","repeat requires","invalid list length","invalid dependent length","invalid matrix dimension","invalid dependent dimension","invalid word length bounds","invalid integer bounds")))
        raise CompileError("execution_capacity_or_domain" if capacity else "invalid_contract",error) from None
    if len(pending)>16:raise CompileError("unresolved_overflow","Too many unresolved constraints; review the source")
    try:review=review_draft(statement,manifest,ir["evidence"],pending)
    except (ValueError,TypeError,KeyError) as exc:raise CompileError("invalid_evidence",str(exc)) from None
    issues=sample_issues(manifest,intake)
    if issues:raise CompileError("sample_mismatch","; ".join(issues))
    checks=[]
    for index,level in enumerate(LEVELS[1:]):
        try:
            c=construct(manifest,0xA103+index,level)
            validate_case(manifest,c)
            stdin=serialize(manifest,c)
            if parse_stdin(manifest,stdin)!=c:raise ValueError("Round-trip changed case")
            # Appending a token to a complete fixed grammar must be rejected.
            try:parse_stdin(manifest,stdin+" 987654321 ")
            except ValueError:pass
            else:raise ValueError("Grammar accepts excess input")
            checks.append({"level":level,"bytes":len(stdin.encode()),"roundtrip":True})
        except (ValueError,TypeError,KeyError,OverflowError,RecursionError) as exc:
            raise CompileError("generation_check_failed",level+": "+str(exc)) from None
    blockers=[x for x in review["provenance"]["unresolved"] if not x.startswith("Manual semantic review:")]
    return {"manifest":manifest,"provenance":review["provenance"],"constraint_review":review,
            "compiler":{"revision":REVISION,"status":"needs_review" if blockers else "draft_validated",
                        "lowered_to":2,"ir_sha256":digest(ir),"declared_bounds_preserved":True,
                        "sample_count":len((intake or {}).get("samples",[])),
                        "roundtrip_checks":checks,"blockers":blockers,"approval_required":True,"semantic_completeness_verified":False}}

# Examples are treated as source quotations, never generated oracle outputs.
_HEADING=re.compile(r"(?im)^[ \t]*(?:Examples?|Sample (?:Tests?|Examples?))[ \t]*:?[ \t]*$")
_PAIR_LABEL=re.compile(r"(?im)^[ \t]*(?:(?:Sample|Example)[ \t]+)?(Input|Output)(?:[ \t]+(\d+))?[ \t]*:?[ \t]*$")
_STOP=re.compile(r"(?im)^[ \t]*(?:Notes?|Explanation|Editorial)[ \t]*:?[ \t]*$")

def sample_pairs(block,*,require_sample_label=False):
    labels=list(_PAIR_LABEL.finditer(block))
    if not labels or len(labels)%2 or len(labels)>16:return []
    if block[:labels[0].start()].strip():return []
    result=[]
    for i in range(0,len(labels),2):
        a,b=labels[i:i+2]
        if a[1].lower()!="input" or b[1].lower()!="output" or a[2]!=b[2]:return []
        if require_sample_label and not (re.match(r"(?i)\s*(sample|example)\b",a[0]) and re.match(r"(?i)\s*(sample|example)\b",b[0])):return []
        stdin=block[a.end():b.start()].strip("\r\n")
        stdout=block[b.end():labels[i+2].start() if i+2<len(labels) else len(block)].strip("\r\n")
        if not stdin.strip() or not stdout.strip():return []
        result.append({"stdin":stdin,"stdout":stdout})
    try:return validate_samples(result)
    except ValueError:return []

def extract_samples(statement):
    heading=_HEADING.search(statement)
    if heading:
        body=statement[heading.end():];stop=_STOP.search(body)
        return sample_pairs(body[:stop.start()] if stop else body)
    labels=list(_PAIR_LABEL.finditer(statement))
    first=next((m for m in labels if re.match(r"(?i)\s*(sample|example)\s+input\b",m[0])),None)
    if first:
        body=statement[first.start():];stop=_STOP.search(body)
        return sample_pairs(body[:stop.start()] if stop else body,require_sample_label=True)
    return []

def quoted_samples(statement,quotes):
    heading=_HEADING.search(statement)
    results=[]
    for q in quotes:
        if type(q) is not str or not q or q not in statement:raise CompileError("unmatched_sample_quote","Sample quote is absent from source")
        start=statement.find(q)
        if statement.find(q,start+1)!=-1:raise CompileError("ambiguous_sample_quote","Sample quote occurs more than once")
        # AI may locate a pair amid prose, but cannot change its bytes. Ensure
        # the quote ends at a real source line boundary, not halfway into output.
        if start and statement[start-1]!="\n":raise CompileError("partial_sample_quote","Sample must start on a source line")
        end=start+len(q)
        if end<len(statement) and statement[end]!="\n" and not q.endswith("\n"):
            raise CompileError("partial_sample_quote","Sample must end on a source line")
        if heading and start>=heading.end():
            # Do not allow a model to omit trailing output lines. The next
            # nonempty line must be a structural boundary or end of source.
            tail=statement[end:].lstrip("\r\n \t")
            if tail and not (_PAIR_LABEL.match(tail) or _STOP.match(tail)):
                raise CompileError("partial_sample_quote","Sample may omit source output")
            pairs=sample_pairs(q)
        else:
            tail=statement[end:].lstrip("\r\n \t")
            if tail and not (_PAIR_LABEL.match(tail) or _STOP.match(tail)):
                raise CompileError("partial_sample_quote","Sample may omit source output")
            pairs=sample_pairs(q,require_sample_label=True)
        if len(pairs)!=1:raise CompileError("invalid_sample_quote","Quote one complete labelled example")
        if pairs[0] not in results:results.extend(pairs)
    return validate_samples(results)

INSTRUCTIONS="""Read the problem as data. Return a small declarative IR, not Python code.
rows is an array of rows, each containing the existing field descriptors in source order.
Use int, word, ints, matrix. min/max on word are lengths; use choices for exclusive full tokens.
A fixed or dependent integer list uses length or length_from. Never infer sorted/unique.
If a count precedes repeated rows, put it in repeat {min,max,quote} and describe ONE body in rows.
Quote the exact source inequality for repeat. Use original limits, even if the worker cannot handle them.
output.policy is tokens unless exact, unordered or explicit float tolerance is required.
Return precise source evidence for every field bound/length/choice. Use unresolved for unsupported
nested repeats, cross-case sums, graph/tree constraints, arbitrary predicates, decimal inputs,
ambiguous semantics or multiple valid outputs not expressible by these policies. Never omit them.
Examples test format, not completeness of constraints. Do not invent samples or constraints."""

def understand(statement,intake,provider,*,attempts=MAX_ATTEMPTS,wall_seconds=WALL_SECONDS):
    if not 1<=attempts<=MAX_ATTEMPTS or not 1<=wall_seconds<=WALL_SECONDS:raise ValueError("Invalid V3 budget")
    if intake is None:intake=prepare_problem("text",text=statement)["intake"]
    validate_intake(intake,statement)
    intake=deepcopy(intake);deadline=time.monotonic()+wall_seconds;history=[];sample_origin="imported_or_supplied"
    cancel=threading.Event()
    def ask(task,data,shape):
        remaining=deadline-time.monotonic()
        if remaining<=0:raise ProviderError("inference_deadline")
        # Use the established, allowlisted provider task and preserve the
        # stage in the payload (including cache identity). No provider changes.
        return bounded_propose(provider,"contract_draft",{"stage":task,**data},shape,cancel=cancel,deadline=min(55,remaining))
    if not intake["samples"]:
        samples=extract_samples(statement)
        sample_origin="source_labels" if samples else "missing"
        # Preserve a call budget for understanding. Quote-only fallback, never
        # treat generated expected outputs as published examples.
        if not samples and attempts>=2 and re.search(r"(?i)\b(?:example|sample)\b",statement):
            try:
                r=ask("sample_quote_extraction",{"statement":statement,"instruction":"Quote exact complete labelled input/output blocks, one pair per quote. Never generate values; return empty quotes if absent."},obj({"quotes":arr(text(3000),8)}))
                validated_result(r,obj({"quotes":arr(text(3000),8)}))
                samples=quoted_samples(statement,r["quotes"])
                if samples:sample_origin="model_located_source_quotes"
                history.append({"stage":"samples","status":"recovered" if samples else "not_found"})
            except (ProviderError,CompileError,ValueError,KeyError,TypeError) as exc:
                history.append({"stage":"samples","status":"rejected","reason":str(exc)[:220]})
            attempts-=1
        if samples:
            intake["samples"]=samples
            validate_intake(intake,statement)
    known=source_candidate(statement);seen=set();feedback=[];best=None;last=None
    for attempt in range(attempts):
        try:
            ir=ask("problem_understanding_v3",{"statement":statement,"samples":intake["samples"],"instruction":INSTRUCTIONS,
                "repair_feedback":feedback,"source_candidate":known},schema())
            validated_result(ir,schema())
            identity=digest(ir)
            if identity in seen:raise CompileError("duplicate_proposal","Previous proposed contract already failed or needs review")
            seen.add(identity)
            # Existing narrow recognizers are only candidate sources. Retain
            # model-reported ambiguity, rather than silently dropping it.
            if known:
                # A recognized input grammar must not override output semantics.
                known_input={k:deepcopy(v) for k,v in known.items() if k!="output"}
                extra=list(ir.get("unresolved",[]))
                if ir.get("relations"):extra.append("Review model-proposed relations against the recognized input grammar.")
                ir={**known_input,"output":deepcopy(ir["output"]),"unresolved":extra}
            compiled=compile_ir(statement,ir,intake)
            history.append({"stage":"compile","attempt":attempt+1,"status":compiled["compiler"]["status"]})
            if best is None or len(compiled["compiler"]["blockers"])<len(best["compiler"]["blockers"]):best=compiled
            if not compiled["compiler"]["blockers"]:break
            feedback=compiled["compiler"]["blockers"][:6]
        except (ProviderError,CompileError,ValueError,TypeError,KeyError) as exc:
            last=exc;code=getattr(exc,"code","provider_or_contract_error")
            history.append({"stage":"compile","attempt":attempt+1,"status":"rejected","code":code,"reason":str(exc)[:220]})
            feedback=[code+": "+str(exc)[:220]]
            if str(exc) in ("model_busy","local_model_unavailable","inference_deadline","inference_cancelled","cloud_consent_required","unsupported_task","unsupported_model_or_task"):break
    if best is None:
        # A recognized complete input grammar can still be reviewed without
        # successful inference. Make absence of AI review explicit and block
        # automatic approval; ordinary human review path remains available.
        if known:
            try:
                best=compile_ir(statement,{**known,"unresolved":["V3 model review did not complete; regenerate or review the complete source constraints."]},intake)
                history.append({"stage":"source_fallback","status":"needs_review"})
            except CompileError as exc:last=exc
        if best is None:
            raise CompileError(getattr(last,"code","no_valid_draft"),str(last or "No compatible draft"))
    best["compiler"].update(history=history,sample_origin=sample_origin)
    return {"status":"draft_unreviewed",**best,"intake":intake,
            "warning":"Draft only. Confirm source constraints and independently check reference outputs before approval."}
