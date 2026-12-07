"""Bounded observational debugging for approved stdio packages. No universal correctness claim."""
import time
from collections import Counter
from .v4_contracts import validate_package,serialize,generate,smaller,equal,digest,complexity,parse_stdin
from .v4_isolation import execute_stdio
from .v4_shrinking import failure_signature,coarse_candidates,vertex_compactions,small_cases,SMALL_INPUT_BYTES,LARGE_INPUT_BYTES
from .v4_checker import judge_output
from .v4_test_plan import LEVELS, plan, unique_proposals
from .v4_run_report import RunLedger,BudgetExhausted,sha
from .v4_graph import observed_graph
from .v4_profiling import attach_profile
from .v4_loop_observations import with_loops
from .v4_diagnostic_context import diagnose_execution
from .v4_compare import rank
from .v4_cfg import output_chain

# Largest passing input (bytes) shown as the example of a solution with no failure: big enough
# to be a real case, small enough for the graph/grid drawings (≤24 vertices) and a full trace.
EXAMPLE_MAX_BYTES = 400
from .v4_guidance import hypothesis_cases,suggestions,classify_probe
from .v4_provider import OllamaProvider,DIAGNOSIS_SCHEMA,check_hypotheses,check_facts,ProviderError,bounded_propose

# R7: shrinking may use at most this share of the session; the rest is kept for replay and structure.
SHRINK_SESSION_SHARE=.6
# R7: wall time of one reduction probe at the scale of a large witness (two worker calls of
# about 1.5 s each, start-up included). Shrinking a large original stops after the call
# budget times this, even when its probes are cheap by size: each still pays worker start-up.
PROBE_UNIT_SECONDS=3.0

def traced_prefix(plain,traced,mark_key):
    """AX-R2-001 / R7: a traced run that exceeded the worker limit still recorded its first events.

    The verdict always comes from the plain run. The events are the prefix of a traced run of the
    same source on the same input, kept as a truncated trace instead of an empty one."""
    events=traced.get("events") if type(traced.get("events")) is list else []
    out={**plain,"events":events,mark_key:"over_worker_limit_"+traced["status"]}
    if events:
        out.update(trace_status="truncated",trace_basis="prefix_of_traced_run_over_worker_limit")
    return out

def oracle(p,stdin,run,trace_limit=0,*,case=None,input_domain=None):
    first=run(p["reference"],stdin,trace_limit)
    if first["status"]!="ok":return first
    if "checker" in p or p["manifest"]["output"] == "float_tokens":
        judgment=judge_output(p,case,first.get("stdout"),first.get("stdout"))
        if judgment["status"]!="accepted":
            return {"status":"oracle_disagreement","primary":first,"judgment":judgment}
        first={**first,"judgment":judgment}
    if "logic_contract" in p:
        from .v4_preparation_properties import property_observations
        checks = property_observations(p, case, first.get("stdout"))
        if any(x["status"] != "satisfied" for x in checks):
            return {"status": "oracle_disagreement", "detail": "reviewed_property_conflict", "properties": checks}
    for c in p["controls"]:
        if serialize(p["manifest"] if input_domain is None else input_domain,c["case"])==stdin and judge_output(p,c["case"],first.get("stdout"),c["expected"])["status"]!="accepted":
            return {"status":"oracle_disagreement","primary":first,"known_expected":c["expected"]}
    if "reference_alt" not in p:return first
    second=run(p["reference_alt"],stdin,0)
    if second["status"]=="cancelled":return second
    if second["status"]!="ok" or judge_output(p,case,second.get("stdout"),first.get("stdout"))["status"]!="accepted":
        return {"status":"oracle_disagreement","primary":first,"alternative":second}
    if "logic_contract" in p and any(x["status"] != "satisfied" for x in property_observations(p, case, second.get("stdout"))):
        return {"status": "oracle_disagreement", "detail": "alternative_reviewed_property_conflict"}
    return {**first,"alternative_agreed":True}

def review(p,run=execute_stdio):
    validate_package(p);m=p["manifest"];checks=[]
    for c in p["controls"]:
        r=oracle(p,serialize(m,c["case"]),lambda src,stdin,limit:run(src,stdin,trace_limit=limit),case=c["case"])
        checks.append({"case":c["case"],"status":r["status"],"matches":r["status"]=="ok" and judge_output(p,c["case"],r["stdout"],c["expected"])["status"]=="accepted"})
    return {"passed":all(x["matches"] for x in checks),"checks":checks,"limitation":"Finite owner-supplied controls, not proof of reference correctness."}

