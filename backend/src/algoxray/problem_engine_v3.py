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
from .v4_draft_review import field_schema, records_schema, review_draft, sample_issues
from .v4_intake import prepare_problem, validate_intake, validate_samples
from .v4_provider import bounded_propose, ProviderError, validated_result
from .v4_test_plan import construct, LEVELS
from .v4_clause_coverage import clause_coverage, formula_gap, note_blocks, public, repair_hint, stating_sentences
from .v4_sample_skeleton import sample_skeleton, skeleton_hint, frame as skeleton_frame, holds as skeleton_holds, seen_values

REVISION="v3-compiler-preview-9"
MAX_ATTEMPTS=4
WALL_SECONDS=180
SUPPORTED_KINDS={"int","word","ints","matrix","edges","records"}
# Issued by the compiler, never a model note: it always blocks.
FALLBACK_NOTE="V3 model review did not complete; regenerate or review the complete source constraints."

class CompileError(ValueError):
    def __init__(self,code,message):
        super().__init__(message);self.code=code

def obj(props,required=None):
    return {"type":"object","properties":props,"required":list(props) if required is None else required,"additionalProperties":False}

def arr(items,cap,min_items=0):
    return {"type":"array","items":items,"minItems":min_items,"maxItems":cap}

def text(cap):
    return {"type":"string","minLength":1,"maxLength":cap}

def core_field_schema():
    """Field shapes offered to the model on the dynamic path.

    Only general value types are offered; optional attributes are not
    required, so constrained decoding cannot force a model to emit them.
    Problem-specific legacy flags stay valid for stored packages and the
    exact-source path, but semantics they encoded are written as constraints.
    """
    name={"type":"string","pattern":"^[a-z][a-z0-9_]{0,30}$"};number={"type":"integer"};label={"type":"string"}
    def variant(kind,required,optional=None):
        props={"name":name,"kind":{"const":kind},"min":number,"max":number,**required,**(optional or {})}
        return {"type":"object","properties":props,"required":["name","kind","min","max",*required],"additionalProperties":False}
    # R7: "allowed", "char_counts" and "subsequence_of" are not offered to constrained decoding: with
    # them the local model rewrote unrelated list lengths (length 1 with min_from n). The source rules
    # derive them from the statement, and a draft that does declare them is accepted (field_schema(2)).
    flags={"sorted":{"type":"boolean"},"descending":{"type":"boolean"},"unique":{"type":"boolean"},"min_from":label,"max_from":label}
    digits={"type":"string","pattern":"^[1-9][0-9]{0,39}$"}
    variants=[variant("int",{}),
              variant("word",{"alphabet":label},{"length_from":label}),
              variant("word",{"choices":{"type":"array","minItems":1,"maxItems":64,"items":{"type":"string","minLength":1,"maxLength":100}}}),
              variant("word",{"alphabet":{"const":"0123456789"},"decimal_min":digits,"decimal_max":digits}),
              variant("ints",{"length":{"type":"integer","minimum":0}},flags),
              variant("ints",{"length_from":label},{**flags,"length_offset":{"type":"integer","minimum":-3,"maximum":3}})]
    for rows in ("rows","rows_from"):
        for cols in ("cols","cols_from"):
            variants.append(variant("matrix",{rows:label if rows.endswith("_from") else {"type":"integer","minimum":1},
                                               cols:label if cols.endswith("_from") else {"type":"integer","minimum":1}}, {"alphabet":label}))
    graph={"base":{"enum":[0,1]},"directed":{"type":"boolean"},"simple":{"type":"boolean"},"connected":{"type":"boolean"},
           "acyclic":{"type":"boolean"},"weights":{"type":"object","properties":{"min":number,"max":number},"required":["min","max"],"additionalProperties":False}}
    variants.append(variant("edges",{"vertices_from":label,"count_from":label},graph))
    variants.append(variant("edges",{"vertices_from":label,"tree":{"const":True}},{k:v for k,v in graph.items() if k not in ("directed","acyclic","connected")}))
    variants.append(records_schema())
    return {"oneOf":variants}

