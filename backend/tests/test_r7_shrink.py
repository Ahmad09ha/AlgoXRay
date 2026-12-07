"""R7: large failures end with a small, traceable witness. All workers are test doubles."""
import json
import random
from pathlib import Path

import pytest

from algoxray import v4_engine
from algoxray.learning_hints import evidence
from algoxray.v4_contracts import complexity, parse_stdin, serialize, validate_case
from algoxray.v4_engine import analyze_package
from algoxray.v4_run_report import sha
from algoxray.v4_shrinking import (SMALL_INPUT_BYTES, LARGE_INPUT_BYTES, coarse_candidates, small_cases,
                                   vertex_compactions)

ROOT = Path(__file__).resolve().parents[2]

GRAPH = {"schema_version": 2, "id": "rumor_like", "title": "Cheapest per component",
         "statement": "Sum over connected components of the cheapest cost.",
         "fields": [{"name": "n", "kind": "int", "min": 1, "max": 50000},
                    {"name": "m", "kind": "int", "min": 0, "max": 50000},
                    {"name": "c", "kind": "ints", "min": 0, "max": 1000000000, "length_from": "n"},
                    {"name": "edges", "kind": "edges", "min": 1, "max": 50000, "vertices_from": "n",
                     "count_from": "m", "simple": True}],
         "lines": [["n", "m"], ["c"], ["edges"]], "output": "tokens"}

GOOD = "import sys\nprint(0)\n"
BAD = ("import sys\nd = sys.stdin.read().split()\nn, m = int(d[0]), int(d[1])\n"
       "parent = list(range(n + 1))\nprint(n)\n")


def package(**extra):
    controls = [{"case": {"n": 1, "m": 0, "c": [5], "edges": []}, "expected": "5"},
                {"case": {"n": 2, "m": 1, "c": [3, 4], "edges": [[1, 2]]}, "expected": "3"}]
    return {"manifest": GRAPH, "reference": GOOD, "controls": controls, **extra}


def answer(stdin, buggy):
    """Union-find; the buggy variant links the first endpoint itself, not its root."""
    d = stdin.split()
    n, m = int(d[0]), int(d[1])
    cost = [0] + [int(x) for x in d[2:2 + n]]
    parent = list(range(n + 1))

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x
    i = 2 + n
    for _ in range(m):
        a, b = int(d[i]), int(d[i + 1])
        i += 2
        if buggy:
            parent[a] = find(b)
        else:
            parent[find(a)] = find(b)
    best = {}
    for v in range(1, n + 1):
        r = find(v)
        best[r] = min(best.get(r, cost[v]), cost[v])
    return str(sum(best.values()))


def worker(log, *, traced_timeout_above=None):
    def run(source, stdin, trace_limit=0, **kwargs):
        parse_stdin(GRAPH, stdin)  # only legal inputs ever reach a worker
        log.append((source, len(stdin.encode()), trace_limit))
        if traced_timeout_above is not None and trace_limit and len(stdin) > traced_timeout_above:
            event = {"event_id": "E1", "frame_id": "F1", "parent_frame_id": None, "line": 2, "kind": "line",
                     "function": "<module>", "snapshot_timing": "before_line", "locals": {}}
            return {"status": "timeout", "stdout": "", "events": [event]}
        return {"status": "ok", "stdout": answer(stdin, source == BAD), "events": [],
                "trace_status": "complete" if trace_limit else "disabled"}
    return run


def big_case(n=20000, m=20000, seed=7):
    rng = random.Random(seed)
    edges, used = [], set()
    while len(edges) < m:
        u, v = rng.randint(1, n), rng.randint(1, n)
        if u != v and (min(u, v), max(u, v)) not in used:
            used.add((min(u, v), max(u, v)))
            edges.append([u, v])
    return {"n": n, "m": m, "c": [rng.randint(1, 10 ** 9) for _ in range(n)], "edges": edges}


def test_coarse_candidates_are_legal_smaller_and_compact_first():
    case = big_case(3000, 1000)
    original = complexity(GRAPH, case)
    named = {x for row in case["edges"] for x in row}
    produced = list(coarse_candidates(GRAPH, case))
    assert produced and produced[0]["n"] == len(named)
    for candidate in produced:
        assert complexity(GRAPH, candidate) < original
        assert parse_stdin(GRAPH, serialize(GRAPH, candidate)) == candidate