def observed_example(p,source,witness):
    """Reuse an instrumented search pair, without another guest or AI call."""
    from .v4_branches import observed_branches
    from .v4_execution_diagnostics import execution_diagnostics
    from .v4_localization import localize
    def graph(code,execution):
        g=with_loops(attach_profile(observed_graph(execution.get("events",[]),code),execution),code,execution)
        g["output_chain"]=output_chain(code,execution,g)
        g["branches"]=observed_branches(code,execution,cfg=g["static_cfg"])
        return g
    student=witness["student"];sg=graph(source,student);rg=graph(p["reference"],witness["reference"])
    progress=execution_diagnostics(source,student)
    return {"status":"profiled_execution","kind":"match" if witness["kind"]=="match" else student["status"],
            "witness":witness,"package_sha256":digest(p),"student_source":source,"reference_source":p["reference"],
            "student_graph":sg,"reference_graph":rg,"replay_count":0,"attempts":1,"reused_search_trace":True,
            "execution_diagnostics":progress,"evidence_localization":localize(source,witness,sg,diagnostics=progress),
            **diagnose_execution(p,source,witness),
            "scope":"One example already observed during bounded search, not a failure witness or proof of general correctness. Instrumented timing is not normal runtime."}

def analyze_package(p,source,seed=2026,count=6,reduce_calls=12,case=None,provider=None,run=execute_stdio,cancel=None,generator="boundary_random",guided=False,spectrum=False,*,session_seconds=240,run_id=None,capture_example=False,max_worker_calls=None,worker_seconds=None,prepared=None,prepared_suite="extended"):
    if type(count) is not int or not 1<=count<=12 or type(reduce_calls) is not int or not 0<=reduce_calls<=32:
        raise ValueError("Invalid analysis budget")
    if type(session_seconds) not in (int,float) or not 1<=session_seconds<=300:raise ValueError("Invalid session budget")
    if prepared is not None:
        from .v4_preparation import validate_artifact
        from .v4_isolation import configured_image
        validate_artifact(p, prepared, configured_image(), allow_legacy_replay=True)
        if case is not None or generator != "catalog":
            raise ValueError("Prepared suites are only for catalog search")
    if prepared_suite not in ("core", "extended") or (prepared is None and prepared_suite != "extended"):
        raise ValueError("Invalid prepared suite selection")
    prepared_count = len(prepared[prepared_suite]) if prepared is not None else 0
    default_worker_calls = 3 * (8 + len(p.get("test_plan", {}).get("fixed", ())) + max(count, prepared_count) + reduce_calls + 3 + 6 + 4)
    if max_worker_calls is not None and (type(max_worker_calls) is not int or not 1 <= max_worker_calls <= default_worker_calls):
        raise ValueError("Invalid worker call budget")
    if worker_seconds is not None and (type(worker_seconds) not in (int, float) or not .05 <= worker_seconds <= 3):
        raise ValueError("Invalid per-worker budget")
    ledger=RunLedger("analysis",source,package=p,run_id=run_id,session_seconds=session_seconds,
        max_executions=default_worker_calls if max_worker_calls is None else max_worker_calls,
        parameters={"seed":seed,"count":count,"reduce_calls":reduce_calls,"case":case,"generator":generator,
                    "spectrum":spectrum,"guided":guided,"ai_requested":provider is not None,
                    "model":getattr(provider,"model",None),"trace_limit":128,"replays":3,"capture_example":capture_example,
                    **({"prepared_artifact_sha256":digest(prepared),"prepared_tests":prepared_count,
                        "prepared_suite":prepared_suite} if prepared is not None else {})})
    for stage,enabled in (("guided_search",guided and provider is not None),("guided_confirmation",guided and provider is not None),
                          ("diagnosis",provider is not None),("spectrum",spectrum)):
        if not enabled:ledger.skip(stage,"not_requested")
    try:
        result=_analyze_package(p,source,seed,count,reduce_calls,case,provider,run,cancel,generator,guided,spectrum,ledger,capture_example,worker_seconds,prepared,prepared_suite)
        return ledger.finish(result)
    except BudgetExhausted as exc:
        return ledger.finish({"status":"inconclusive","stop_reason":str(exc),
                              "scope":"Analysis stopped at a declared session budget checkpoint. Partial observations are not a new verified verdict."},stop_reason=str(exc))