def schema(core=False):
    integer={"type":"integer"}
    fields=core_field_schema() if core else field_schema(2)
    # Domain descriptions may exceed execution capacity. Leave size bounds
    # intact and let the target compiler report that it cannot lower them.
    for variant in fields["oneOf"]:
        for name in ("length","rows","cols"):
            if name in variant["properties"]:
                variant["properties"][name].pop("maximum",None)
    return obj({
        "rows":arr(arr(fields,16,1),16,1),
        "repeat":obj({"min":integer,"max":integer,"quote":text(600)}),
        # R7: "ne" and an optional integer offset (left + offset op right: "k <= n-1" is n, k, ge, -1).
        "relations":arr(obj({"left":text(31),"right":text(31),"op":{"enum":["le","lt","ge","gt","eq","ne"]},"offset":integer},["left","right","op"]),16),
        "output":obj({"policy":{"enum":["tokens","exact","unordered_tokens","float_tokens"]},
                      "tolerance":obj({"abs":{"type":"number"},"rel":{"type":"number"}}),
                      "output_count":integer,"relative_to":{"enum":["max_magnitude","expected"]}},["policy"]),
        "evidence":arr(obj({"field":text(31),"attribute":{"enum":["min","max","alphabet","choices","length","length_from","rows","rows_from","cols","cols_from","ones","separator","required_groups","exclude_repeated_token","max_from_factor","positive_steps_from","flow_role","decimal_min","decimal_max",
                                                                    "vertices_from","count_from","base","directed","simple","connected","tree","acyclic","weights","length_offset","count_offset",
                                                                    "allowed","char_counts","subsequence_of"]},"quote":text(600)}),48),
        # Guarantees between fields of one input body, in the closed data-only
        # expression language (v4_domain_expr). The compiler verifies them.
        "constraints":arr(obj({"predicate":{"type":"object"},"quote":text(600)}),16),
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
    """R6: the problem-specific source templates were removed (RULE_COUNT_AR.md);
    every statement goes through the model draft and the general compiler rules.
    Kept so that measurement tools written against it still run."""
    return None

NOTE_GUIDANCE=("unresolved is only for an input guarantee of the source that the draft does not represent, quoted exactly. "
    "Remove remarks about integer overflow, data types, languages, algorithms, complexity or the output, "
    "and questions about what a term of the story or a standard notion means (a leaf, a tree, a bipartite graph, a cycle): "
    "those are not missing input guarantees. Each remaining item must contain the exact sentence of the statement it refers to. "
    "If every input guarantee is represented, write exactly: The statement does not provide any further input constraints.")

def compile_ir(statement,ir,intake=None,echo_of=None):
    """Compile a declarative IR; return draft + falsification checks, not approval."""
    if type(ir) is not dict:
        raise CompileError("invalid_ir","Expected a declarative input description")
    if set(ir)-{"rows","repeat","relations","constraints","output","evidence","unresolved"}:
        raise CompileError("unsupported_structure","Unknown IR node; no constraint may be dropped")
    ir,canonical_notes=canonical_ir(ir,echo_of)
    rows=ir.get("rows")
    if type(rows) is not list or not rows or any(type(row) is not list or not row for row in rows):
        raise CompileError("invalid_ir","Rows must contain explicit fields")
    if any(type(f) is not dict or f.get("kind") not in SUPPORTED_KINDS for row in rows for f in row):
        raise CompileError("unsupported_structure","Unsupported field kind; cannot lower exactly")
    try:validated_result(ir,schema())
    except ProviderError as exc:
        # The dynamic path proposes core shapes with optional attributes.
        try:validated_result(ir,schema(core=True))
        except ProviderError:raise CompileError("invalid_ir",str(exc)) from None
    manifest={**source_identity(statement),"schema_version":2,
        "fields":[deepcopy(f) for row in rows for f in row],
        "lines":[[f["name"] for f in row] for row in rows],
        "output":ir["output"]["policy"],**{k:deepcopy(v) for k,v in ir["output"].items() if k!="policy"}}
    # An edge list's endpoint range follows from base and its vertex count.
    by_name={f["name"]:f for f in manifest["fields"]}
    for f in manifest["fields"]:
        parent=by_name.get(f.get("vertices_from")) if f.get("kind")=="edges" else None
        if parent and parent.get("kind")=="int":
            f["min"]=f.get("base",1);f["max"]=f.get("base",1)+parent["max"]-1
        # R6: a record block's min/max are the envelope of its columns.
        _records_envelope(f)
        # A closed set of words fixes its own length range.
        # R7: single characters offered as "choices" of a word longer than one character are its
        # alphabet ("a string of length n of '.', '#', 'G' and 'T'"), not a set of one-letter tokens.
        if (f.get("kind")=="word" and type(f.get("choices")) is list and len(f["choices"])>=2 and type(f.get("max")) is int and f["max"]>1
                and all(type(x) is str and len(x)==1 for x in f["choices"])
                # Checker (suspected): only when a published sample has a token of two or more of these characters.
                and any(len(tok)>=2 and set(tok)<=set(f["choices"]) for sample in (intake or {}).get("samples",[])
                        for tok in str(sample.get("stdin","")).split())):
            f["alphabet"]="".join(dict.fromkeys(f.pop("choices")))
            canonical_notes.append("%s choices %s read as the alphabet of a word of length %s..%s"%(f["name"],f["alphabet"],f.get("min"),f["max"]))
            ir={**ir,"evidence":[e for e in ir.get("evidence") or [] if not (type(e) is dict and e.get("field")==f["name"] and e.get("attribute")=="choices")]}
        if f.get("kind")=="word" and type(f.get("choices")) is list and f["choices"] and all(type(x) is str for x in f["choices"]):
            span=(min(map(len,f["choices"])),max(map(len,f["choices"])))
            if (f.get("min"),f.get("max"))!=span:
                canonical_notes.append("%s length range %s..%s replaced by %d..%d: the lengths of its listed choices"%(f["name"],f.get("min"),f.get("max"),*span))
                f["min"],f["max"]=span
    # DE-18: a note that only advises a wide integer type ("use 64-bit integers") states no input constraint.
    from .v4_clause_coverage import _DATA_TYPE
    pending=[u for u in ir["unresolved"] if not (type(u) is str and _DATA_TYPE.search(u) and not re.search(r"[\u2264\u2265<>=]|\\[lg]eq?\b",u))];repeat_quote=""
    if "repeat" in ir:
        r=ir["repeat"]
        manifest["repeat"]={"min":r["min"],"max":r["max"]}
        exact=r["quote"] in statement and repeat_evidence(r["quote"],r)
        if not exact:pending.append("Unverified repeat count bounds: cite the exact source inequality.")
        else:repeat_quote=r["quote"]
    if "relations" in ir:manifest["relations"]=deepcopy(ir["relations"])
    for note in quoted_field_bounds(manifest,ir.get("evidence",[])):
        canonical_notes.append(note)
    for note in unsupported_element_refs(manifest,ir.get("evidence",[])):
        canonical_notes.append(note)
    ir,parity_notes=parity_constraints(statement,ir,manifest)
    canonical_notes.extend(parity_notes)
    ir,unequal_notes=unequal_constraints(statement,ir,manifest)
    canonical_notes.extend(unequal_notes)
    ir,product_notes=product_constraints(statement,ir,manifest)
    canonical_notes.extend(product_notes)
    if ir.get("constraints"):
        items=ir["constraints"]
        if type(items) is not list or any(type(c) is not dict or set(c)!={"predicate","quote"} for c in items):
            raise CompileError("invalid_ir","Each constraint needs exactly predicate and quote")
        manifest["constraints"]=[deepcopy(c["predicate"]) for c in items]
        for i,c in enumerate(items):
            # The compiler proves syntax, domains and constructibility; it
            # cannot prove that the predicate means what the sentence says.
            if type(c["quote"]) is not str or not c["quote"].strip() or not constraint_quote_found(c["quote"],statement):
                pending.append("Unverified guarantee evidence for constraint %d: cite the exact source sentence."%(i+1))
            canonical_notes.append("constraint %d must express exactly: %s"%(i+1,str(c["quote"])[:300]))
    # Derive explicit graph guarantees before validating the model's shape.
    # This is safe only with a single edge list; multiple graph ownership
    # remains a semantic-review blocker rather than binding to the wrong field.
    from .v4_clause_coverage import explicit_graph_guarantees
    edge_fields=[f for f in manifest["fields"] if f.get("kind")=="edges"]
    if len(edge_fields)==1:
        edge=edge_fields[0]
        for flag,quotes in explicit_graph_guarantees(statement).items():
            if flag=="tree" and ("count" in edge or "count_from" in edge):continue
            if not edge.get(flag):
                edge[flag]=True
                canonical_notes.append("graph guarantee derived from source: "+edge["name"]+"."+flag)
    graph_notes,graph_evidence=canonical_graph_counts(statement,manifest,ir.get("evidence",[]))
    if graph_notes:
        canonical_notes.extend(graph_notes);ir={**ir,"evidence":graph_evidence}
    # DE-15: an unsupported value is replaced only by an explicit source value
    # about the same field (numeric chain, word length bound, "distinct").
    from .v4_auto_cite import correct as correct_from_source,cite as cite_from_source,prune as prune_evidence
    had={f["name"]:set(f) for f in manifest["fields"]}
    # R7: optional guarantees that no source sentence states are removed first (copied examples).
    from .v4_auto_cite import prune_unstated
    canonical_notes.extend(prune_unstated(statement,manifest))
    canonical_notes.extend(correct_from_source(statement,manifest))
    # R5: a citation of an attribute the source correction removed (a grid's fixed rows
    # replaced by rows_from) cites nothing any more; only those are dropped.
    now={f["name"]:set(f) for f in manifest["fields"]}
    gone={(n,a) for n,attrs in had.items() for a in attrs-now.get(n,set())}
    if gone:
        ir={**ir,"evidence":[e for e in (ir.get("evidence") or []) if not (type(e) is dict and (e.get("field"),e.get("attribute")) in gone)]}
    grid_evidence,grid_notes=binary_grid_from_counts(statement,manifest,ir.get("evidence") or [])
    if grid_notes:
        ir={**ir,"evidence":grid_evidence};canonical_notes.extend(grid_notes)
    # DE-18: an integer field beyond the worker's integer range keeps its exact
    # domain as a positive decimal string; evidence moves with it.
    ir={**ir,"evidence":_kind_evidence(manifest,widen_integers(manifest,canonical_notes,ir.get("evidence") or []))}
    for f in manifest["fields"]:_records_envelope(f)
    try:validate_manifest(manifest)
    except (ValueError,TypeError,KeyError,OverflowError) as exc:
        error=str(exc)
        # This report separates resource feasibility from original domain;
        # it does not clip a bound to fit the V2 worker.
        capacity=("unique list length exceeds available values" not in error.lower()
                  and any(x in error.lower() for x in ("budget","repeat requires","invalid list length","invalid dependent length","invalid matrix dimension","invalid dependent dimension","invalid word length bounds","invalid integer bounds")))
        # Owner policy (2026-11-29): the declared domain stays as declared_max;
        # only generation is capped, proportionally, and the cap is reviewed.
        scaled=scale_to_capacity(manifest) if capacity else None
        if scaled is None:
            raise CompileError("execution_capacity_or_domain" if capacity else "invalid_contract",error) from None
        manifest,note=scaled
        canonical_notes.append(note)
    evidence=ir["evidence"]
    added,note=cite_dependent_lengths(statement,manifest,evidence)
    if added:
        evidence=evidence+added;canonical_notes.append(note)
    counted=cite_edge_counts(statement,manifest,evidence)
    if counted:
        evidence=evidence+counted
        canonical_notes.append("edge count cited from the Input sentence: "+"; ".join(e["quote"][:120] for e in counted))
    flagged=cite_graph_flags(statement,manifest,evidence)
    if flagged:
        evidence=evidence+flagged
        canonical_notes.append("graph flag cited from the sentence that states it: "+"; ".join("%s.%s \u00ab%s\u00bb"%(e["field"],e["attribute"],e["quote"][:100]) for e in flagged))
    cited,cite_notes=cite_from_source(statement,manifest,evidence)
    if cited:
        evidence=prune_evidence(statement,manifest,evidence+cited);canonical_notes.extend(cite_notes)
    if intake and sample_issues(manifest,intake):
        repaired=structural_repair(manifest,intake,evidence,statement)
        if repaired is not None:
            manifest,evidence,note=repaired
            canonical_notes.append(note)
            # R7: a record block made by the repair takes the order its source sentence states.
            from .v4_auto_cite import stated_record_orders
            canonical_notes.extend(stated_record_orders(statement,manifest))
            added,note=cite_dependent_lengths(statement,manifest,evidence)
            if added:
                evidence=evidence+added;canonical_notes.append(note)
            cited,cite_notes=cite_from_source(statement,manifest,evidence)
            if cited:
                evidence=prune_evidence(statement,manifest,evidence+cited);canonical_notes.extend(cite_notes)
    pending.extend(x for x in structure_blockers(statement,manifest) if x not in pending)
    if len(pending)>16:raise CompileError("unresolved_overflow","Too many unresolved constraints; review the source")
    try:review=review_draft(statement,manifest,evidence,pending)
    except (ValueError,TypeError,KeyError) as exc:raise CompileError("invalid_evidence",str(exc)) from None
    from .v4_draft_review import capacity_issue
    issues=sample_issues(manifest,intake)
    # R6: a published sample above the worker capacity is a legal input, not a format error;
    # it blocks for review instead of being fed back as a mismatch to "fix" a correct bound.
    held=[x for x in issues if capacity_issue(x)];issues=[x for x in issues if not capacity_issue(x)]
    if issues:
        layout=infer_layout(manifest,intake)
        if layout is not None:
            manifest={**manifest,"lines":layout}
            canonical_notes.append("Line layout regrouped so that every published sample parses: "+json.dumps(layout))
            issues=sample_issues(manifest,intake)
            held=[x for x in issues if capacity_issue(x)];issues=[x for x in issues if not capacity_issue(x)]
            if not issues:
                # The regrouped lines change which sentence is about which field.
                cited,cite_notes=cite_from_source(statement,manifest,evidence)
                if cited:
                    evidence=prune_evidence(statement,manifest,evidence+cited);canonical_notes.extend(cite_notes)
                    try:review=review_draft(statement,manifest,evidence,pending)
                    except (ValueError,TypeError,KeyError) as exc:raise CompileError("invalid_evidence",str(exc)) from None
    if issues:raise CompileError("sample_mismatch","; ".join(issues+layout_hints(manifest,intake,issues)))
    # R7: a comparison over a combination of integer scalars ("n + m != 0", "n/k <= 10^5")
    # is read into the exact constraint it writes, quoted by that comparison; on the final
    # structure only, and only when the manifest stays valid and every sample satisfies it.
    from .v4_auto_cite import stated_expressions
    try:written=stated_expressions(statement,manifest,[c.get("predicate") for c in ir.get("constraints") or [] if type(c) is dict],
                                   [c.get("quote") for c in ir.get("constraints") or [] if type(c) is dict])
    except (ValueError,TypeError,KeyError):written=[]
    if written and len(manifest.get("constraints") or [])+len(written)<=16:
        trial={**manifest,"constraints":list(manifest.get("constraints") or [])+[deepcopy(c["predicate"]) for c in written]}
        try:
            validate_manifest(trial)
            if sample_issues(trial,intake):raise ValueError("a published sample violates the comparison as read")
            # Checker 5: a guarantee generation cannot satisfy is dropped (the clause keeps blocking).
            for index,level in enumerate(LEVELS[1:]):validate_case(trial,construct(trial,0xA103+index,level))
        except (ValueError,TypeError,KeyError,OverflowError):pass
        else:
            manifest=trial;ir={**ir,"constraints":list(ir.get("constraints") or [])+written}
            canonical_notes.extend("constraint read from the source comparison: %s"%c["quote"] for c in written)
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
    # DE-12 clause coverage: every constraint-bearing source clause must map to
    # the manifest. An unmapped clause blocks and is fed back verbatim; only
    # when all clauses are mapped does a model note that quotes nothing
    # uncovered become an operator note instead of a blocker.
    coverage=clause_coverage(statement,manifest,evidence,review["checks"],
        [(c["predicate"],c["quote"]) for c in ir.get("constraints") or [] if type(c) is dict],repeat_quote)
    unmapped=[("Not represented: \u00ab%s\u00bb (%s)"%(x[:240],coverage["hints"].get(x,"")))[:400] for x in coverage["unmapped"]]
    # DE-16: "n - the length of the string" has no number or relation, so the clause
    # gate cannot see it; a described length that no field states blocks too.
    from .v4_auto_cite import length_gaps
    gaps=[x[:400] for x in length_gaps(statement,manifest)]
    if gaps:
        unmapped+=gaps;coverage={**coverage,"unmapped":coverage["unmapped"]+["described length"]}
    if held:
        unmapped+=[("Not checked: %s (keep the source bounds; the owner checks this sample)"%x)[:400] for x in held]
    model_notes=[x for x in ir["unresolved"] if x!=FALLBACK_NOTE and not note_blocks(x,coverage)]
    if model_notes:
        canonical_notes.append("%d model note(s) recorded for the operator: every constraint-bearing clause is mapped"%len(model_notes))
    for x in coverage.get("hack_notes") or []:
        # R7: a sentence about hacks constrains what a hacker may submit, not the tests (1244A).
        canonical_notes.append("hack-only sentence not read as an input guarantee: "+x[:200])
    provenance={**review["provenance"],"unresolved":(unmapped+[x for x in review["provenance"]["unresolved"] if x not in model_notes])[:48]}
    review={**review,"provenance":provenance}
    blockers=[x for x in provenance["unresolved"] if not x.startswith("Manual semantic review:")]
    return {"manifest":manifest,"provenance":review["provenance"],"constraint_review":review,
            "compiler":{"revision":REVISION,"status":"needs_review" if blockers else "draft_validated",
                        "lowered_to":2,"ir_sha256":digest(ir),"declared_bounds_preserved":True,
                        "sample_count":len((intake or {}).get("samples",[])),
                        "roundtrip_checks":checks,"blockers":blockers,"approval_required":True,"semantic_completeness_verified":False,
                        "canonicalization":canonical_notes,"clause_coverage":public(coverage),"model_notes":model_notes}}

_FLOAT_ONLY=("tolerance","output_count","relative_to")

def constraint_quote_found(quote,statement):
    """R7: a constraint quotation is in the source, up to typography (TeX dollars, \\le, \\frac{n}{k} as n/k)."""
    if quote in statement:return True
    from .v4_clause_coverage import norm,normalized_source
    q=norm(quote).strip()
    return len(q)>=3 and re.search(r"(?<![0-9A-Za-z])"+re.escape(q)+r"(?![0-9A-Za-z])",normalized_source(statement).replace("\n"," ")) is not None

def _records_envelope(f):
    cols=f.get("columns") if f.get("kind")=="records" else None
    if type(cols) is list and cols and all(type(c) is dict and type(c.get("min")) is int and type(c.get("max")) is int for c in cols):
        f["min"],f["max"]=min(c["min"] for c in cols),max(c["max"] for c in cols)

def cite_dependent_lengths(statement,manifest,evidence):
    """Locate the exact Input-section phrase ("n integers") for an uncited list length."""
    section=re.search(r"(?ms)^Input[ \t]*\n(.*?)\nOutput[ \t]*(?:\n|$)",statement)
    if not section:return [],""
    from .v4_draft_review import notation,quote_in_source
    text=notation(section.group(1));added=[]
    # A citation counts only if it is really in the source and names the field.
    cited={(e.get("field"),e.get("attribute")) for e in evidence if type(e) is dict and type(e.get("quote")) is str
           and quote_in_source(e["quote"],statement) and any(_names(e["quote"],f.get("length_from","")) for f in manifest["fields"] if f["name"]==e.get("field") and f.get("length_from"))}
    for f in manifest["fields"]:
        g=f.get("length_from")
        if f["kind"]!="ints" or type(g) is not str or (f["name"],"length_from") in cited:continue
        # R7: "n - 1 integers" states length_from n for a list with length_offset -1 (1851D);
        # the written offset must be the declared one, and no offset may be written for none.
        offset=f.get("length_offset",0)
        written=(r"\s*[-+−]\s*%d"%abs(offset)) if offset else ""
        pattern=r"(?<![A-Za-z0-9_])"+re.escape(g)+written+r"(?:\s+(?:space-separated|distinct|non-negative|positive|natural|integer))*\s+(?:integers|numbers)\b"
        matches=list(re.finditer(pattern,text,re.I))
        if offset:
            from .v4_draft_review import offset_stated
            matches=[m for m in matches if offset_stated(m[0],g,offset)]
        if len(matches)==1:
            quote=matches[0][0]
        elif matches:
            # A shared count can describe several lists. Use the subscripted
            # variable immediately following the count to bind its quotation.
            first_item=r"\s+"+re.escape(f["name"])+r"(?:_\{[1i]\}|_?[1i])(?![A-Za-z0-9_])"
            named=[(m,suffix) for m in matches if (suffix:=re.match(first_item,text[m.end():],re.I))]
            if len(named)!=1:continue
            m,suffix=named[0];quote=text[m.start():m.end()+suffix.end()]
        else:continue
        if quote_in_source(quote,statement):added.append({"field":f["name"],"attribute":"length_from","quote":quote})
    return added,("Located exact source phrase for %d uncited list length(s)"%len(added)) if added else ""

def cite_graph_flags(statement,manifest,evidence):
    """Cite a set graph flag from the source sentence that states it.

    Only when the flag has no citation that passes the literal check, and only
    with a sentence of the Input section (or a guarantee sentence) that states
    the flag in its own words; a negated or permissive sentence never counts.
    The flag itself always comes from the draft.
    """
    from .v4_draft_review import GRAPH_WORDS,quote_in_source
    from .v4_clause_coverage import explicit_graph_guarantees
    proofs=explicit_graph_guarantees(statement)
    added=[]
    for f in manifest["fields"]:
        if f.get("kind")!="edges":continue
        for flag in ("tree","connected","acyclic","directed","simple"):
            if f.get(flag) is not True:continue
            if any(type(e) is dict and e.get("field")==f["name"] and e.get("attribute")==flag and type(e.get("quote")) is str
                   and quote_in_source(e["quote"],statement) and re.search(GRAPH_WORDS[flag],e["quote"],re.I) for e in evidence):continue
            found=[s for s in proofs.get(flag,[])+stating_sentences(statement,flag)
                   if quote_in_source(s,statement) and re.search(GRAPH_WORDS[flag],s,re.I)]
            if found:added.append({"field":f["name"],"attribute":flag,"quote":found[0][:600]})
    return added

def _names(quote,name):
    from .v4_draft_review import notation
    return re.search(r"(?<![A-Za-z0-9_])"+re.escape(name)+r"(?![A-Za-z0-9_])",notation(quote),re.I) is not None

def unsupported_element_refs(manifest,evidence):
    """Drop min_from/max_from when the cited bound is a literal that never names the field."""
    from .v4_draft_review import literal_numbers
    notes=[]
    for f in manifest["fields"]:
        for attr in ("min","max"):
            parent=f.get(attr+"_from")
            if f["kind"]!="ints" or type(parent) is not str or "max_from_factor" in f:continue
            quotes=[e["quote"] for e in evidence if type(e) is dict and e.get("field")==f["name"] and e.get("attribute")==attr and type(e.get("quote")) is str]
            if quotes and all(str(f[attr]) in literal_numbers(q) and not _names(q,parent) for q in quotes):
                f.pop(attr+"_from")
                notes.append("%s.%s_from %s removed: the cited bound is the literal %s"%(f["name"],attr,parent,f[attr]))
    return notes

def _edge_list_edits(manifest,evidence,statement,claimed=None):
    """A line of 2 (or 3, weighted) integers counted by an earlier integer is an edge list.

    Only proposed when the endpoints share one range whose quotation names
    the vertex count, nothing relates the endpoints to each other (an order
    such as "x < y" cannot be stated by `edges`, so it is never dropped), and
    structural_repair later confirms that every published sample parses.
    """
    from .v4_draft_review import notation
    fields=manifest["fields"];by_name={f["name"]:f for f in fields};order=[f["name"] for f in fields];edits=[]
    if "repeat" in manifest or any(f["kind"]=="edges" for f in fields):return edits
    relations=manifest.get("relations",[])

    def bounded_by(r,v):
        """The relation says only endpoint <= v, which an edge list over v already enforces."""
        return (r.get("left")==v and r.get("op")=="ge") or (r.get("right")==v and r.get("op")=="le")
    for k,line in enumerate(manifest["lines"]):
        row=[by_name[n] for n in line]
        if k==0 or len(row) not in (2,3) or any(f["kind"]!="int" or set(f)-{"name","kind","min","max"} for f in row):continue
        u,w=row[0],row[1];weight=row[2] if len(row)==3 else None
        if (u["min"],u["max"])!=(w["min"],w["max"]) or u["min"] not in (0,1):continue
        quotes=[e["quote"] for e in evidence if type(e) is dict and e.get("field") in (u["name"],w["name"]) and type(e.get("quote")) is str]
        ends=r"(?<![A-Za-z0-9_])(?:%s|%s)(?![A-Za-z0-9_])"%(re.escape(u["name"]),re.escape(w["name"]))
        if any(re.search(ends+r"\s*(?:<|>|≤|≥|<=|>=)\s*"+ends,notation(q)) for q in quotes):continue
        earlier=[f for f in fields[:order.index(line[0])] if f["kind"]=="int" and f["name"] not in line]
        vertices=[f for f in earlier if f["min"]>=1 and quotes and all(_names(q,f["name"]) for q in quotes)]
        if len(vertices)!=1:continue
        v=vertices[0]
        touching=[r for r in relations if {r.get("left"),r.get("right")}&set(line)]
        if any(not bounded_by(r,v["name"]) for r in touching):continue
        for c in earlier:
            if c is v or c["min"]<0:continue
            name=next(x for x in ("edges","edge_list",u["name"]+"_"+w["name"]) if x not in by_name)
            edge={"name":name,"kind":"edges","min":u["min"],"max":u["min"]+v["max"]-1,"vertices_from":v["name"],"count_from":c["name"],"base":u["min"]}
            if weight is not None:edge["weights"]={"min":weight["min"],"max":weight["max"]}
            counted=_input_sentences(statement,r"(?<![A-Za-z0-9_])"+re.escape(c["name"])+r"(?![A-Za-z0-9_])\s+lines?\b")
            def to_edges(m,ev,line=line,edge=edge,v=v,quotes=quotes,counted=counted,weight=weight,touching=touching):
                gone=set(line)
                fields_out=[];placed=False
                for x in m["fields"]:
                    if x["name"] in gone:
                        if not placed:fields_out.append(edge);placed=True
                        continue
                    fields_out.append(x)
                lines_out=[[edge["name"]] if row==line else row for row in m["lines"]]
                kept=[e for e in ev if e.get("field") not in gone]
                kept.append({"field":edge["name"],"attribute":"vertices_from","quote":quotes[0]})
                kept.append({"field":edge["name"],"attribute":"base","quote":quotes[0]})
                if counted:kept.append({"field":edge["name"],"attribute":"count_from","quote":counted[0][:600]})
                if weight is not None:
                    kept+=[{"field":edge["name"],"attribute":"weights","quote":e["quote"]} for e in ev if e.get("field")==weight["name"]][:1]
                out={**m,"fields":fields_out,"lines":lines_out}
                rest=[r for r in m.get("relations",[]) if r not in touching]
                if rest:out["relations"]=rest
                else:out.pop("relations",None)
                return out,kept
            edits.append((to_edges,"line %s read as edge list %s over %s vertices counted by %s: every published sample has that many such lines"%(
                " ".join(line),name,v["name"],c["name"])))
            if claimed is not None:claimed.append(line)
    return edits

def _as_records(m,ev,line,count,offset,statement):
    """R6: the line `line` read as a block of `count`(+offset) rows of the same integer columns.

    The line holds k scalar integers, or one fixed-length integer list with no
    order flags (its elements become columns). A relation from an earlier
    integer to a column becomes the column's max_from/min_from; any other
    relation, or a constraint naming the line, refuses the edit (ValueError),
    so no stated guarantee is dropped. Bounds and citations are kept.
    """
    fields=m["fields"];by_name={f["name"]:f for f in fields};order=[f["name"] for f in fields]
    if line not in m["lines"] or any(n not in by_name for n in line) or count not in by_name:raise ValueError("Line or count not in the draft")
    row=[by_name[n] for n in line];c=by_name[count];at=order.index(line[0])
    if c["kind"]!="int" or order.index(count)>=at or c["min"]+offset<0 or any(f["kind"]=="records" for f in fields):raise ValueError("Not a record block")
    if 1<=len(row)<=16 and all(f["kind"]=="int" and not set(f)-{"name","kind","min","max"} for f in row):
        columns=[{"name":f["name"],"kind":"int","min":f["min"],"max":f["max"]} for f in row];copied={}
    elif (len(row)==1 and row[0]["kind"]=="ints" and type(row[0].get("length")) is int and 1<=row[0]["length"]<=16
          and not set(row[0])-{"name","kind","min","max","length","min_from","max_from"}):
        lst=row[0];size=lst["length"]
        names=[lst["name"]] if size==1 else ["%s_%d"%(lst["name"],j+1) for j in range(size)]
        if any(n in by_name and n!=lst["name"] for n in names):raise ValueError("Column name taken")
        columns=[{"name":n,"kind":"int","min":lst["min"],"max":lst["max"],**{a:lst[a] for a in ("min_from","max_from") if a in lst}} for n in names]
        copied={lst["name"]:names}
    elif (2<=len(row)<=16 and all(f["kind"]=="ints" and f.get("length_from")==count and f.get("length_offset",0)==offset
                                  and not set(f)-{"name","kind","min","max","length_from","length_offset","min_from","max_from"} for f in row)):
        # R7: k lists of the same length q written side by side ("l" and "r" of q queries)
        # are the k columns of q rows when every sample has q such lines.
        columns=[{"name":f["name"],"kind":"int","min":f["min"],"max":f["max"],**{a:f[a] for a in ("min_from","max_from") if a in f}} for f in row];copied={}
    else:raise ValueError("Not a line of integer columns")
    gone=set(line);kept=[];row_relations=[]
    for r in m.get("relations",[]):
        if not {r.get("left"),r.get("right")}&gone:kept.append(r);continue
        names=[x["name"] for x in columns]
        if copied=={} and r.get("left") in names and r.get("right") in names:
            # R7: a relation between two columns of the line holds in every row (a row relation).
            row_relations.append(dict(r));continue
        col=next((x for x in columns if x["name"]==r.get("right")),None);left=by_name.get(r.get("left"))
        if col is None or left is None or left["kind"]!="int" or order.index(left["name"])>=at or r.get("op") not in ("ge","le") or r.get("offset"):
            raise ValueError("A relation about the line cannot be stated by a record block")
        key="max_from" if r["op"]=="ge" else "min_from"
        if col.get(key,left["name"])!=left["name"]:raise ValueError("Conflicting column bounds")
        col[key]=left["name"]
    if any(re.search(r'"(?:ref|len|sum|min_of|max_of|distinct|of)": "%s"'%re.escape(n),json.dumps(p)) for p in m.get("constraints",[]) for n in gone):
        raise ValueError("A constraint about the line cannot be stated by a record block")
    taken=set(by_name)|{x["name"] for x in columns}
    if _endpoint_pair(columns) and structure_sentences(statement,_row_names(m,columns,count)):
        raise ValueError("The rows may be edges of a structure the statement declares; left to the edge-list path")
    name=next(x for x in ("rows","records",line[0]+"_rows",line[0]+"_records") if x not in taken)
    rec={"name":name,"kind":"records","min":min(x["min"] for x in columns),"max":max(x["max"] for x in columns),"count_from":count,"columns":columns}
    if offset:rec["count_offset"]=offset
    if row_relations:rec["relations"]=row_relations
    if row_relations:
        # R7: row relations the proof cannot admit (an empty block possible, n = 1 with q = 0)
        # are not carried: the clause stays unmapped and blocks, as before R7.
        from .v4_domain_proof import generation_bounds
        trial=[rec if x["name"] in gone and x["name"]==line[0] else x for x in fields if x["name"] not in gone or x["name"]==line[0]]
        try:generation_bounds([x for x in trial if x["kind"]!="edges"],kept)
        except (ValueError,KeyError,TypeError):rec.pop("relations")
    out=[];placed=False
    for x in fields:
        if x["name"] in gone:
            if not placed:out.append(rec);placed=True
            continue
        out.append(x)
    result={**m,"fields":out,"lines":[[name] if row_==line else row_ for row_ in m["lines"]]}
    if kept:result["relations"]=kept
    else:result.pop("relations",None)
    evidence=[]
    for e in ev:
        field=e.get("field") if type(e) is dict else None
        if field in copied:
            if e.get("attribute") in ("min","max"):evidence+=[{**e,"field":n} for n in copied[field]]
            continue
        evidence.append(e)
    from .v4_draft_review import offset_stated
    named=r"(?<![A-Za-z0-9_])"+re.escape(count)+r"(?![A-Za-z0-9_])"
    said=[s for s in _input_sentences(statement,named+r"\s*(?:[+-]\s*\d\s*)?lines?\b") if not offset or offset_stated(s,count,offset)]
    if said:
        evidence.append({"field":name,"attribute":"count_from","quote":said[0][:600]})
        if offset:evidence.append({"field":name,"attribute":"count_offset","quote":said[0][:600]})
    return result,evidence

def _record_edits(manifest,statement,claimed=()):
    """R6: a header with the count, then exactly that many lines of the same tokens.

    For every later line of integer columns and every earlier nonnegative
    integer that can count it, one edit reads the line as a record block
    (`_as_records`). When an Input sentence names exactly one of them as the
    number of lines ("the next q lines"), only that count is proposed. A line
    already read as an edge list, and the shape of a plain repeat (a lone
    first count followed by one line), are left to their own edits.
    """
    from .v4_draft_review import notation,offset_stated
    fields=manifest["fields"];order=[f["name"] for f in fields];lines=manifest["lines"];edits=[]
    if any(f["kind"] in ("records","edges") for f in fields):return edits
    sentences=_input_sentences(statement,r"\blines?\b")
    for k,line in enumerate(lines):
        if k==0 or line in claimed:continue
        earlier=[f["name"] for f in fields[:order.index(line[0])] if f["kind"]=="int" and f["min"]>=0]
        options=[(c,off) for c in earlier for off in [0]+[o for o in (-1,1,-2,2,-3,3) if any(offset_stated(s,c,o) for s in sentences)]]
        def says(c,off):
            rx=r"(?<![A-Za-z0-9_])%s(?![A-Za-z0-9_])"%re.escape(c)+(r"\s*[+-]\s*\d" if off else "")+r"\s+lines?\b"
            return any(re.search(rx,notation(s)) and (not off or offset_stated(s,c,off)) for s in sentences)
        told=[x for x in options if says(*x)]
        for c,off in (told if len(told)==1 else options):
            if lines==[[c],line] and order[0]==c and not off:continue
            try:_as_records(manifest,[],line,c,off,statement)
            except (ValueError,KeyError,TypeError):continue
            def to_records(m,ev,line=line,c=c,off=off):
                return _as_records(m,ev,line,c,off,statement)
            edits.append((to_records,"line %s read as a record block of %s%s rows: every published sample has that many such lines"%(
                " ".join(line),c,"%+d"%off if off else "")))
    return edits

# R6: wording that declares a graph-like structure over the input rows. Graph terms
# declare it on their own; story-prone words (a path, roads, reaching, a boss) only in a
# sentence about the input's items; links (bridges, flights, cables) only together with
# a connectivity or an n-1 count claim in that sentence.
_STRUCTURE=re.compile(r"\b(?:trees?|forests?|graphs?|edges?|cycles?|vertex|vertices|nodes?)\b",re.I)
_STRUCTURE_STORY=re.compile(r"\b(?:paths?|connected|connecting|connects|roads?|reach(?:es|ed|ing|able)?|boss(?:es)?|subordinates?|ancestors?|"
                            r"parents?|managers?)\b|\bfrom any\b.{0,80}?\bto any\b|\bget from\b.{0,80}?\bto\b",re.I)
_STRUCTURE_LINKS=re.compile(r"\b(?:bridges?|flights?|cables?|links?)\b",re.I)
_CONNECTIVITY=re.compile(r"\b(?:connected|connects?|connecting|reach(?:es|ed|ing|able)?)\b|\bfrom any\b.{0,80}?\bto any\b|\bget from\b.{0,80}?\bto\b"
                         r"|(?<![A-Za-z0-9_])[a-z]\s*[-−–]\s*1(?![0-9])",re.I)
_PLURAL_NOUN=re.compile(r"\b(?:number of|(?<![A-Za-z0-9_])[a-z](?:\s*[-+−]\s*\d)?)\s+([a-z]{3,}s)\b",re.I)
_NOT_ITEMS={"integers","numbers","lines","characters","digits","letters","strings","words","tests","cases","queries","times",
            "elements","values","symbols","bits","seconds","operations","spaces"}

def _stem(word):
    w=word.lower()
    return w[:-3]+"y" if w.endswith("ies") else w[:-2] if w.endswith(("ses","xes","ches","shes")) else w[:-1] if w.endswith("s") else w

def _input_items(statement):
    """Stems of the plural nouns the input counts ("the number of cities", "n employees")."""
    from .v4_draft_review import notation
    section=re.search(r"(?ms)^Input[ \t]*\n(.*?)\nOutput[ \t]*(?:\n|$)",statement or "")
    text=notation(section.group(1)) if section else ""
    return {_stem(m.group(1)) for m in _PLURAL_NOUN.finditer(text) if m.group(1).lower() not in _NOT_ITEMS}

def _structure_regions(statement):
    """The legend and Input (everything before the Output heading) and the Note section."""
    statement=statement or ""
    head=re.search(r"(?m)^[ \t]*Output[ \t]*:?[ \t]*$",statement)
    note=re.search(r"(?m)^[ \t]*Notes?[ \t]*:?[ \t]*$",statement)
    regions=[statement[:head.start()] if head else statement]
    if head and note and note.start()>head.start():regions.append(statement[note.end():])
    return regions

def structure_sentences(statement,names=()):
    """Sentences of the legend, the Input and the Note that declare a graph-like structure.

    `names` are the input names the rows concern (endpoint columns, counts): a
    story-prone word counts only in a sentence that mentions one of them or an
    item the input counts; without names only graph terms and counted items do.
    """
    from .v4_draft_review import notation
    items=None;out=[]
    named=[n for n in names if type(n) is str and n and n.lower() not in ("a","i")]
    mention=re.compile(r"(?<![A-Za-z0-9_])(?:%s)(?:_\{?[a-z0-9]{1,3}\}?|[0-9]{1,2}|[ij])?(?![A-Za-z0-9_])"%"|".join(map(re.escape,named)),re.I) if named else None
    for text in _structure_regions(statement):
        for s in re.split(r"(?<=[.!?])\s+|\n",text):
            s=s.strip()
            if not s:continue
            if _STRUCTURE.search(s):out.append(s);continue
            story=_STRUCTURE_STORY.search(s);links=_STRUCTURE_LINKS.search(s) and _CONNECTIVITY.search(notation(s))
            if not (story or links):continue
            if items is None:items=_input_items(statement)
            flat=notation(s)
            if (mention and mention.search(flat)) or any(_stem(w) in items for w in re.findall(r"[A-Za-z]{3,}",flat)):
                out.append(s)
    return out

def _endpoint_pair(columns):
    """Two columns over the same 0- or 1-based range (u_i, v_i <= n): rows that may be edges."""
    return any(a["min"]==b["min"] and a["min"] in (0,1) and a["max"]==b["max"] and a.get("max_from")==b.get("max_from")
               for i,a in enumerate(columns) for b in columns[i+1:])

def _row_names(manifest,columns,count):
    """Names a structural sentence about these rows may mention: their columns and their row count.

    Other scalars (a grid size n in "a garden path of an n by n grid") say nothing about
    the rows; the items the Input counts are matched separately (structure_sentences)."""
    names=[c.get("name") for c in columns]+[count]
    return [n for n in dict.fromkeys(names) if type(n) is str]

def structure_blockers(statement,manifest):
    """A record block whose rows look like edges of a structure the statement declares
    states none of that structure (a tree, connectivity, no loops): it blocks."""
    out=[]
    for f in manifest["fields"]:
        if f.get("kind")=="records" and _endpoint_pair(f["columns"]):
            said=structure_sentences(statement,_row_names(manifest,f["columns"],f.get("count_from")))
            if said:out.append(("Not represented: «%s» (the rows of %s may be edges of the structure this sentence declares: describe them as an edges field)"%(said[0][:200],f["name"]))[:400])
    return out

def _offset_edits(manifest,statement):
    """R6: a list of length_from n whose stated size is n-1 ("n-1 integers", "a_2, ..., a_n")."""
    from .v4_draft_review import offset_stated
    fields=manifest["fields"];edits=[]
    sentences=_input_sentences(statement,r".")
    for f in fields:
        g=f.get("length_from")
        if f["kind"]!="ints" or type(g) is not str or "length_offset" in f:continue
        sharing=[x for x in fields if x["kind"]=="ints" and x.get("length_from")==g]
        mention=r"(?<![A-Za-z0-9_])%s(?:_?\{?[0-9a-z]{1,3}\}?)(?![A-Za-z0-9_])"%re.escape(f["name"])
        stated=sorted({o for o in (-1,1,-2,2,-3,3) for s in sentences if offset_stated(s,g,o) and (len(sharing)==1 or re.search(mention,s))})
        if len(stated)!=1:continue
        def shifted(m,ev,f=f,off=stated[0]):
            return {**m,"fields":[{**x,"length_offset":off} if x["name"]==f["name"] else x for x in m["fields"]]},ev
        edits.append((shifted,"list %s has %s%+d elements: the source states that size and every published sample agrees"%(f["name"],g,stated[0])))
    return edits

def _structural_edits(manifest,intake,evidence,statement=""):
    """Candidate structural edits; each returns (manifest, evidence) or None."""
    samples=intake.get("samples") or [];fields=manifest["fields"];first=fields[0];order=[f["name"] for f in fields];edits=[]
    if "repeat" not in manifest and first["kind"]=="int" and manifest["lines"][0][0]==first["name"] and first["min"]>=1 and len(fields)>1:
        shapes=set()
        for s in samples:
            rows=_sample_lines(s["stdin"]);head=rows[0].split()
            if len(head)!=1 or not re.fullmatch(r"\d+",head[0]) or int(head[0])<1 or (len(rows)-1)%int(head[0]):shapes=None;break
            shapes.add((len(rows)-1)//int(head[0]))
        used=any(first["name"] in (f.get("length_from"),f.get("min_from"),f.get("max_from"),f.get("rows_from"),f.get("cols_from")) for f in fields[1:])
        # R5: bodies of different sizes (a grid of n lines per case) still repeat when the
        # source names the first value the number of test cases; the samples then decide.
        told=any(re.search(r"(?<![A-Za-z0-9_])%s(?![A-Za-z0-9_])"%re.escape(first["name"]),s) for s in
                 _input_sentences(statement,r"\bnumber of (?:test ?cases|testcases|tests|test sets|sets of input data)\b"))
        if (shapes and len(shapes)==1 or told and samples and all(_sample_lines(s["stdin"])[0].split()[:1]==[_sample_lines(s["stdin"])[0].strip()] for s in samples)) and not used:
            def to_repeat(m,ev,c=first):
                rest=[f for f in m["fields"] if f["name"]!=c["name"]]
                lines=[[n for n in row if n!=c["name"]] for row in m["lines"]]
                out={**m,"fields":rest,"lines":[row for row in lines if row],"repeat":{"min":c["min"],"max":c["max"]}}
                out["relations"]=[r for r in m.get("relations",[]) if c["name"] not in (r["left"],r["right"])]
                if not out["relations"]:out.pop("relations")
                return out,[e for e in ev if e.get("field")!=c["name"]]
            edits.append((to_repeat,"count %s moved to repeat {min:%d,max:%d}: every published sample has that many bodies"%(first["name"],first["min"],first["max"])))
    # DE-18: t values, one per line, drafted as one list of length t.
    if ("repeat" not in manifest and len(fields)==2 and first["kind"]=="int" and first["min"]>=1 and manifest["lines"]==[[first["name"]],[fields[1]["name"]]]
            and fields[1]["kind"]=="ints" and fields[1].get("length_from")==first["name"] and not manifest.get("relations")
            and not any(k in fields[1] for k in ("unique","sorted","descending","min_from","max_from","max_from_factor"))
            and samples and all(_one_per_line(s["stdin"]) for s in samples)):
        def to_scalar_repeat(m,ev,c=first,lst=fields[1]):
            body={"name":lst["name"],"kind":"int","min":lst["min"],"max":lst["max"]}
            out={**m,"fields":[body],"lines":[[lst["name"]]],"repeat":{"min":c["min"],"max":c["max"]}}
            return out,[e for e in ev if e.get("field")!=c["name"] and not (e.get("field")==lst["name"] and e.get("attribute")=="length_from")]
        edits.append((to_scalar_repeat,"list %s of length %s read as %s cases of one integer each: every published sample has one value per line"%(fields[1]["name"],first["name"],first["name"])))
    for f in fields:
        cited=[e["quote"] for e in evidence if type(e) is dict and e.get("field")==f["name"] and type(e.get("quote")) is str]
        if f["kind"]=="ints" and "length" in f:
            for g in fields[:order.index(f["name"])]:
                if g["kind"]=="int" and g["min"]>=0 and any(_names(q,g["name"]) for q in cited):
                    def to_dependent(m,ev,f=f,g=g):
                        changed=[{**{k:v for k,v in x.items() if k!="length"},"length_from":g["name"]} if x["name"]==f["name"] else x for x in m["fields"]]
                        return {**m,"fields":changed},[e for e in ev if not (e.get("field")==f["name"] and e.get("attribute")=="length")]
                    edits.append((to_dependent,"list %s length taken as length_from %s: the cited text names it and every published sample agrees"%(f["name"],g["name"])))
        for attr in ("min_from","max_from"):
            if f["kind"]=="ints" and attr in f and "max_from_factor" not in f:
                def drop(m,ev,f=f,attr=attr):
                    return {**m,"fields":[{k:v for k,v in x.items() if k!=attr} if x["name"]==f["name"] else x for x in m["fields"]]},ev
                edits.append((drop,"%s.%s %s removed: a published sample, which is a legal input, violates it"%(f["name"],attr,f[attr])))
        # DE-17: a list of single digits that the source gives as one string of
        # digits ("a string consisting of n decimal digits") is a word.
        if f["kind"]=="ints" and 0<=f["min"]<=f["max"]<=9 and not any(k in f for k in ("unique","sorted","descending","min_from","max_from")):
            told=_input_sentences(statement,r"\bstring\b[^.]*\bdigits?\b|\bdigits?\b[^.]*\bstring\b")
            source=next((g for g in fields if g["name"]==f.get("length_from") and g["kind"]=="int"),None)
            if told and (source is not None or "length" in f):
                def to_digits(m,ev,f=f,told=told,source=source):
                    word={"name":f["name"],"kind":"word","alphabet":"0123456789"[f["min"]:f["max"]+1]}
                    if source is not None:word.update(min=source["min"],max=source["max"],length_from=source["name"])
                    else:word.update(min=f["length"],max=f["length"])
                    changed=[word if x["name"]==f["name"] else x for x in m["fields"]]
                    kept=[e for e in ev if not (e.get("field")==f["name"] and e.get("attribute") in ("min","max","length"))]
                    kept.append({"field":f["name"],"attribute":"alphabet","quote":told[0][:600]})
                    if source is None:kept+=[{"field":f["name"],"attribute":a,"quote":e["quote"]} for e in ev if e.get("field")==f["name"] and e.get("attribute")=="length" for a in ("min","max")]
                    return {**m,"fields":changed},kept
                edits.append((to_digits,"list %s read as one string of digits: the source gives it as a digit string and every published sample writes it without spaces"%f["name"]))
    claimed=[]
    edges=_edge_list_edits(manifest,evidence,statement,claimed)
    return edits+edges+_offset_edits(manifest,statement)+_record_edits(manifest,statement,claimed)

# AX-R2-005: integer fields are exact up to 2**63-1; only larger domains become decimal words.
from .v4_domain_codec import MAX_INTEGER as INT_LIMIT

def widen_integers(manifest,notes,evidence):
    """DE-18: a positive integer field above the exact integer range (2**63-1) becomes an exact decimal word.

    Only a field nothing else refers to (no relation, size or bound) is
    widened. Its min/max citations stay: review reads them as the decimal
    bounds, and every decimal field still needs the owner's semantic review.
    """
    refs={r.get(k) for r in manifest.get("relations",[]) if type(r) is dict for k in ("left","right")}
    refs|={f.get(k) for f in manifest["fields"] for k in ("length_from","count_from","vertices_from","rows_from","cols_from","min_from","max_from","positive_steps_from")}
    refs|={c.get(k) for f in manifest["fields"] if f.get("kind")=="records" for c in f.get("columns") or [] if type(c) is dict for k in ("min_from","max_from")}
    _total=(manifest.get("repeat") or {}).get("total")
    refs|={x.get("of") for x in (_total if type(_total) is list else [_total]) if type(x) is dict}
    widened=set()
    for i,f in enumerate(manifest["fields"]):
        if (f.get("kind")=="int" and set(f)=={"name","kind","min","max"} and type(f["min"]) is int and type(f["max"]) is int
                and 1<=f["min"]<=f["max"] and f["max"]>INT_LIMIT and f["max"]<=10**100 and f["name"] not in refs):
            lo,hi=str(f["min"]),str(f["max"])
            manifest["fields"][i]={"name":f["name"],"kind":"word","min":len(lo),"max":len(hi),"alphabet":"0123456789","decimal_min":lo,"decimal_max":hi}
            widened.add(f["name"])
            notes.append("%s %s..%s kept exactly as a decimal string: integers above 2^63-1 are generated as decimal text"%(f["name"],lo,hi))
    return evidence

def binary_grid_from_counts(statement,manifest,evidence):
    """A 0/1 grid stated by its counts is one matrix with that many ones (R4).

    "consists of 24 zeroes and a single number one": an existing 0/1 matrix of
    that size gets ones; equal fixed-length 0/1 rows on consecutive lines of
    that total size become one matrix. Anything else is left to review.
    """
    from .v4_draft_review import NUMBER_WORDS,count_value
    number=r"\d+|"+"|".join(NUMBER_WORDS)
    pattern=re.compile(r"\b("+number+r")\s+(?:zeroe?s|0s)\s+and\s+(?:exactly\s+)?(a single|a|"+number+r")\s+(?:numbers?\s+)?(?:ones|one|1s)\b",re.I)
    found={(count_value(m[1]),count_value(m[2])) for m in pattern.finditer(" ".join(statement.split()))}
    if len(found)!=1 or "repeat" in manifest or manifest.get("relations") or manifest.get("constraints"):
        return evidence,[]
    zeros,ones=next(iter(found))
    fields=manifest["fields"]
    grids=[f for f in fields if f.get("kind")=="matrix" and f.get("min")==0 and f.get("max")==1 and "alphabet" not in f
           and type(f.get("rows")) is int and type(f.get("cols")) is int]
    if grids:
        g=grids[0]
        if len(grids)!=1 or g["rows"]*g["cols"]!=zeros+ones or g.get("ones")==ones:
            return evidence,[]
        g["ones"]=ones
        return evidence,["%s.ones set to %d: the source counts %d zeroes and %d ones"%(g["name"],ones,zeros,ones)]
    rows=[f for f in fields if f.get("kind")=="ints" and type(f.get("length")) is int and f.get("min")==0 and f.get("max")==1
          and not any(k in f for k in ("sorted","descending","unique","min_from","max_from"))]
    names=[f["name"] for f in rows]
    lines=manifest["lines"]
    at=[i for i,line in enumerate(lines) if len(line)==1 and line[0] in names]
    if (len(rows)<2 or len(at)!=len(rows) or at!=list(range(at[0],at[0]+len(at))) or len({f["length"] for f in rows})!=1
            or len(rows)*rows[0]["length"]!=zeros+ones or len(rows)>32 or rows[0]["length"]>32):
        return evidence,[]
    r,c=len(rows),rows[0]["length"]
    taken={f["name"] for f in fields}
    name="grid" if "grid" not in taken else "grid_"+names[0]
    first=fields.index(rows[0])
    manifest["fields"]=[f for f in fields if f["name"] not in names]
    manifest["fields"].insert(first,{"name":name,"kind":"matrix","min":0,"max":1,"rows":r,"cols":c,"ones":ones})
    manifest["lines"]=lines[:at[0]]+[[name]]+lines[at[-1]+1:]
    kept=[e for e in evidence if not (type(e) is dict and e.get("field") in names)]
    return kept,["%s merged into one %dx%d 0/1 matrix %s with %d ones: the source counts %d zeroes and %d ones"%(
        ", ".join(names),r,c,name,ones,zeros,ones)]

def _kind_evidence(manifest,evidence):
    """Drop citations of attributes the corrected field kind cannot have (an alphabet of an integer)."""
    ints={f["name"] for f in manifest["fields"] if f.get("kind")=="int"}
    return [e for e in evidence if not (type(e) is dict and e.get("field") in ints and e.get("attribute") in ("alphabet","choices","length","length_from","separator"))]

def product_constraints(statement,ir,manifest):
    """R5: "k < n·m" / "k ≤ n \\cdot m" between three integer fields is the exact constraint
    lt|le(k, mul(n, m)), quoted verbatim from the Input section (like parity_constraints)."""
    from .v4_draft_review import notation
    section=re.search(r"(?ms)^Input[ \t]*\n(.*?)\nOutput[ \t]*(?:\n|$)",statement)
    if not section:return ir,[]
    ints={f["name"] for f in manifest["fields"] if f["kind"]=="int"}
    have=[c for c in (ir.get("constraints") or []) if type(c) is dict]
    added,notes=[],[]
    pattern=(r"(?<![A-Za-z0-9_])([A-Za-z][A-Za-z0-9_]*)\s*(<|≤|\\leq?(?![A-Za-z])|\\lt(?![A-Za-z]))\s*"
             r"([A-Za-z][A-Za-z0-9_]*)\s*(?:·|⋅|\\cdot|\*|×|\\times)\s*([A-Za-z][A-Za-z0-9_]*)(?![A-Za-z0-9_])")
    for m in re.finditer(pattern,section.group(1)):
        k,op,a,b=m.group(1),m.group(2),m.group(3),m.group(4)
        if not {k,a,b}<=ints or k in (a,b):continue
        name="lt" if op in ("<","\\lt") else "le"
        predicate={name:[{"ref":k},{"mul":[{"ref":a},{"ref":b}]}]}
        if any(c.get("predicate")==predicate for c in have+added):continue
        clause=notation(m.group(0))
        if any(type(c.get("quote")) is str and (clause in notation(c["quote"]) or notation(c["quote"]) in clause) for c in have):continue
        added.append({"predicate":predicate,"quote":m.group(0)})
        notes.append("constraint %s %s %s*%s added: the source states %s"%(k,name,a,b,clause))
    if not added:return ir,[]
    return {**ir,"constraints":have+added},notes

def unequal_constraints(statement,ir,manifest):
    """R5: "x ≠ y" (x \\ne y, x != y) between two integer fields is the exact constraint ne(x, y).

    Read from the Input section or a guarantee sentence, quoted verbatim, like
    parity_constraints; clause coverage checks it like any model constraint.
    """
    from .v4_draft_review import notation
    lines=statement.split("\n")
    try:
        a=[x.strip() for x in lines].index("Input");b=a+1+[x.strip() for x in lines[a+1:]].index("Output")
    except ValueError:
        return ir,[]
    text="\n".join(lines[a+1:b]+[x for x in lines[b:] if re.search(r"(?i)\bguaranteed\b",x)])
    ints={f["name"] for f in manifest["fields"] if f["kind"]=="int"}
    have=[c for c in (ir.get("constraints") or []) if type(c) is dict]
    added,notes=[],[]
    for m in re.finditer(r"(\${0,3})([A-Za-z][A-Za-z0-9_]*)\s*(?:\\neq?(?![A-Za-z])|≠|!=)\s*([A-Za-z][A-Za-z0-9_]*)\1(?![A-Za-z0-9_])",text):
        x,y=m.group(2),m.group(3)
        if x not in ints or y not in ints or x==y:continue
        predicate={"ne":[{"ref":x},{"ref":y}]}
        if any(c.get("predicate") in (predicate,{"ne":[{"ref":y},{"ref":x}]}) for c in have+added):continue
        clause=notation(m.group(0))
        if any(type(c.get("quote")) is str and (clause in notation(c["quote"]) or notation(c["quote"]) in clause) for c in have):continue
        added.append({"predicate":predicate,"quote":m.group(0)})
        notes.append("constraint %s != %s added: the source states %s"%(x,y,clause))
    if not added:return ir,[]
    return {**ir,"constraints":have+added},notes

def parity_constraints(statement,ir,manifest):
    """DE-18: "n is odd" in Input becomes the exact constraint mod(n, 2) = 1.

    The clause is quoted verbatim from the source and names one integer field;
    clause coverage then checks it like any model-written constraint.
    """
    from .v4_draft_review import notation
    section=re.search(r"(?ms)^Input[ \t]*\n(.*?)\nOutput[ \t]*(?:\n|$)",statement)
    if not section:return ir,[]
    ints={f["name"] for f in manifest["fields"] if f["kind"]=="int"}
    have=[c for c in (ir.get("constraints") or []) if type(c) is dict]
    added,notes=[],[]
    stated=[(m,m.group(2),m.group(3).lower()) for m in re.finditer(r"(\${0,3})([A-Za-z][A-Za-z0-9_]*)\1 (?:is|must be)(?: always)? (odd|even)\b",section.group(1))]
    # "an even positive integer n" states the same parity as an adjective (1360C).
    stated+=[(m,m.group(3),m.group(1).lower()) for m in re.finditer(r"\b(odd|even)\s+(?:positive\s+|non-?negative\s+|natural\s+)?(?:integer|number)s?\s+(\${0,3})([A-Za-z][A-Za-z0-9_]*)\2",section.group(1))]
    for m,name,word in stated:
        if name not in ints:continue
        predicate={"eq":[{"mod":[{"ref":name},2]},int(word=="odd")]}
        if any(c.get("predicate")==predicate for c in have+added):continue
        # A model constraint that quotes this clause is checked as written, never overridden.
        clause=notation(m.group(0))
        if any(type(c.get("quote")) is str and (clause in notation(c["quote"]) or notation(c["quote"]) in clause) for c in have):continue
        added.append({"predicate":predicate,"quote":m.group(0)})
        notes.append("constraint mod(%s, 2) = %d added: the source states %s is %s"%(name,int(word=="odd"),name,word))
    if not added:return ir,[]
    return {**ir,"constraints":have+added},notes

def uncapped(manifest):
    """The manifest with every generation cap undone: declared_max restored.

    Caps fit one structure to the worker; after a structural edit they must be
    recomputed jointly from the source bounds, never inherited.
    """
    m=deepcopy(manifest)
    for f in m["fields"]:
        if "declared_max" in f:f["max"]=f.pop("declared_max")
        # R6: so does a bound that had been lowered to follow a cap (source_max).
        if "source_max" in f:f["max"]=f.pop("source_max")
        for c in (f.get("columns") or []) if f.get("kind")=="records" else ():
            if "source_max" in c:c["max"]=c.pop("source_max")
    r=m.get("repeat")
    if type(r) is dict and "declared_max" in r:r["max"]=r.pop("declared_max")
    by_name={f["name"]:f for f in m["fields"]}
    for f in m["fields"]:
        parent=by_name.get(f.get("vertices_from")) if f.get("kind")=="edges" else None
        if parent and parent.get("kind")=="int":f["min"]=f.get("base",1);f["max"]=f.get("base",1)+parent["max"]-1
        # R5: a word whose length is an earlier integer takes that integer's bounds again
        # (a cap had shrunk both; restoring only the integer broke every later repair).
        source=by_name.get(f.get("length_from")) if f.get("kind")=="word" else None
        if source and source.get("kind")=="int":f["min"],f["max"]=source["min"],source["max"]
        _records_envelope(f)
    return m

def _fitted(manifest):
    """The manifest within the worker (DE-17), so that line layouts can be tried.

    Line breaks do not depend on caps; a structure whose only defect is its
    size is laid out at the capacity the generator will use.
    """
    trial=uncapped(manifest)
    try:validate_manifest(trial);return trial
    except (ValueError,TypeError,KeyError,OverflowError):pass
    capped=scale_to_capacity(trial)
    return capped[0] if capped else manifest

def structural_repair(manifest,intake,evidence,statement=""):
    """The unique smallest set of structural edits under which every sample parses.

    Published samples are legal inputs, so they may falsify a declared repeat,
    length or element reference. Field bounds are never changed; ties fail.
    R6: the sample skeleton adds size edits (a literal grid or list size the
    samples contradict, replaced by the one earlier integer that equals it in
    every sample), orders candidates so that those it confirms come first,
    and breaks a tie only when exactly one reading is confirmed and every
    other is contradicted by it. Identical results of different edits are one.
    Returns (manifest, evidence, note) or None.
    """
    skeleton=sample_skeleton((intake or {}).get("samples"))
    edits=_structural_edits(manifest,intake,evidence,statement)+_skeleton_edits(manifest,skeleton,statement)
    # Within a pair, edits apply in the order they were proposed (a repeat before a size of one test).
    proposed={id(e):k for k,e in enumerate(edits)}
    edits=_by_agreement(manifest,evidence,edits,skeleton)[:8]
    from itertools import combinations
    for size in (1,2):
        accepted=[];seen=set()
        for combo in combinations(edits,size):
            combo=tuple(sorted(combo,key=lambda e:proposed[id(e)]))
            m,ev=deepcopy(manifest),list(evidence)
            try:
                for apply,_ in combo:m,ev=apply(m,ev)
            except (ValueError,TypeError,KeyError):continue
            for lines in [m["lines"]]+([infer_layout(_fitted(m),intake)] if len(m["fields"])>1 else []):
                if lines is None:continue
                trial=uncapped({**m,"lines":lines})
                from .v4_auto_cite import repeat_total
                total_note=repeat_total(statement,trial)
                if total_note:combo=combo+((None,"; ".join(total_note)),)
                try:validate_manifest(trial)
                except (ValueError,TypeError,KeyError,OverflowError) as exc:
                    # Owner policy: a structure that only exceeds the worker is generated within it.
                    capped=scale_to_capacity(trial) if any(x in str(exc).lower() for x in ("budget","repeat requires","invalid list length","invalid dependent length","invalid word length bounds")) else None
                    if capped is None:continue
                    trial,cap_note=capped;combo=combo+((None,cap_note),)
                if not sample_issues(trial,intake):
                    key=digest(trial)
                    if key not in seen:
                        seen.add(key);accepted.append((trial,ev,"; ".join(note for _,note in combo)))
                    break
        if len(accepted)==1:return accepted[0]
        if accepted:
            verdicts=[_agrees(skeleton,a[0]) for a in accepted]
            if verdicts.count(True)==1 and verdicts.count(False)==len(accepted)-1:
                trial,ev,note=accepted[verdicts.index(True)]
                return trial,ev,note+"; the only reading whose counts the sample skeleton confirms"
            return None
    return None

def _scalar_positions(manifest):
    """(line, token) of the one-token fields that open one input body (of one test under a repeat).

    Positions are known up to the first field that is not one int or one
    nonempty word; tokens after it on its line and later lines are not placed.
    """
    by_name={f["name"]:f for f in manifest["fields"]};pos={}
    for i,line in enumerate(manifest["lines"]):
        for j,n in enumerate(line):
            f=by_name.get(n)
            if not f or not (f["kind"]=="int" or (f["kind"]=="word" and type(f.get("min")) is int and f["min"]>=1)):return pos
            pos[n]=(i,j)
    return pos

def _own_line(manifest,name,pos):
    """Index of the line that holds only `name`, if every earlier line is placed by _scalar_positions."""
    s=next((i for i,line in enumerate(manifest["lines"]) if line==[name]),None)
    if s is None or any(n not in pos for line in manifest["lines"][:s] for n in line):return None
    return s

def _rows_counted(view,at,s,last,offset=0):
    """The skeleton has the count at `at` as the number of lines of the block that starts at line s."""
    return ((last and at[0]+1==s and skeleton_holds(view,at,"lines_after",offset=offset))
            or (not offset and skeleton_holds(view,at,"block",line=s)))

def _cols_counted(view,at,s,compact):
    each,first=("length_each","length") if compact else ("tokens_each","tokens")
    return skeleton_holds(view,at,each) or skeleton_holds(view,at,first,line=s)

# R6: an Input sentence that names a count as a size of this kind ("n lines", "m characters", "length m").
_SIZE_NOUNS={"rows":r"(?:lines?|rows?|strings?)",
             "cols":r"(?:characters?|symbols?|letters?|digits?|columns?|cells?|integers?|numbers?|elements?|values?)",
             "length":r"(?:integers?|numbers?|values?|elements?)"}

def _size_sentence(statement,name,attr):
    """The first Input sentence that names `name` as a size of kind `attr`, or None."""
    from .v4_draft_review import notation,quote_in_source
    named=r"(?<![A-Za-z0-9_])%s(?![A-Za-z0-9_])"%re.escape(name)
    pattern=named+r"\s+(?:[\w-]+\s+){0,2}?"+_SIZE_NOUNS[attr]+r"\b"
    if attr=="cols":pattern="(?:%s|\\blength\\s+(?:of\\s+)?(?:exactly\\s+)?%s)"%(pattern,named)
    for s in _input_sentences(statement or "",named):
        if re.search(pattern,notation(s),re.I) and quote_in_source(s[:600],statement):return s[:600]
    return None

def _skeleton_sizes(m,skeleton,name,attrs,statement):
    """attr -> (earlier integer, source sentence): the one earlier integer that the skeleton gives as
    that size of `name` where the literal disagrees, and that an Input sentence names as such a size."""
    view=skeleton_frame(skeleton,"repeat" in m)
    if not view:return {}
    by_name={f["name"]:f for f in m["fields"]};pos=_scalar_positions(m);s=_own_line(m,name,pos)
    if s is None or name not in by_name:return {}
    f=by_name[name];last=s==len(m["lines"])-1;out={}
    ints=[x for x in pos if by_name[x]["kind"]=="int" and pos[x][0]<s]
    for a in attrs:
        if a=="rows":found=[x for x in ints if _rows_counted(view,pos[x],s,last)]
        elif a=="cols":found=[x for x in ints if _cols_counted(view,pos[x],s,bool(f.get("alphabet")))]
        else:found=[x for x in ints if skeleton_holds(view,pos[x],"tokens",line=s)]
        # Ambiguity (several earlier integers fit) or a literal every sample agrees with: no edit.
        if len(found)!=1 or seen_values(view,pos[found[0]])==[f[a],f[a]]:continue
        # The samples only choose among sizes the source states; an unstated size is never made.
        said=_size_sentence(statement,found[0],a)
        if said:out[a]=(found[0],said)
    return out

def _skeleton_edits(manifest,skeleton,statement=""):
    """R6: a literal grid or list size that the samples contradict, as the earlier integer that the
    sample skeleton gives as that size in every sample. Only a unique candidate that an Input
    sentence names as such a size is proposed; that sentence is its citation, bounds are unchanged.
    Each edit is computed for the draft as it is and, when its first value may become a repeat
    count, for one test body; it applies only to the manifest it was computed for."""
    if not skeleton:return []
    fields=manifest["fields"];edits=[]
    variants=[manifest]
    if "repeat" not in manifest and skeleton.get("body") and len(fields)>1 and manifest["lines"][0]==[fields[0]["name"]] and fields[0]["kind"]=="int":
        variants.append({**manifest,"fields":fields[1:],"lines":manifest["lines"][1:],"repeat":{"min":fields[0]["min"],"max":fields[0]["max"]}})
    for f in fields:
        attrs=tuple(a for a in (("rows","cols") if f["kind"]=="matrix" else ("length",) if f["kind"]=="ints" else ()) if type(f.get(a)) is int)
        if not attrs:continue
        for variant in variants:
            changes=_skeleton_sizes(variant,skeleton,f["name"],attrs,statement)
            if not changes:continue
            def counted(m,ev,name=f["name"],changes=changes,repeated="repeat" in variant):
                if ("repeat" in m)!=repeated or _skeleton_sizes(m,skeleton,name,tuple(changes),statement)!=changes:
                    raise ValueError("The sample skeleton was read for another layout")
                out=[{**{k:v for k,v in x.items() if k not in changes},**{a+"_from":g for a,(g,_) in changes.items()}} if x["name"]==name else x for x in m["fields"]]
                kept=[e for e in ev if not (e.get("field")==name and e.get("attribute") in changes)]
                return {**m,"fields":out},kept+[{"field":name,"attribute":a+"_from","quote":q} for a,(_,q) in changes.items()]
            edits.append((counted,"%s %s: the earlier integer the sample skeleton gives as that size in every published sample%s"%(
                f["name"],", ".join("%s_from %s"%(a,g) for a,(g,_) in changes.items())," of one test" if "repeat" in variant else "")))
    return edits

def _agrees(skeleton,m):
    """True if the skeleton confirms every count of `m` it can place, False if it contradicts one, else None."""
    if not skeleton:return None
    if "repeat" in m and not skeleton.get("tests"):return False
    view=skeleton_frame(skeleton,"repeat" in m)
    if not view:return None
    by_name={f["name"]:f for f in m["fields"]};pos=_scalar_positions(m);verdict=None
    for s,line in enumerate(m["lines"]):
        if any(n not in pos for row in m["lines"][:s] for n in row):break
        if len(line)!=1 or line[0] in pos:continue
        f=by_name[line[0]];last=s==len(m["lines"])-1;checks=[]
        if f["kind"] in ("records","edges") and type(f.get("count_from")) is str:checks.append(("rows",f["count_from"],f.get("count_offset",0)))
        if f["kind"]=="edges" and f.get("tree") and type(f.get("vertices_from")) is str:checks.append(("rows",f["vertices_from"],-1))
        if f["kind"]=="matrix":
            if type(f.get("rows_from")) is str:checks.append(("rows",f["rows_from"],0))
            if type(f.get("cols_from")) is str:checks.append(("cols",f["cols_from"],0))
        if f["kind"]=="ints" and type(f.get("length_from")) is str:checks.append(("tokens",f["length_from"],f.get("length_offset",0)))
        for kind,x,d in checks:
            if x not in pos or s-pos[x][0]>3 or (kind=="rows" and d and not last):continue
            if kind=="rows":ok=_rows_counted(view,pos[x],s,last,d)
            elif kind=="cols":ok=_cols_counted(view,pos[x],s,bool(f.get("alphabet")))
            else:ok=skeleton_holds(view,pos[x],"tokens",line=s,offset=d)
            if not ok:return False
            verdict=True
    return verdict

def _by_agreement(manifest,evidence,edits,skeleton):
    """Candidate edits whose single result the skeleton confirms first, contradicted ones last (stable)."""
    if not skeleton:return edits
    def rank(edit):
        try:m,_=edit[0](deepcopy(manifest),list(evidence))
        except (ValueError,TypeError,KeyError):return 1
        return {True:0,None:1,False:2}[_agrees(skeleton,m)]
    return sorted(edits,key=rank)

SIZE_KEYS=("length_from","count_from","vertices_from","rows_from","cols_from")
_SCALE=10**6

DUPLICATE_GUIDANCE=("Your proposal is identical to an earlier one that failed for the reasons above. "
    "Write a different contract that fixes each listed reason; do not repeat the earlier fields, bounds or quotes unchanged.")

def scale_to_capacity(manifest):
    """The largest proportional cap of the size fields under which the manifest fits the worker.

    Size fields are integers that give a list length, an edge count or a
    vertex count. Each keeps its source bound as declared_max; values, element
    ranges and every other bound are unchanged, and edge endpoint ranges follow
    the capped vertex count. Returns (manifest, note) or None if even the
    smallest sizes do not fit.
    """
    sizes={f.get(k) for f in manifest["fields"] for k in SIZE_KEYS}-{None}
    targets=[f["name"] for f in manifest["fields"] if f["name"] in sizes and f["kind"]=="int" and f["max"]>f["min"] and "declared_max" not in f]
    # A free word's length is a size too (no choices, exact decimal or dependent length).
    targets+=[f["name"] for f in manifest["fields"] if f["kind"]=="word" and f["max"]>f["min"] and "declared_max" not in f
              and not any(k in f for k in ("choices","decimal_min","length_from","separator","exclude_repeated_token","required_groups"))]
    repeat=manifest.get("repeat")
    scale_repeat=type(repeat) is dict and repeat.get("max",0)>repeat.get("min",0) and "declared_max" not in repeat
    if not targets and not scale_repeat:return None

    def capped(p):
        m=deepcopy(manifest);by_name={f["name"]:f for f in m["fields"]}
        for name in targets:
            f=by_name[name];cap=max(f["min"],f["max"]*p//_SCALE)
            if cap<f["max"]:f["declared_max"],f["max"]=f["max"],cap
        if scale_repeat:
            r=m["repeat"];cap=max(r["min"],r["max"]*p//_SCALE)
            if cap<r["max"]:r["declared_max"],r["max"]=r["max"],cap
        for f in m["fields"]:
            parent=by_name.get(f.get("vertices_from")) if f.get("kind")=="edges" else None
            if parent:f["min"]=f.get("base",1);f["max"]=f.get("base",1)+parent["max"]-1
            # An element bound by an earlier capped field follows its cap (a_i <= n).
            bound=by_name.get(f.get("max_from")) if f.get("kind")=="ints" and "max_from_factor" not in f else None
            if bound and bound.get("kind")=="int" and "declared_max" in bound and f["max"]>bound["max"]:
                # R6: the source value is kept to report such an input as capacity, never to admit it.
                f.setdefault("source_max",f["max"]);f["max"]=bound["max"]
            # A word whose length is an earlier capped integer follows that cap.
            length=by_name.get(f.get("length_from")) if f.get("kind")=="word" else None
            if length and length.get("kind")=="int" and f["max"]>length["max"]:
                if "declared_max" in length and f["max"]>max(f["min"],length["max"]):f.setdefault("source_max",f["max"])
                f["max"]=max(f["min"],length["max"])
            # R6: so does a record column bounded by a capped integer.
            for c in (f.get("columns") or []) if f.get("kind")=="records" else ():
                bound=by_name.get(c.get("max_from"))
                if bound and bound.get("kind")=="int" and "declared_max" in bound and c["max"]>max(c["min"],bound["max"]):
                    c.setdefault("source_max",c["max"]);c["max"]=max(c["min"],bound["max"])
            _records_envelope(f)
        return m

    def fits(p):
        try:validate_manifest(capped(p))
        except (ValueError,TypeError,KeyError,OverflowError):return False
        return True

    if not fits(1):return None
    low,high=1,_SCALE-1
    while low<high:
        mid=(low+high+1)//2
        if fits(mid):low=mid
        else:high=mid-1
    m=capped(low)
    changed=["%s %d -> %d"%(f["name"],f["declared_max"],f["max"]) for f in m["fields"] if "declared_max" in f]
    if "declared_max" in m.get("repeat",{}):changed.append("repeat %d -> %d"%(m["repeat"]["declared_max"],m["repeat"]["max"]))
    return m,"generation capped to fit the worker: "+", ".join(changed)+"; the declared bounds are kept as declared_max and checked against the source"

def _input_sentences(statement,pattern):
    """Sentences of the Input section that match `pattern`, in source order.

    R7: the pattern is also tried on the typographic normal form, so that "$$$q$$$ lines
    follow" is read as "q lines follow" (2152C, 967A); the sentence itself is returned."""
    from .v4_draft_review import notation
    section=re.search(r"(?ms)^Input[ \t]*\n(.*?)\nOutput[ \t]*(?:\n|$)",statement)
    text=section.group(1) if section else ""
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+|\n",text) if s.strip() and (re.search(pattern,s,re.I) or re.search(pattern,notation(s),re.I))]

def cite_edge_counts(statement,manifest,evidence):
    """Locate the exact Input sentence ("m lines ...") for an uncited edge count.

    Like cite_dependent_lengths: a citation counts only if it is in the source
    and names the count field; an existing valid citation is never replaced.
    """
    from .v4_draft_review import quote_in_source,notation
    added=[]
    for f in manifest["fields"]:
        c=f.get("count_from") if f.get("kind") in ("edges","records") else None
        if not c:continue
        named=r"(?<![A-Za-z0-9_])"+re.escape(c)+r"(?![A-Za-z0-9_])"
        if any(type(e) is dict and e.get("field")==f["name"] and e.get("attribute")=="count_from" and type(e.get("quote")) is str
               and quote_in_source(e["quote"],statement) and re.search(named,notation(e["quote"])) for e in evidence):continue
        sentences=[s for s in _input_sentences(statement,named+r"\s+lines?\b") if quote_in_source(s,statement)]
        if sentences:added.append({"field":f["name"],"attribute":"count_from","quote":sentences[0][:600]})
    return added

def canonical_graph_counts(statement,manifest,evidence):
    """Exact rewrites of edge-list counts that the field grammar cannot state directly.

    * count_from "n-1" over n vertices becomes tree=true, but only when an
      Input sentence states a tree; that sentence becomes the citation.
    * a count m quoted as "m <= n(n-1)/2" (or n(n-1)) gets that expression at
      the largest n as its maximum, and the per-case inequality as a constraint.
    Returns (notes, evidence); citations of removed attributes are dropped.
    Anything else stays as proposed.
    """
    from .v4_draft_review import pair_count_divisor
    by_name={f["name"]:f for f in manifest["fields"]};notes=[];evidence=list(evidence)
    for f in manifest["fields"]:
        if f.get("kind")!="edges":continue
        v=f.get("vertices_from");c=f.get("count_from")
        if type(c) is str and c not in by_name:
            expr=re.fullmatch(r"\s*([A-Za-z_]\w*)\s*-\s*1\s*",c)
            if not expr or expr[1]!=v:
                raise CompileError("invalid_contract","count_from must name an earlier integer field; use tree=true for exactly n-1 edges of a tree")
            sentences=_input_sentences(statement,r"\btrees?\b")
            if not sentences:
                raise CompileError("invalid_contract","Exactly %s edges without a stated tree: add the edge count as an integer field"%c)
            if f.get("directed"):
                raise CompileError("unsupported_structure","A directed tree cannot be stated with tree=true; no constraint may be dropped")
            removed={"count_from","connected","acyclic","directed","tree"}
            for attr in removed-{"tree"}:f.pop(attr,None)
            f["tree"]=True
            evidence=[e for e in evidence if not (type(e) is dict and e.get("field")==f["name"] and e.get("attribute") in removed)]
            evidence.append({"field":f["name"],"attribute":"tree","quote":sentences[0][:600]})
            notes.append("%s.count_from %r is exactly n-1 edges of the stated tree: tree=true (%s)"%(f["name"],c,sentences[0][:160]))
            continue
        count,vertices=by_name.get(c),by_name.get(v)
        if not count or not vertices or count.get("kind")!="int" or vertices.get("kind")!="int":continue
        quotes=[e["quote"] for e in evidence if type(e) is dict and e.get("field")==c and e.get("attribute")=="max" and type(e.get("quote")) is str]
        divisors={pair_count_divisor(q,c,v) for q in quotes}-{None}
        if len(divisors)!=1:continue
        d=divisors.pop();top=vertices["max"]*(vertices["max"]-1)//d
        pairs={"mul":[{"ref":v},{"sub":[{"ref":v},1]}]}
        bound={"le":[{"ref":c},{"div":[pairs,2]} if d==2 else pairs]}
        if count["max"]!=top:
            notes.append("%s.max %s replaced by %d: the cited bound is %s(%s-1)%s at %s=%d"%(c,count["max"],top,v,v,"/2" if d==2 else "",v,vertices["max"]))
            count["max"]=top
        if bound not in manifest.get("constraints",[]):
            manifest.setdefault("constraints",[]).append(bound)
            notes.append("constraint added exactly as cited: %s <= %s(%s-1)%s"%(c,v,v,"/2" if d==2 else ""))
    return notes,evidence

def quoted_field_bounds(manifest,evidence):
    """Bounds that the cited source inequality states as an earlier field.

    "0 <= a_i <= l" bounds each element of a by l; "1 <= k <= n" relates two
    scalars. Only non-strict chains whose middle term names this field are
    read; the manifest is changed exactly as the quotation says and noted.
    """
    from .v4_draft_review import notation
    fields={f["name"]:f for f in manifest["fields"]};order=[f["name"] for f in manifest["fields"]];notes=[]
    # R6: a record column is bounded like a list element ("1 <= k_i <= n": max_from n).
    owner={c["name"]:f["name"] for f in manifest["fields"] if f.get("kind")=="records" for c in f.get("columns") or [] if type(c) is dict and type(c.get("name")) is str}
    columns={c["name"]:c for f in manifest["fields"] if f.get("kind")=="records" for c in f.get("columns") or [] if type(c) is dict and c.get("name") in owner}
    for item in evidence if type(evidence) is list else ():
        if type(item) is not dict or type(item.get("quote")) is not str:continue
        f=fields.get(item.get("field")) or columns.get(item.get("field"));attr=item.get("attribute")
        if not f or attr not in ("min","max") or f.get("kind") not in ("int","ints"):continue
        listlike=f["kind"]=="ints" or f["name"] in columns;at=order.index(owner.get(f["name"],f["name"]))
        text=notation(item["quote"])
        if "<" in text:continue
        parts=[x.strip() for x in text.split("≤")]
        if len(parts)!=3:continue
        middle=re.sub(r"[\s_{}]","",parts[1].lower())
        if not (middle==f["name"] or middle==f["name"]+"i" or (len(f["name"])==1 and middle.startswith(f["name"]))):continue
        side=(parts[0] if attr=="min" else parts[2]).lower()
        parent=fields.get(side)
        if not parent or parent is f or parent["kind"]!="int" or order.index(side)>=at:continue
        if listlike:
            if attr+"_from" in f:continue
            f[attr+"_from"]=side;f[attr]=parent[attr]
            notes.append("element bound %s.%s taken from the cited inequality as %s_from %s"%(f["name"],attr,attr,side))
        else:
            rels=manifest.setdefault("relations",[])
            if any({r["left"],r["right"]}=={side,f["name"]} for r in rels):continue
            rels.append({"left":side,"right":f["name"],"op":"ge" if attr=="max" else "le"})
            f[attr]=parent[attr]
            notes.append("scalar relation %s %s %s taken from the cited inequality"%(side,">=" if attr=="max" else "<=",f["name"]))
    return notes

def _groupings(names,kinds):
    """Every split of the ordered fields into consecutive lines (matrices alone)."""
    for mask in range(1<<(len(names)-1)):
        lines=[[names[0]]]
        for i in range(1,len(names)):
            if mask>>(i-1)&1:lines.append([names[i]])
            else:lines[-1].append(names[i])
        if all(len(row)==1 or not any(kinds[n]=="matrix" for n in row) for row in lines):
            yield lines

def infer_layout(manifest,intake):
    """The unique line grouping under which every published sample parses, else None.

    Field order, kinds and bounds are untouched; samples decide only line
    breaks, which is the format information they reliably carry.
    """
    if not intake or not intake.get("samples"):return None
    names=[f["name"] for f in manifest["fields"]]
    if not 2<=len(names)<=10:return None
    kinds={f["name"]:f["kind"] for f in manifest["fields"]}
    found=[]
    for lines in _groupings(names,kinds):
        if lines==manifest["lines"]:continue
        candidate={**manifest,"lines":lines}
        try:validate_manifest(candidate)
        except (ValueError,TypeError,KeyError,OverflowError):continue
        if not sample_issues(candidate,intake):
            found.append(lines)
            if len(found)>1:return None
    return found[0] if found else None

def _one_per_line(stdin):
    """The sample is a count t followed by exactly t lines of one token each."""
    rows=_sample_lines(stdin)
    return len(rows)>=2 and re.fullmatch(r"\d+",rows[0].strip()) is not None and len(rows)-1==int(rows[0]) and all(len(r.split())==1 for r in rows[1:])

def _sample_lines(stdin):
    return [x for x in stdin.replace("\r\n","\n").strip("\n").split("\n")]

def _grid_samples(samples):
    """True if every sample is 'r c' followed by r rows of exactly c (>= 2) non-space characters."""
    for s in samples:
        rows=_sample_lines(s.get("stdin",""));head=rows[0].split() if rows else []
        if len(head)<2 or not all(re.fullmatch(r"\d+",x) for x in head[:2]):return False
        r,c=int(head[0]),int(head[1])
        body=[x.rstrip() for x in rows[1:]]
        if r<1 or c<2 or len(body)!=r or any(len(x)!=c or " " in x for x in body):return False
    return bool(samples)

def layout_hints(manifest,intake,issues):
    """Structural repair hints derived from published sample shapes (feedback only).

    They never change the draft: the model decides, and the compiler and the
    reviewer check the result again.
    """
    samples=(intake or {}).get("samples") or []
    if not samples:return []
    hints=[];fields=manifest["fields"];first=fields[0]
    grid=_grid_samples(samples)
    if grid:
        # AX-R2-008: a header "r c" followed by r rows of exactly c characters is a
        # character grid, not r repeated one-line bodies.
        ints=[f["name"] for f in fields if f["kind"]=="int"][:2]
        rows_name,cols_name=(ints+["n","m"][len(ints):])[:2]
        hints.append("Hint: every sample is a header line with the number of rows and columns, followed by exactly that many rows of exactly that many characters without spaces. This is a compact character grid: keep %s and %s as int fields on the first line, then describe the grid as ONE matrix field with rows_from=%s, cols_from=%s, alphabet = the complete allowed character string as stated in the statement (not only the characters seen in the samples), min=0, max=len(alphabet)-1, on its own line. Do not use repeat."%(rows_name,cols_name,rows_name,cols_name))
    if "repeat" not in manifest and first["kind"]=="int" and not grid:
        ratios=set()
        for s in samples:
            rows=_sample_lines(s["stdin"]);head=rows[0].split()
            if not head or not re.fullmatch(r"\d+",head[0]) or int(head[0])<1:ratios=None;break
            rest=len(rows)-1;count=int(head[0])
            if rest<count or rest%count:ratios=None;break
            ratios.add(rest//count)
        if ratios is not None and len(ratios)==1:
            k=ratios.pop()
            hints.append("Hint: in every sample the first value %s counts the following %d-line bodies. Put %s's source bounds in repeat {min,max,quote}, remove %s from rows, and describe ONE body (%d line(s)) in rows."%(first["name"],k,first["name"],first["name"],k))
    # R6: a header line with more than the count, then exactly count lines of k tokens.
    positions=None;width=set()
    for s in samples:
        rows=_sample_lines(s["stdin"]);head=rows[0].split() if rows else []
        found={j for j,x in enumerate(head) if re.fullmatch(r"\d+",x) and int(x)==len(rows)-1}
        positions=found if positions is None else positions&found
        width|={len(r.split()) for r in rows[1:]}
    if positions and len(positions)==1 and len(width)==1 and not grid and len(_sample_lines(samples[0]["stdin"])[0].split())>=2:
        j=positions.pop();k=width.pop();line=manifest["lines"][0] if manifest["lines"] else []
        count=line[j] if j<len(line) else "the count"
        hints.append("Hint: every sample is a first line whose value %s counts the following lines, each holding exactly %d integer(s). Keep the first line as int fields and describe those lines as ONE records field {kind: records, count_from: %s, columns: [%d int columns {name, kind: int, min, max}]} on its own line; cite each column's bounds by its name."%(count,k,count,k))
    earlier=[f["name"] for f in fields if f["kind"]=="int"]
    for f in fields:
        if f["kind"]=="ints" and "length" in f and any(f["name"] in x for x in issues) and earlier:
            hints.append("Hint: list %s has fixed length %d but the samples disagree; if its length is an earlier integer, use length_from (one of: %s)."%(f["name"],f["length"],", ".join(n for n in earlier if n!=f["name"])))
    return hints

def _normal(value):
    return " ".join(str(value).lower().split())

def names_constraint(note):
    """R7: a model note that names an input constraint: a comparison, a number, a quotation,
    or a statement that something could not be represented."""
    from .v4_clause_coverage import unrepresentable,norm
    text=norm(note)
    return bool(re.search(r"[<>=≤≥≠]|\d|[\"«“]|'[^']+'",text)) or unrepresentable(note)

def _grams(value,n=6):
    words=[w for w in re.findall(r"[a-z0-9_]+",str(value).lower()) if w not in ("the","a","an")]
    return {tuple(words[i:i+n]) for i in range(len(words)-n+1)}

def canonical_ir(ir,echo_of=None):
    """Remove model output that carries no source meaning; record every removal.

    Float comparison options have no effect unless the policy is float_tokens,
    and an unresolved item that only repeats these instructions says nothing
    about the problem. Neither removal touches a field, bound or guarantee.
    """
    ir=deepcopy(ir);notes=[]
    out=ir.get("output")
    if type(out) is dict and out.get("policy")!="float_tokens":
        dropped=[k for k in _FLOAT_ONLY if k in out]
        for k in dropped:out.pop(k)
        if dropped:notes.append("Ignored float-only output options for policy %s: %s"%(out.get("policy"),", ".join(dropped)))
    if type(ir.get("unresolved")) is list:
        # Only the compiler and reviewer issue manual-review reminders; a model
        # item using that prefix must stay a blocking concern.
        ir["unresolved"]=["Model note: "+x[len("Manual semantic review:"):].strip() if type(x) is str and x.lower().startswith("manual semantic review") else x
                          for x in ir["unresolved"]]
        guide=_normal(INSTRUCTIONS);guide_grams=_grams(INSTRUCTIONS)
        # An item that repeats a six-word run of these instructions parrots the
        # authoring vocabulary instead of describing the statement.
        # R7: never one that names an input constraint (a comparison, a number, a quotation)
        # or says that something could not be represented: that note must reach the gate (1371C).
        kept=[x for x in ir["unresolved"] if not (type(x) is str and ((len(_normal(x))>=12 and _normal(x) in guide) or _grams(x)&guide_grams)
                                                   and not names_constraint(x))]
        if len(kept)!=len(ir["unresolved"]):
            notes.append("Removed %d unresolved item(s) that only repeat the authoring instructions"%(len(ir["unresolved"])-len(kept)))
        ir["unresolved"]=kept
        # AX-R2-008: a model that copies the engine's own error message (for example
        # "sample_mismatch: ...") into unresolved is not reporting a statement
        # constraint. The candidate is checked against the samples again anyway, so
        # only such verbatim echoes of compiler feedback are removed; the model's own
        # notes stay blocking.
        sent=[x for x in (echo_of or []) if type(x) is str and re.match(r"[a-z_]+: ",x)]
        if sent:
            sent_grams=set().union(*(_grams(x) for x in sent))
            kept=[x for x in ir["unresolved"] if not (type(x) is str and re.match(r"\s*[a-z_]+: ",x) and _grams(x)&sent_grams)]
            if len(kept)!=len(ir["unresolved"]):
                notes.append("Removed %d unresolved item(s) that only repeat the engine's repair feedback; the candidate is checked against the samples again"%(len(ir["unresolved"])-len(kept)))
            ir["unresolved"]=kept
    rows=ir.get("rows")
    if type(ir.get("evidence")) is list and type(rows) is list:
        declared={(f.get("name"),a) for row in rows if type(row) is list for f in row if type(f) is dict for a in f if a not in ("name","kind")}
        # R6: record columns are cited by their own names.
        declared|={(c.get("name"),a) for row in rows if type(row) is list for f in row if type(f) is dict and f.get("kind")=="records" and type(f.get("columns")) is list
                   for c in f["columns"] if type(c) is dict for a in c if a not in ("name","kind")}
        kept=[e for e in ir["evidence"] if not (type(e) is dict and (e.get("field"),e.get("attribute")) not in declared)]
        if len(kept)!=len(ir["evidence"]):
            notes.append("Removed %d quotation(s) for attributes that no field declares"%(len(ir["evidence"])-len(kept)))
        ir["evidence"]=kept
    return ir,notes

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
rows lists the input lines in source order; each line lists its field descriptors.
Field kinds:
  int {min,max}.
  word {min,max = length limits, alphabet = every allowed character}, optionally length_from = an earlier int or word giving its exact length.
  word {choices = the complete allowed tokens} when the statement lists the possible tokens.
  int and ints values are exact up to 9223372036854775807 (2^63-1), so bounds such as 10^18 or 3*10^18 stay int with min/max cited.
  only an exact integer larger than 9223372036854775807 is word {alphabet "0123456789", decimal_min, decimal_max as digit strings, min,max = their digit counts}.
  ints = list of integers {min,max per element, length (fixed) or length_from (an earlier int)}; optional sorted, descending, unique only when stated;
    optional min_from/max_from name an earlier int that bounds every element.
  matrix {min,max per cell, rows or rows_from, cols or cols_from}. For compact character grids (one string per row without spaces), add alphabet as the complete allowed character string, min=0 and max=len(alphabet)-1. Internal cell values are alphabet indices; stdin is serialized as characters. Cite the alphabet and both dimensions, not derived indices. Do not encode character grids as space-separated integer cells.
  edges = a graph edge list on its own line group, one line "u v" (or "u v w") per edge:
    {vertices_from = earlier int n, count_from = earlier int m, or tree=true for exactly n-1 edges; base 1 (or 0);
     optional directed, simple (no self-loops or repeated edges), connected, acyclic, weights {min,max}}. Set only what the statement states.
  records = a block of lines with the same integer columns, on its own line group, one row per line ("each of the next m lines holds x_j and y_j"):
    {count_from = earlier int giving the number of lines, optional count_offset for "n-1 lines", columns = [{name, kind "int", min, max, optional min_from/max_from = earlier int}, ...]}.
    Cite each column's min/max by the column's own name. A list whose length is an earlier int plus a constant ("m-1 values c_2, ..., c_m") is ints with length_from m and length_offset -1.
    Only when stated: sorted/descending/unique on a column (its values over the rows) or on the block (whole rows in order),
    and block relations [{left, right, op}] between two columns of one row ("l_i <= r_i" is l le r).
min/max are the exact source limits, never values seen in samples. Leave out optional attributes the statement does not require.
Scalar inequalities between two input integers use relations with the earlier field on the left: n then k with k<=n is {left:"n",right:"k",op:"ge"}.
  A constant goes into offset (left + offset op right): "k <= n-1" is {left:"n",right:"k",op:"ge",offset:-1}. Distinct integers on one line: op "ne" for every pair.
If a count t precedes t repeated bodies (test cases or rows), put it in repeat {min,max,quote} and describe ONE body in rows.
constraints (optional) lists guarantees between fields of ONE input body that field bounds and relations cannot state,
as {predicate, quote}; quote is the exact source sentence. Do not repeat plain field bounds there.
When the statement has no such guarantee, omit constraints and do not mention their absence anywhere.
predicate grammar (JSON, nothing else is accepted):
  expression: integer literal | {"ref":"n"} | {"len":"a"} (list or word) | {"sum"|"min_of"|"max_of"|"distinct":"a"} (integer list)
    | {"count":{"of":"a","equals":K}} | {"count":{"of":"a","mod":[K,R]}} (items x with x%K==R)
    | {"count":{"of":"s","chars":"xyz"}} (characters of word s in the set)
    | {"add"|"min"|"max":[e,e,...]} | {"sub"|"mul":[e,e]} | {"div"|"mod":[e,K]} (K positive literal) | {"digit_sum"|"digit_count":e}
    | {"prefix_min"|"prefix_max":{"of":"a"}} (smallest/largest running sum of list a over its nonempty prefixes)
    | {"prefix_min"|"prefix_max"|"weighted_sum":{"of":"s","weights":{"(":1,")":-1}}} (running balance of word s; unlisted characters add 0)
  predicate: {"le"|"lt"|"ge"|"gt"|"eq"|"ne":[e,e]} | {"all"|"any":[p,...]} | {"not":p}
    a comparison operand may also be the exact quotient {"ratio":[e,e]} ("n/k <= 10^5": {"le":[{"ratio":[{"ref":"n"},{"ref":"k"}]},100000]})
  example, "the total of all a_i is even": {"eq":[{"mod":[{"sum":"a"},2]},0]}
  example, "the string contains at least one digit 7": {"ge":[{"count":{"of":"s","chars":"7"}},1]}
  example, "s is a regular bracket sequence": {"all":[{"ge":[{"prefix_min":{"of":"s","weights":{"(":1,")":-1}}},0]},{"eq":[{"weighted_sum":{"of":"s","weights":{"(":1,")":-1}}},0]}]}
A matrix field is visible to constraints as its row-major list of cells (alphabet indices for compact character matrices).
output.policy is tokens unless exact, unordered or explicit float tolerance is required; tolerance and output_count belong only to float_tokens.
Return precise source evidence (exact quotations) for every field bound, length and choice.
Use unresolved only for nested repeats, cross-case sums, graph/tree constraints, guarantees that the constraint grammar cannot state,
ambiguous semantics or multiple valid outputs not expressible by these policies. Never omit them.
unresolved describes the problem statement only: never put implementation advice, programming-language limits, overflow or performance remarks there.
If previous_proposal and repair_feedback are supplied, correct that proposal; do not repeat a rejected one.
sample_layout, when supplied, is measured from the published sample inputs only: the values on each input line and which earlier
value equals, in every sample, the number of later lines, the number of values on a line or the length of a word. Use it to choose rows,
line breaks, repeat and the *_from counts. It is not a source: min, max, alphabets, choices and guarantees come from the statement.
Examples test format, not completeness of constraints. Do not invent samples or constraints."""

def _request_bytes(task,data,shape):
    """Upper estimate of a provider request: the payload, its schema and the fixed envelope."""
    return len(json.dumps({"task":task,"data":data},ensure_ascii=False).encode())+len(json.dumps(shape).encode())+1500

def layout_request(request,layout,shape):
    """R6: the request with the sample layout hint, unless that would exceed the request limit."""
    if not layout:return request
    from .v4_provider import MAX_REQUEST
    keys=list(request)
    at=keys.index("samples")+1 if "samples" in keys else len(keys)
    trial={k:request[k] for k in keys[:at]};trial["sample_layout"]=layout;trial.update({k:request[k] for k in keys[at:]})
    data={"stage":"problem_understanding_v3",**trial}
    return trial if _request_bytes("contract_draft",data,shape)<=MAX_REQUEST else request

def understand(statement,intake,provider,*,attempts=MAX_ATTEMPTS,wall_seconds=WALL_SECONDS):
    if not 1<=attempts<=MAX_ATTEMPTS or not 1<=wall_seconds<=WALL_SECONDS:raise ValueError("Invalid V3 budget")
    if intake is None:intake=prepare_problem("text",text=statement)["intake"]
    validate_intake(intake,statement)
    blocked=formula_gap(statement)
    if blocked:
        # Nothing a model proposes can state a formula nobody can read: stop
        # before spending any model call and ask for the operator's text.
        raise CompileError("formula_not_transcribed","Not represented: «%s» (%s)"%(blocked[:240],repair_hint({"kind":"formula_image","text":blocked},False)))
    # A provider may declare its own per-call time (cloud adapters: their HTTP
    # timeout); the local model keeps 55 s and the 180 s stage budget unchanged.
    per_call=getattr(provider,"call_seconds",55)
    per_call=min(180,per_call) if type(per_call) in (int,float) and per_call>=1 else 55
    if per_call>55:wall_seconds=max(wall_seconds,attempts*per_call)
    intake=deepcopy(intake);deadline=time.monotonic()+wall_seconds;history=[];sample_origin="imported_or_supplied"
    cancel=threading.Event()
    def ask(task,data,shape):
        remaining=deadline-time.monotonic()
        if remaining<=0:raise ProviderError("inference_deadline")
        # Use the established, allowlisted provider task and preserve the
        # stage in the payload (including cache identity). No provider changes.
        return bounded_propose(provider,"contract_draft",{"stage":task,**data},shape,cancel=cancel,deadline=min(per_call,remaining))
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
    seen=set();feedback=[];best=None;last=None;previous=None;failed={}
    # R6: the line layout measured from the published samples (a hint; never a source).
    layout=skeleton_hint(sample_skeleton(intake["samples"]))
    for attempt in range(attempts):
        identity=None
        try:
            request={"statement":statement,"samples":intake["samples"],"instruction":INSTRUCTIONS,
                     "repair_feedback":feedback,"source_candidate":None}
            if previous is not None and feedback:request["previous_proposal"]=previous
            request=layout_request(request,layout,schema(core=True))
            ir=ask("problem_understanding_v3",request,schema(core=True))
            previous=ir
            validated_result(ir,schema(core=True))
            identity=digest(ir)
            if identity in seen:raise CompileError("duplicate_proposal","Previous proposed contract already failed or needs review")
            seen.add(identity)
            compiled=compile_ir(statement,ir,intake,echo_of=feedback)
            history.append({"stage":"compile","attempt":attempt+1,"status":compiled["compiler"]["status"]})
            if best is None or len(compiled["compiler"]["blockers"])<len(best["compiler"]["blockers"]):best=compiled
            if not compiled["compiler"]["blockers"]:break
            feedback=compiled["compiler"]["blockers"][:6]
            failed[identity]=list(feedback)
            # DE-15: a note of the model that blocks is not an input guarantee
            # gap the compiler found; say what the unresolved list is for.
            if any(b in (ir.get("unresolved") or []) for b in compiled["compiler"]["blockers"]):
                feedback.append(NOTE_GUIDANCE)
        except (ProviderError,CompileError,ValueError,TypeError,KeyError) as exc:
            code=getattr(exc,"code","provider_or_contract_error")
            history.append({"stage":"compile","attempt":attempt+1,"status":"rejected","code":code,"reason":str(exc)[:220]})
            if code=="duplicate_proposal":
                # DE-26: the same contract again. Its first reason is the real one.
                if last is None:last=exc
                feedback=failed.get(identity,feedback)+[DUPLICATE_GUIDANCE]
                previous=None
                continue
            last=exc
            feedback=[code+": "+str(exc)[:700]]
            if identity is not None:failed[identity]=list(feedback)
            if "Element bounds require an earlier integer field" in str(exc):
                feedback.append("Remove min_from/max_from from scalar fields; use relations. For n then k with k<=n: left=n,right=k,op=ge. List element bounds must use actual element limits from the source.")
            if "List must be non-increasing" in str(exc) or "non-decreasing" in str(exc):
                feedback.append("Check explicit order direction. Do not reverse the source examples or loosen input order.")
            if str(exc) in ("model_busy","local_model_unavailable","inference_deadline","inference_cancelled","cloud_consent_required","unsupported_task","unsupported_model_or_task"):break
    if best is None:
        raise CompileError(getattr(last,"code","no_valid_draft"),str(last or "No compatible draft"))
    best["compiler"].update(history=history,sample_origin=sample_origin)
    return {"status":"draft_unreviewed",**best,"intake":intake,
            "warning":"Draft only. Confirm source constraints and independently check reference outputs before approval."}