def test_vertex_compaction_renumbers_named_vertices_and_their_values():
    case = {"n": 6, "m": 2, "c": [10, 20, 30, 40, 50, 60], "edges": [[1, 5], [1, 6]]}
    first = next(vertex_compactions(GRAPH, case))
    assert first == {"n": 3, "m": 2, "c": [10, 50, 60], "edges": [[1, 2], [1, 3]]}
    validate_case(GRAPH, first)


def test_small_cases_are_small_and_legal():
    rows = small_cases(GRAPH, 2026, 3)
    assert len(rows) == 3
    for row in rows:
        stdin = serialize(GRAPH, row)
        assert len(stdin.encode()) <= SMALL_INPUT_BYTES and parse_stdin(GRAPH, stdin) == row


def test_large_failure_shrinks_to_small_witness_within_budget():
    log = []
    case = big_case()
    assert len(serialize(GRAPH, case).encode()) > LARGE_INPUT_BYTES
    result = analyze_package(package(), BAD, case=case, reduce_calls=16, run=worker(log))
    assert result["status"] == "observed_mismatch" and result["kind"] == "wrong_answer"
    reduction = result["reduction"]
    assert reduction["budget_spent"] <= 16 and reduction["strategies"].get("coarse", 0) > 0
    assert len(result["witness"]["stdin"].encode()) <= SMALL_INPUT_BYTES
    assert result["witness"]["case"]["n"] <= 8
    assert reduction["reduced_replay_count"] == reduction["original_replay_count"] == 3
    assert all(serialize(GRAPH, step["case"]) == step["stdin"] for step in reduction["accepted"])
    # Large probes cost a call each, so the budget allowed more probes than calls only once inputs got small.
    assert reduction["probes"] > 16


def test_small_original_keeps_one_call_per_probe():
    log = []
    case = {"n": 8, "m": 6, "c": [5, 1, 7, 2, 9, 3, 4, 8],
            "edges": [[1, 2], [2, 3], [3, 4], [5, 6], [6, 7], [1, 8]]}
    result = analyze_package(package(), BAD, case=case, reduce_calls=3, run=worker(log))
    assert result["status"] == "observed_mismatch"
    reduction = result["reduction"]
    assert reduction["probes"] == 3 and reduction["budget_spent"] == 3
    assert reduction["stop_reason"] == "budget_exhausted"
    assert reduction["cost_model"]["small_probe_cost"] == 1


def test_large_original_shrinking_is_time_capped(monkeypatch):
    # Cheap-by-size probes still pay worker start-up: the stage has a wall-time budget too.
    monkeypatch.setattr(v4_engine, "PROBE_UNIT_SECONDS", 1e-9)
    result = analyze_package(package(), BAD, case=big_case(), reduce_calls=16, run=worker([]))
    reduction = result["reduction"]
    assert result["status"] == "observed_mismatch" and reduction["probes"] == 0
    assert reduction["stop_reason"] == "time_budget_exhausted"
    # A small original keeps the call budget alone.
    small = analyze_package(package(), BAD, case=big_case(40, 30), reduce_calls=3, run=worker([]))
    assert small["reduction"]["probes"] == 3 and small["reduction"]["stop_reason"] == "budget_exhausted"


def test_small_generated_inputs_follow_a_large_first_failure():
    log = []
    p = package(test_plan={"version": 1, "patterns": {}})
    result = analyze_package(p, BAD, generator="catalog", count=2, reduce_calls=16, run=worker(log))
    assert result["status"] == "observed_mismatch"
    assert result["search"]["selected_case_origin"]["level"] == "maximum"
    accepted = result["reduction"]["accepted"]
    assert accepted and accepted[0]["strategy"] == "small_generated"
    # Labelled as a new, independent witness, not as a shrink of the original.
    assert accepted[0]["relation"] == "independent_generated_input"
    assert result["reduction"]["new_witness"]["relation"] == "independent_generated_input"
    assert "not a transformation of the original" in result["reduction"]["scope"]
    assert len(result["witness"]["stdin"].encode()) <= SMALL_INPUT_BYTES
    # The large original is still replayed as observed.
    assert result["reduction"]["original_replay_status"] == "verified"