def _analyze_package(p,source,seed,count,reduce_calls,case,provider,run,cancel,generator,guided,spectrum,ledger,capture_example,worker_seconds,prepared=None,prepared_suite="extended"):
    ledger.enter("validation")
    validate_package(p);m=p["manifest"]
    if type(count) is not int or not 1<=count<=12 or type(reduce_calls) is not int or not 0<=reduce_calls<=32: raise ValueError("Invalid analysis budget")
    if type(seed) is not int or not 0<=seed<=2**32-1: raise ValueError("Invalid seed")
    if generator not in ("boundary_random", "hypothesis", "catalog", "uniform_random"):
        raise ValueError("Unsupported generator")
    catalog_search = generator in ("catalog", "uniform_random")
    if catalog_search and "test_plan" not in p:
        raise ValueError("Catalog generator requires a test plan")
    saved = {row["stdin"]: row for row in prepared["tests"]} if prepared is not None else {}
    start=time.monotonic(); attempts=0; executions=0
    guidance={"status":"disabled","rejected":0,"probes":[]};suggested=False
    def invoke(src,stdin,trace_limit,role="reference"):
        nonlocal executions
        executions+=1
        options = {"cancel": cancel} if cancel is not None else {}
        if worker_seconds is not None:
            options["seconds"] = worker_seconds
        if catalog_search and trace_limit == 0:
            options["mode"] = "benchmark_uninstrumented"
        if prepared is not None:
            options["image"] = prepared["image_id"]
        result = ledger.execute(run, role, src, stdin, trace_limit=trace_limit, **options)
        if prepared is not None and (result.get("image_id") != prepared["image_id"] or result.get("cleanup_confirmed") is not True
                                     or result.get("source_sha256") != sha(src) or result.get("input_sha256") != sha(stdin)):
            return {"status": "infrastructure_error", "detail": "prepared_worker_identity_unavailable"}
        return result
    validated_inputs=set()
    def pair(c,trace_limit=0):
        nonlocal attempts
        attempts+=1;ledger.pair_attempts+=1
        stdin=serialize(m,c)
        # Reject broken generator/reducer output before invoking either solution.
        if stdin not in validated_inputs:
            if parse_stdin(m,stdin)!=c:
                raise ValueError("Input does not round-trip through the approved manifest")
            validated_inputs.add(stdin)
        if cancel is not None and cancel.is_set():return {"kind":"cancelled","case":c,"stdin":stdin}
        cached = saved.get(stdin)
        if cached is not None and trace_limit == 0:
            ref = {"status": "ok", "stdout": cached["expected"], "events": [], "prepared_oracle": True}
        else:
            ref=oracle(p,stdin,invoke,trace_limit,case=c)
            if trace_limit and ref.get("status") in ("timeout","output_limit"):
                # AX-R2-001: tracing the reference can exceed the worker limits on a large
                # witness. A verdict needs the reference output, not its trace: take the saved
                # expected output, or run the same reference again without tracing.
                plain=({"status":"ok","stdout":cached["expected"],"events":[],"prepared_oracle":True} if cached is not None
                       else oracle(p,stdin,invoke,0,case=c))
                if plain.get("status")=="ok":
                    ref=traced_prefix(plain,ref,"reference_trace")
                elif plain.get("status")=="cancelled":
                    ref=plain
            if cached is not None and ref.get("status") == "ok" and ref.get("stdout") != cached["expected"]:
                ref = {"status": "oracle_disagreement", "detail": "prepared_reference_changed"}
        if ref["status"]=="cancelled":return {"kind":"cancelled","case":c,"stdin":stdin}
        if ref["status"]!="ok": return {"kind":"oracle_unavailable","case":c,"stdin":stdin,"reference":ref}
        actual=invoke(source,stdin,trace_limit,role="student")
        if trace_limit and actual.get("status") in ("timeout","output_limit"):
            # AX-R2-001: the same holds for the student's trace on a huge witness. The
            # verdict comes from the plain run; only the explanation loses its trace.
            plain=invoke(source,stdin,0,role="student")
            if plain.get("status")!="cancelled":
                actual=traced_prefix(plain,actual,"student_trace")
        status=actual["status"]
        judgment=None
        if status=="cancelled":kind="cancelled"
        elif status=="ok":
            judgment=judge_output(p,c,actual.get("stdout"),ref.get("stdout"))
            kind={"accepted":"match","rejected":"wrong_answer","unavailable":"oracle_unavailable"}[judgment["status"]]
            if "logic_contract" in p:
                from .v4_preparation_properties import property_observations
                checks = property_observations(p, c, actual.get("stdout"))
                judgment = {**judgment, "reviewed_properties": checks}
                if kind == "match" and any(x["status"] == "violated" for x in checks):
                    judgment.update(status="unavailable", reason="reviewed_property_conflict")
                    kind = "oracle_unavailable"
        elif status=="exception": kind="exception"
        else: kind="inconclusive"
        return {"kind":kind,"case":c,"stdin":stdin,"student":actual,"reference":ref,"judgment":judgment}
    search = None
    if catalog_search:
        search = {"generator_version": p["test_plan"]["version"], "seed": seed,
                  "proposed": 0, "rejected_invalid": 0, "duplicate": 0, "unique_executed": 0,
                  "generated_budget": count, "saved_controls": len(p["controls"]),
                  "saved_generated": len(p["test_plan"].get("fixed", [])),
                  "levels": dict.fromkeys(LEVELS, 0), "tests": []}
        ledger.search = search
        if case is not None:
            serialize(m, case)
            proposals = ({"case": case, "level": None, "origin": "specific_input", "strategy": "manual"},)
        elif prepared is not None:
            search.update(prepared_artifact_sha256=digest(prepared), prepared_suite=prepared_suite,
                          prepared_planned=len(prepared[prepared_suite]), generated_budget=0,
                          saved_generated=len(prepared["tests"]) - len(p["controls"]))
            prepared_rows = {r["id"]: r for r in prepared["tests"]}
            core_ids = set(prepared["core"])
            ordered_ids = prepared["core"] + [key for key in prepared[prepared_suite] if key not in core_ids]
            # R7: a student search stops at its first failure, so the smallest saved inputs go
            # first and that failure is the smallest saved witness. Without a failure every
            # planned test still runs; the order changes nothing else.
            size = {r["id"]: len(r["stdin"].encode("utf-8")) for r in prepared["tests"]}
            ordered_ids = sorted(ordered_ids, key=lambda key: size[key])
            search["prepared_order"] = "ascending_input_size"
            proposals = ({"case": r["case"], "level": r["level"], "origin": "reference_derived",
                          "strategy": "prepared_saved", "prepared_test_id": r["id"]} for r in (prepared_rows[key] for key in ordered_ids))
        else:
            proposals = plan(p, seed, count, generator)
        cases = ((row["case"], row) for row, _ in unique_proposals(m, proposals, search))
    else:
        generated = hypothesis_cases(m, seed, count) if generator == "hypothesis" else generate(m, seed, count)
        candidates = [case] if case is not None else [control["case"] for control in p["controls"]] + list(generated)
        cases = ((candidate, None) for candidate in candidates)
    ledger.enter("search")
    seen=set();found=None;example=None;inconclusive=Counter();first_inconclusive=None
    example_rank_best=None
    def example_rank(proposal, result):
        published = bool(proposal) and (proposal.get("origin") == "published" or proposal.get("level") == "published")
        size = len(result.get("stdin") or "")
        return (1 if size <= EXAMPLE_MAX_BYTES else 0, 1 if published else 0, size if size <= EXAMPLE_MAX_BYTES else -size)
    for c, proposal in cases:
        key=digest(c)
        if key in seen: continue
        seen.add(key)
        result=pair(c,128 if capture_example and example is None and not catalog_search else 0)
        if search is not None and result["kind"] != "cancelled":
            search["unique_executed"] += 1
            if proposal["level"] is not None:
                search["levels"][proposal["level"]] += 1
            search["tests"].append({**{k: v for k, v in proposal.items() if k != "case"},
                                    "input_sha256": sha(result["stdin"]), "outcome": result["kind"]})
        if result["kind"]=="cancelled":return {"status":"cancelled","attempts":attempts}
        if result["kind"]=="oracle_unavailable":
            return {"status":"oracle_unavailable","detail":result,"attempts":attempts}
        if result["kind"] in ("wrong_answer","exception"):
            found=result
            if search is not None:
                search["selected_case_origin"] = search["tests"][-1]
                search["first_mismatch_ms"] = ledger.elapsed()
            break
        if capture_example and (not catalog_search or result["kind"] == "match"):
            # The example shown for a solution with no failure: tests now run smallest first, so the
            # first passing test is usually trivial ("1 0 / 0"). Prefer a published sample of the
            # problem, then the largest passing test that is still small enough to draw and trace.
            rank = example_rank(proposal, result)
            if example is None or (catalog_search and rank > example_rank_best):
                example, example_rank_best = result, rank
        if result["kind"] == "inconclusive":
            inconclusive[result["student"]["status"]] += 1
            if first_inconclusive is None:
                first_inconclusive = result
    def run_suggestions(witness=None,hypotheses=()):
        nonlocal suggested
        suggested=True
        ledger.enter("guided_confirmation" if witness else "guided_search")
        ledger.check()
        if cancel is not None and cancel.is_set():return None
        try:
            proposals,rejected=suggestions(provider,m,source,witness,hypotheses,cancel=cancel)
            guidance.update(status="completed",rejected=rejected,usage=getattr(provider,"usage",{}))
        except (ProviderError,ValueError) as exc:
            guidance.update(status="unavailable_or_invalid",error=str(exc)[:120]);ledger.close_stage("partial");return None
        first=None
        for proposal in proposals:
            key=digest(proposal["case"])
            if key in seen:
                guidance["rejected"]+=1;continue
            seen.add(key)
            result=pair(proposal["case"])
            guidance["probes"].append(classify_probe(proposal,result))
            if result["kind"]=="inconclusive":inconclusive[result["student"]["status"]]+=1
            if result["kind"]=="cancelled":return None
            if result["kind"]=="oracle_unavailable":return result
            if first is None and result["kind"] in ("wrong_answer","exception"):first=result
        return first
    if not found and provider is not None and guided and case is None:
        found=run_suggestions()
        if found and found["kind"]=="oracle_unavailable":return {"status":"oracle_unavailable","attempts":attempts,"detail":found,"guidance":guidance}
        if cancel is not None and cancel.is_set():return {"status":"cancelled","attempts":attempts}
    if search is not None and prepared is not None:
        search["prepared_complete"] = search["unique_executed"] == search["prepared_planned"]
    if not found:
        response={"status":"inconclusive" if inconclusive or any(x["status"]=="inconclusive" for x in guidance["probes"]) else "no_witness_found",
                "attempts":attempts,"generator":generator,"guidance":guidance,"scope":"Bounded tests only; correctness not proven.",
                "inconclusive_student_outcomes":dict(inconclusive)}
        if catalog_search and first_inconclusive is not None:
            response["detail"] = first_inconclusive
        if example is not None:
            ledger.enter("structure")
            ledger.check()
            if catalog_search:
                example = pair(example["case"], 128)
                if example["kind"] == "cancelled":
                    return {"status": "cancelled", "attempts": attempts}
                if example["kind"] != "match":
                    status = example["kind"] if example["kind"] in ("oracle_unavailable", "inconclusive") else "unstable"
                    return {**response, "status": status, "detail": example, "attempts": attempts}
            response["example_observation"]=observed_example(p,source,example)
        return response
    original=found
    ledger.partial={"witness":original,"original_case": original["case"],"replay_verified":False}
    ledger.enter("shrink")
    signature=failure_signature(original)
    budget=reduce_calls
    accepted=[]
    skipped_unavailable=0
    # Inputs this analysis already ran are not probed again. The search ran its inputs before
    # its first failure (they matched or were inconclusive); guided suggestions may include
    # inputs that also failed but were not chosen. Skipping them only forgoes a re-run; no
    # input becomes a witness without its own probe and replay.
    checked={digest(original["case"]),*seen}
    stop_reason="budget_exhausted" if not budget else "signature_unavailable" if signature is None else "no_smaller_candidate"
    # R7: the call budget is counted at the scale of the original witness. When the original
    # input is large (> LARGE_INPUT_BYTES), a probe of a small input (<= SMALL_INPUT_BYTES)
    # costs a quarter of a call and one of a medium input (<= LARGE_INPUT_BYTES) half a call,
    # and the stage stops after reduce_calls * PROBE_UNIT_SECONDS of wall time; otherwise every
    # probe costs one call, as before. Shrinking also stops before it would take the worker
    # calls or session time that replay needs.
    large_original=len(original["stdin"].encode("utf-8"))>LARGE_INPUT_BYTES
    units=4*reduce_calls;spent=0;probes=0;strategies=Counter();halt=None;unaffordable=0
    per_pair=2+("reference_alt" in p)
    reserve=per_pair*(7+(4 if spectrum else 0))+4
    shrink_deadline_ms=ledger.session_seconds*1000*SHRINK_SESSION_SHARE
    time_cap_ms=ledger.elapsed()+reduce_calls*PROBE_UNIT_SECONDS*1000 if large_original else float("inf")
    def reduction_snapshot(reason):
        return {"original_complexity": complexity(m, original["case"]),
                "reduced_complexity": complexity(m, found["case"]),
                "signature": signature, "budget": budget, "probes": probes,
                "accepted": accepted, "stop_reason": reason,
                "unavailable_reduction_probes": skipped_unavailable,
                "budget_spent": spent/4, "strategies": dict(strategies),
                "cost_model": {"unit": "one probe at the scale of the original witness",
                               "small_probe_cost": .25 if large_original else 1,
                               "medium_probe_cost": .5 if large_original else 1,
                               "time_budget_seconds": reduce_calls*PROBE_UNIT_SECONDS if large_original else None,
                               "small_input_bytes": SMALL_INPUT_BYTES, "large_input_bytes": LARGE_INPUT_BYTES},
                **({"new_witness": {"strategy": "small_generated", "relation": "independent_generated_input"},
                    "scope": "Smallest compatible witness observed within budget. A smaller input from the package generator, "
                             "not a transformation of the original, failed with the same signature and became a new witness; "
                             "later accepted transformations preserve that signature."}
                   if any(step.get("strategy") == "small_generated" for step in accepted) else
                   {"scope": "Smallest compatible witness observed within budget. Accepted transformations preserve the recorded failure signature."})}

    def attempt(c, strategy):
        """One reduction probe: accepted, rejected, skipped, unaffordable, stop or cancelled."""
        nonlocal spent, probes, found, skipped_unavailable, halt, unaffordable
        key = digest(c)
        if key in checked:
            return "skipped"
        if strategy == "smaller":
            stdin = serialize(m, c)
        else:
            # New strategies never reach a worker with an input that does not round-trip.
            try:
                stdin = serialize(m, c)
                if parse_stdin(m, stdin) != c:
                    return "skipped"
            except ValueError:
                return "skipped"
            validated_inputs.add(stdin)
        size = len(stdin.encode("utf-8"))
        cost = 4 if not large_original or size > LARGE_INPUT_BYTES else 2 if size > SMALL_INPUT_BYTES else 1
        if spent + cost > units:
            unaffordable += 1
            if units - spent < 1 or unaffordable >= 16:
                halt = "budget_exhausted"
                return "stop"
            return "unaffordable"
        if len(ledger.workers) + reserve + per_pair > ledger.max_executions:
            halt = "worker_calls_reserved_for_replay"
            return "stop"
        if ledger.elapsed() >= shrink_deadline_ms:
            halt = "session_time_reserved_for_replay"
            return "stop"
        if ledger.elapsed() >= time_cap_ms:
            halt = "time_budget_exhausted"
            return "stop"
        ledger.check()
        checked.add(key)
        spent += cost; probes += 1; unaffordable = 0; strategies[strategy] += 1
        candidate = pair(c)
        if candidate["kind"] == "cancelled":
            return "cancelled"
        if candidate["kind"] == "oracle_unavailable":
            # A failed optional probe cannot erase the original observed failure.
            # Do not accept it as a witness; the best remaining pair still needs replay.
            skipped_unavailable += 1
            return "rejected"
        if failure_signature(candidate) != signature:
            return "rejected"
        accepted.append({"case": c, "complexity": complexity(m, c), "stdin": candidate["stdin"], "strategy": strategy,
                         **({"relation": "independent_generated_input"} if strategy == "small_generated" else {})})
        found = candidate
        ledger.partial.update(witness=found, reduction=reduction_snapshot("replay_pending"))
        return "accepted"

    def greedy(candidates_of):
        """First-accept descent restarted from each accepted witness: None, stop or cancelled."""
        while True:
            improved = False
            for c, strategy in candidates_of(found["case"]):
                outcome = attempt(c, strategy)
                if outcome in ("stop", "cancelled"):
                    return outcome
                if outcome == "accepted":
                    improved = True
                    break
            if not improved:
                return None

    outcome = None
    if signature is not None and units:
        if catalog_search and case is None and len(found["stdin"].encode("utf-8")) > SMALL_INPUT_BYTES:
            # R7: right after a large failure, a few small generated inputs: cheap probes that
            # often give a small witness with the same failure signature.
            for c in small_cases(m, seed ^ 0x5EED, 3):
                outcome = attempt(c, "small_generated")
                if outcome in ("stop", "cancelled", "accepted"):
                    break
            if outcome not in ("stop", "cancelled"):
                outcome = None
        if outcome is None and len(original["stdin"].encode("utf-8")) > SMALL_INPUT_BYTES:
            # Big legal steps (delta debugging) for a large original, then the fine-grained
            # reducer. A small original goes to the fine reducer directly, as before.
            outcome = greedy(lambda c: ((x, "coarse") for x in coarse_candidates(m, c)))
        if outcome is None:
            # Unnamed graph vertices are dropped first at every size (a single probe); then smaller().
            def fine(c):
                for x in vertex_compactions(m, c):
                    yield x, "vertex_compaction"
                for x in smaller(m, c):
                    yield x, "smaller"
            outcome = greedy(fine)
    if outcome == "cancelled":
        ledger.partial["reduction"] = reduction_snapshot("cancelled")
        return {"status": "cancelled", "attempts": attempts}
    if signature is not None and units:
        stop_reason = halt or ("budget_exhausted" if spent >= units else "no_smaller_candidate")
    reduction = reduction_snapshot(stop_reason)
    def identity(x):
        student=x.get("student",{})
        return (x["kind"],x.get("reference",{}).get("stdout"),student.get("stdout"),student.get("detail"),student.get("failure_location"))

    def replay_case(expected,trace_limit,label):
        first=None
        for index in range(3):
            limit=trace_limit if index == 0 or not catalog_search else 0
            replayed=pair(expected["case"],limit)
            kind=replayed["kind"]
            # pair() already fell back to a plain run when a traced run exceeded the worker limit;
            # record that the trace was unavailable so the report says so.
            for role,key in (("reference","reference_trace"),("student","student_trace")):
                mark=(replayed.get(role) or {}).get(key)
                if mark:
                    reduction.setdefault("trace_unavailable_roles",{}).setdefault(role,mark.removeprefix("over_worker_limit_"))
                if mark and "trace_unavailable" not in reduction:
                    reduction["trace_unavailable"]={"role":role,"status":mark.removeprefix("over_worker_limit_")}
            # Instrumentation is optional evidence, not the authority for a verdict.
            # Only an unavailable trace may fall back; never mask an actual disagreement.
            if catalog_search and limit and (
                    (kind=="oracle_unavailable" and replayed.get("reference",{}).get("status") in ("timeout","infrastructure_error","output_limit")) or
                    (kind=="inconclusive" and replayed.get("student",{}).get("status") in ("timeout","infrastructure_error","output_limit"))):
                reduction["trace_unavailable"] = {"role": "reference" if kind=="oracle_unavailable" else "student",
                    "status": replayed.get("reference" if kind=="oracle_unavailable" else "student",{}).get("status")}
                reduction.setdefault("trace_unavailable_roles",{}).setdefault(reduction["trace_unavailable"]["role"],reduction["trace_unavailable"]["status"])
                replayed=pair(expected["case"],0)
                kind=replayed["kind"]
            if kind=="cancelled":
                return None,{"status":kind,"attempts":attempts}
            if kind=="oracle_unavailable":
                return None,{"status":kind,"detail":replayed,"attempts":attempts}
            if identity(replayed)!=identity(expected):
                return None,{"status":"unstable","attempts":attempts,"reduction":reduction,
                             "scope":label+" replay disagreed; no accusation."}
            if first is None:first=replayed
        return first,None

    ledger.enter("replay")
    reduction["reduced_replay_count"] = 0
    reduction["original_replay_count"] = 0
    reduction["original_replay_status"] = "pending" if accepted else "same_as_reduced"
    ledger.partial.update(witness=found, reduction=reduction)
    witness,failure=replay_case(found,128,"Best witness")
    if failure:return failure
    reduction["reduced_replay_count"]=3
    reduction["first_verified_ms"] = ledger.elapsed()
    seen.add(digest(witness["case"]))
    ledger.partial.update(witness=witness,replay_verified=True)
    if accepted:
        _, failure = replay_case(original, 0, "Original")
        if failure:
            if not catalog_search or failure["status"] != "unstable":
                return failure
            reduction["original_replay_status"] = failure["status"]
        else:
            reduction["original_replay_count"] = 3
            reduction["original_replay_status"] = "verified"
    student_events=witness["student"].get("events",[])
    reference_events=witness["reference"].get("events",[])
    ranking={"status":"disabled","ranked":[]}
    if spectrum:
        ledger.enter("spectrum")
        passing=[];additional_failing=[]
        if witness["student"].get("trace_status")=="complete":
            candidates=[c["case"] for c in p["controls"]]+list(generate(m,seed^12345,3))
            checked=set()
            for c in candidates:
                key=digest(c)
                if key==digest(witness["case"]) or key in checked:continue
                checked.add(key)
                extra=pair(c,128)
                if extra["kind"]=="cancelled":break
                if extra["kind"]=="oracle_unavailable":return {"status":"oracle_unavailable","attempts":attempts,"detail":extra}
                if extra["student"].get("trace_status")=="complete":
                    if extra["kind"]=="match":passing.append(extra["student"])
                    elif extra["kind"] in ("wrong_answer","exception"):additional_failing.append(extra["student"])
                if len(checked)>=4:break
        ranking=rank(witness["student"],passing,source=source,additional_failing=additional_failing)
    if cancel is not None and cancel.is_set():return {"status":"cancelled","attempts":attempts}
    ledger.enter("structure")
    student_graph=with_loops(attach_profile(observed_graph(student_events,source),witness["student"]),source,witness["student"]);reference_graph=with_loops(attach_profile(observed_graph(reference_events,p["reference"]),witness["reference"]),p["reference"],witness["reference"])
    student_graph["output_chain"]=output_chain(source,witness["student"],student_graph)
    reference_graph["output_chain"]=output_chain(p["reference"],witness["reference"],reference_graph)
    from .v4_branches import observed_branches
    student_graph["branches"]=observed_branches(source,witness["student"],cfg=student_graph["static_cfg"])
    reference_graph["branches"]=observed_branches(p["reference"],witness["reference"],cfg=reference_graph["static_cfg"])
    from .v4_localization import localize
    localization=localize(source,witness,student_graph,ranking)
    from .v4_trace_comparison import compare_traces
    localization["trace_comparison"] = compare_traces(source, p["reference"], witness["student"], witness["reference"])

    ledger.partial.update(student_graph=student_graph,reference_graph=reference_graph,evidence_localization=localization)
    if provider is not None:
        ledger.enter("diagnosis")
        ledger.check()
    diagnosis=diagnose_execution(p,source,witness,provider,ranking,cancel,localization=localization,reduction=reduction,branches=student_graph["branches"])
    if provider is not None and diagnosis["ai_status"]!="ok":ledger.close_stage("partial")
    hypotheses=[h for h in diagnosis["hypotheses"] if h["status"]=="hypothesis" and not h.get("conflicting_claims")];ai_status=diagnosis["ai_status"]
    if provider is not None and guided and not suggested and hypotheses and ai_status=="ok":
        extra=run_suggestions({"case":witness["case"],"expected":witness["reference"]["stdout"],"actual":witness["student"].get("stdout")},hypotheses)
        if extra and extra["kind"]=="oracle_unavailable":return {"status":"oracle_unavailable","attempts":attempts,"detail":extra,"guidance":guidance}
    if cancel is not None and cancel.is_set():return {"status":"cancelled","attempts":attempts}
    for stage in ("guided_search","guided_confirmation"):
        ledger.skip(stage,"not_needed")
    return {"status":"observed_mismatch","kind":witness["kind"],"package_sha256":digest(p),"original_case":original["case"],"original_witness":original,"reduction":reduction,"executions":executions,"witness":witness,
            "reference_source":p["reference"],"student_source":source,"replay_count":3,"attempts":attempts,"student_graph":student_graph,"reference_graph":reference_graph,
            **diagnosis,"evidence_localization":localization,"generator":generator,"guidance":guidance,"suspiciousness":ranking,"elapsed_ms":round((time.monotonic()-start)*1000,2),
            "scope":"Replay-stable observation relative to owner-reviewed reference; guest evidence not authenticated; no root-cause proof."}
