"""Bounded weighted coverage selection from reproduced observations only."""
import math


def select_suite(rows, mutants, observations, relations, levels, *, manifest=None, coverage_definition=None):
    order = [row["id"] for row in rows]
    known = set(order)
    confirmed = {m["id"] for m in mutants if m["status"] == "KILLED_WRONG_ANSWER"}
    coverage = {key: set() for key in order}
    pairs = set()
    for obs in observations:
        test, mutant = obs["test_id"], obs["mutant_id"]
        if test not in known:
            raise ValueError("Unknown test in matrix")
        if obs["outcome"] == "match" or (obs["outcome"] == "wrong_answer" and obs.get("reproduced") is True):
            pairs.add((test, mutant))
        if mutant in confirmed and obs["outcome"] == "wrong_answer" and obs.get("reproduced") is True:
            coverage[test].add(mutant)
    # Preserve reviewed controls, all observed levels and paired relation inputs.
    core = {r["id"] for r in rows if r["mandatory"]}
    if manifest is not None:
        from .v4_preparation_quality import row_levels
        # A saved suite is re-derived with the extent rule it was selected under.
        actual={r["id"]:(row_levels(manifest,r,coverage_definition) if coverage_definition else row_levels(manifest,r)) for r in rows}
    else:actual={r["id"]:{r["level"]} for r in rows}
    for level in levels:
        first = next((r["id"] for r in rows if level in actual[r["id"]]), None)
        if first:
            core.add(first)
    core.update(test for rel in relations for test in (rel["source_test"], rel["followup_test"]))
    core.update(rel["addend_test"] for rel in relations if "addend_test" in rel)
    if not core <= known:
        raise ValueError("Unknown mandatory relation input")
    cost = {r["id"]: 1 + math.log2(1 + len(r["stdin"].encode("utf-8")) / 64) for r in rows}
    covered = set().union(*(coverage[k] for k in core))
    missing = confirmed - covered
    while missing:
        options = [k for k in order if k not in core and coverage[k] & missing]
        if not options:
            raise ValueError("Confirmed mutant has no reproduced matrix evidence")
        best = max(options, key=lambda k: (len(coverage[k] & missing) / cost[k], -cost[k], -order.index(k)))
        core.add(best)
        missing -= coverage[best]
    # Preserve original ordering for reproducibility. Execute core first in
    # the student search, then extended remainder; never silently drop tests.
    selected = [key for key in order if key in core]
    total_pairs = len(rows) * len(mutants)
    return {"policy": "weighted_observed_set_cover_v1", "core": selected,
            "extended": order, "confirmed_mutants": len(confirmed),
            "covered_confirmed_mutants": len(confirmed),
            "resolved_pairs": len(pairs), "possible_pairs": total_pairs,
            "unknown_pairs": total_pairs - len(pairs),
            "core_input_bytes": sum(len(r["stdin"].encode("utf-8")) for r in rows if r["id"] in core),
            "extended_input_bytes": sum(len(r["stdin"].encode("utf-8")) for r in rows),
            "cost_basis": "input byte proxy, not measured student runtime",
            "scope": "Known reproduced mutant coverage only; held-out effectiveness not established."}