def test_correct_solution_is_never_turned_into_a_witness():
    log = []
    p = package(test_plan={"version": 1, "patterns": {}})
    result = analyze_package(p, GOOD, generator="catalog", count=6, reduce_calls=16, run=worker(log))
    assert result["status"] == "no_witness_found"
    assert "reduction" not in result


def test_example_for_a_passing_solution_is_a_real_drawable_case():
    # Tests run smallest first; the example shown must not be the trivial first one but the
    # largest passing input that is still drawable (or a published sample).
    log = []
    p = package(test_plan={"version": 1, "patterns": {}})
    result = analyze_package(p, GOOD, generator="catalog", count=6, reduce_calls=16, capture_example=True, run=worker(log))
    assert result["status"] == "no_witness_found"
    shown = len(result["example_observation"]["witness"]["stdin"].encode())
    executed = sorted({size for source, size, limit in log if source == GOOD and size <= v4_engine.EXAMPLE_MAX_BYTES})
    assert shown <= v4_engine.EXAMPLE_MAX_BYTES
    assert len(executed) > 1 and shown == executed[-1] and shown > executed[0], (shown, executed)


def test_traced_prefix_kept_when_traced_run_exceeds_worker_limit():
    log = []
    case = big_case(3000, 3000)
    result = analyze_package(package(), BAD, case=case, reduce_calls=0, run=worker(log, traced_timeout_above=1000))
    assert result["status"] == "observed_mismatch"
    student = result["witness"]["student"]
    assert student["status"] == "ok" and len(student["events"]) == 1
    assert student["trace_status"] == "truncated" and student["student_trace"] == "over_worker_limit_timeout"
    assert result["reduction"]["trace_unavailable"]["status"] == "timeout"
    # Both traced runs exceeded the limit; the first mark alone would name only the reference.
    assert result["reduction"]["trace_unavailable_roles"] == {"reference": "timeout", "student": "timeout"}
    # The verdict comes from the plain run: the traced timeout is never the witness.
    assert result["witness"]["kind"] == "wrong_answer"


def test_shrinking_keeps_worker_calls_for_replay():
    log = []
    case = big_case(40, 30)
    result = analyze_package(package(), BAD, case=case, reduce_calls=16, run=worker(log), max_worker_calls=24)
    assert result["status"] == "observed_mismatch"
    assert result["reduction"]["stop_reason"] == "worker_calls_reserved_for_replay"
    assert result["reduction"]["probes"] == 2
    assert result["run_report"]["physical_executions"] <= 24


def test_shrinking_keeps_session_time_for_replay(monkeypatch):
    monkeypatch.setattr(v4_engine, "SHRINK_SESSION_SHARE", 0)
    result = analyze_package(package(), BAD, case=big_case(40, 30), reduce_calls=16, run=worker([]))
    assert result["status"] == "observed_mismatch"
    assert result["reduction"]["stop_reason"] == "session_time_reserved_for_replay"
    assert result["reduction"]["probes"] == 0


@pytest.fixture
def watermelon():
    return json.loads((ROOT / "fixtures/v4_catalog/cf4a.json").read_text(encoding="utf-8"))


def test_prepared_suite_runs_smallest_saved_inputs_first(watermelon, monkeypatch):
    from test_v4_preparation_integration import IMAGE, Planner, limits, worker_for
    from algoxray.v4_preparation import prepare
    monkeypatch.setenv("ALGOXRAY_V4_IMAGE", IMAGE)
    run, calls = worker_for(watermelon)
    artifact = prepare(watermelon, limits=limits(), run=run, image=IMAGE, provider=Planner())
    sizes = {sha(r["stdin"]): len(r["stdin"]) for r in artifact["tests"]}
    correct = analyze_package(watermelon, "independent-correct", generator="catalog", prepared=artifact,
                              run=run, reduce_calls=0, count=1, capture_example=False)
    assert correct["status"] == "no_witness_found" and correct["search"]["prepared_complete"]
    order = [sizes[t["input_sha256"]] for t in correct["search"]["tests"]]
    assert order == sorted(order) and correct["search"]["prepared_order"] == "ascending_input_size"
    wrong = analyze_package(watermelon, "always-wrong", generator="catalog", prepared=artifact,
                            run=run, reduce_calls=0, count=1, capture_example=False)
    assert wrong["status"] == "observed_mismatch"
    assert sizes[wrong["search"]["tests"][0]["input_sha256"]] == min(sizes.values())


def report(student, case, reduction=None, events=(), policy="tokens", expected="83088000000000\n", trace_status=None):
    return {"status": "observed_mismatch", "student_source": "x = int(input())\ny = [0][x]\nprint(y)\n",
            "witness": {"case": case, "stdin": "", "kind": "wrong_answer", "student": student,
                        "reference": {"status": "ok", "stdout": expected},
                        "judgment": {"status": "rejected", "policy": policy},
                        "trace": {"events": list(events), **({"trace_status": trace_status} if trace_status else {})}},
            "reduction": reduction or {}}


def test_hints_without_trace_are_structural_not_one_generic_line():
    data = report({"status": "ok", "stdout": "83089000000000\n"}, {"n": 83333, "m": 245, "c": [1], "edges": []},
                  {"trace_unavailable": {"role": "student", "status": "timeout"}})
    hints, events = evidence(data)
    assert not events and [h["level"] for h in hints] == [1, 2, 3]
    assert "1000000000" in hints[1]["text"] and "n = 83333" in hints[2]["text"] and "m = 245" in hints[2]["text"]
    assert "تشغيل برنامجك" in hints[2]["text"] and "تجاوز حد الوقت" in hints[2]["text"]


@pytest.mark.parametrize("policy,actual,expected", [
    ("unordered_tokens", "1 2 3\n", "2 1 5\n"),
    ("float_tokens", "0.5000000 2.0\n", "0.5 3.0\n"),
    ("unordered_tokens", "7\n", "8\n"),
    (None, "7\n", "8\n"),
])
def test_positional_output_hints_only_for_token_by_token_policies(policy, actual, expected):
    hints, _ = evidence(report({"status": "ok", "stdout": actual}, {"n": 3}, policy=policy, expected=expected))
    assert [h["level"] for h in hints] == [1, 3]


def test_output_count_difference_holds_for_every_token_policy():
    hints, _ = evidence(report({"status": "ok", "stdout": "1 2\n"}, {"n": 3}, policy="unordered_tokens", expected="1 2 3\n"))
    assert [h["level"] for h in hints] == [1, 2, 3] and "3" in hints[1]["text"] and "2" in hints[1]["text"]


def test_no_trace_note_names_the_recorded_role_and_status():
    data = report({"status": "ok", "stdout": "5\n"}, {"n": 3}, expected="6\n",
                  reduction={"trace_unavailable": {"role": "reference", "status": "output_limit"},
                             "trace_unavailable_roles": {"reference": "output_limit", "student": "infrastructure_error"}})
    text = evidence(data)[0][2]["text"]
    assert "تشغيل الحل المرجعي" in text and "تجاوز حد الخرج" in text and "تشغيل برنامجك" in text
    assert "حد الوقت" not in text


def test_repeated_input_lists_its_case_count_once():
    data = report({"status": "ok", "stdout": "5\n"}, {"t": 2, "cases": [{"n": 1}, {"n": 2}]}, expected="6\n")
    text = evidence(data)[0][2]["text"]
    assert text.count("t = 2") == 1


def test_cut_trace_last_line_is_not_offered_as_a_candidate():
    events = [{"event_id": "E1", "frame_id": "F1", "line": 1, "kind": "line", "locals": {}},
              {"event_id": "E2", "frame_id": "F1", "line": 2, "kind": "line", "locals": {"x": 3}}]
    cut, _ = evidence(report({"status": "ok", "stdout": "5\n"}, {"n": 3}, events=events, expected="6\n",
                             trace_status="truncated"))
    assert cut[-1]["authority"] == "observed" and "التتبع جزئي" in cut[-1]["text"]
    full, _ = evidence(report({"status": "ok", "stdout": "5\n"}, {"n": 3}, events=events, expected="6\n",
                              trace_status="complete"))
    assert full[-1]["authority"] == "candidate"


def test_exception_hint_points_at_recorded_failure_line():
    data = report({"status": "exception", "detail": "IndexError", "failure_location": {"line": 2, "function": "<module>"}},
                  {"n": 5})
    hints, _ = evidence(data)
    assert [h["level"] for h in hints] == [1, 2, 3]
    assert hints[1]["line"] == 2 and "IndexError" in hints[1]["text"]
