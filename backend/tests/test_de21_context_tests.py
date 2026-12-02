"""DE-21: context-aware test selection (statement answers, dense values, reference steps)."""
import contextlib
import io
import json

import pytest

from algoxray import v4_context_tests as ctx
from algoxray.v4_contracts import parse_stdin, serialize
from algoxray.v4_preparation import PreparationLimits, prepare, validate_artifact
from algoxray.v4_run_report import sha

IMAGE = "sha256:" + "c" * 64

STATEMENT = """A. First Even
Input
The first line contains n (1 <= n <= 10). The second line contains n integers a_i (1 <= a_i <= 9).
Output
Print the position of the first even number. If there is no even number, print -1.
Examples
Input
3
1 4 6
Output
2
"""

REFERENCE = """n = int(input())
a = list(map(int, input().split()))
ans = -1
for i, x in enumerate(a):
    if x % 2 == 0:
        ans = i + 1
        break
print(ans)
"""

MANIFEST = {"id": "de21_first_even", "title": "First Even", "statement": STATEMENT, "schema_version": 2,
            "fields": [{"name": "n", "kind": "int", "min": 1, "max": 10},
                       {"name": "a", "kind": "ints", "min": 1, "max": 9, "length_from": "n"}],
            "lines": [["n"], ["a"]], "output": "tokens"}


ADJ_STATEMENT = """B. Neighbours
Input
The first line contains n (1 <= n <= 10). The second line contains n integers a_i (1 <= a_i <= 10^6).
Output
Print "YES" if two of the values differ by exactly one, otherwise print "NO".
Examples
Input
3
5 1 9
Output
NO
"""

ADJ_REFERENCE = """n = int(input())
a = list(map(int, input().split()))
s = set(a)
ok = False
for x in a:
    if x + 1 in s:
        ok = True
print("YES" if ok else "NO")
"""


def package():
    manifest = {"id": "de21_neighbours", "title": "Neighbours", "statement": ADJ_STATEMENT, "schema_version": 2,
                "fields": [{"name": "n", "kind": "int", "min": 1, "max": 10},
                           {"name": "a", "kind": "ints", "min": 1, "max": 1000000, "length_from": "n"}],
                "lines": [["n"], ["a"]], "output": "tokens"}
    return {"manifest": manifest, "reference": ADJ_REFERENCE,
            "controls": [{"case": {"n": 3, "a": [5, 1, 9]}, "expected": "NO", "origin": "published"}],
            "catalog": {"version": 1, "url": "https://example.invalid/de21", "reference_language": "python",
                        "reference_origin": "Test reference written for DE-21", "trust_basis": "development_reference",
                        "visualization": "execution"},
            "test_plan": {"version": 1, "patterns": {}}}


def run_local(source, stdin, **kwargs):
    """A test double for the isolated worker: runs trusted test sources in-process."""
    out = io.StringIO()
    status = "ok"
    saved = __import__("sys").stdin
    try:
        __import__("sys").stdin = io.StringIO(stdin)
        with contextlib.redirect_stdout(out):
            exec(compile(source, "submission.py", "exec"), {"__name__": "__main__"})
    except SystemExit:
        pass
    except Exception:
        status = "exception"
    finally:
        __import__("sys").stdin = saved
    return {"status": status, "stdout": out.getvalue(), "events": [], "source_sha256": sha(source),
            "input_sha256": sha(stdin), "image_id": kwargs.get("image", IMAGE), "cleanup_confirmed": True}


def test_statement_answers_come_from_the_output_section_only():
    text = "X\nInput\nThe answer to YES is in quotes \"NO\" here.\nOutput\nPrint \"YES\" if it is possible, otherwise print NO.\nExamples\n"
    assert ctx.statement_literals(text) == ["YES", "NO"]
    assert ctx.statement_literals(STATEMENT) == ["-1"]
    assert ctx.statement_literals("Output\nPrint 0 if the array is empty.\n") == ["0"]
    assert ctx.statement_literals("Output\nPrint the GCD of all values.\n") == []


def test_dense_candidates_are_legal_and_include_equal_or_adjacent_values():
    found = ctx.candidate_cases(MANIFEST, ctx.candidate_seed(2026))
    assert found and len(found) <= ctx.MAX_CANDIDATES
    for item in found:
        assert parse_stdin(MANIFEST, item["stdin"]) == item["case"] and serialize(MANIFEST, item["case"]) == item["stdin"]
    dense = [c["case"]["a"] for c in found if c["kind"] in ("dense", "small_dense") and len(c["case"]["a"]) >= 2]
    assert any(max(a) - min(a) <= 1 for a in dense)
    assert {c["kind"] for c in found} >= {"dense", "small_dense", "small", "level"}


def test_narrowing_never_widens_a_bound_and_keeps_constraints():
    import random
    m = {**MANIFEST, "constraints": [{"le": [{"ref": "n"}, 10]}], "repeat": {"min": 1, "max": 100}}
    for seed in range(30):
        narrow = ctx._narrow(m, ("dense", "small", "small_dense")[seed % 3], random.Random(seed))
        for old, new in zip(m["fields"], narrow["fields"]):
            assert old["min"] <= new["min"] <= new["max"] <= old["max"]
        assert narrow["constraints"] == m["constraints"] and narrow["repeat"]["max"] <= 4


def probe_locally(inputs):
    stdin = ctx.probe_request(REFERENCE, inputs, 2.0)
    return run_local(ctx.PROBE_SOURCE, stdin)


def test_probe_reports_steps_and_answers_and_choose_prefers_the_special_answer():
    known = ["3\n1 4 6\n"]
    offered = ["2\n2 2\n", "3\n1 3 5\n", "4\n1 1 1 2\n"]
    result = probe_locally(known + offered)
    observed = ctx.read_probe(result, 4)
    assert observed and all(o["status"] == "ok" for o in observed)
    assert observed[1]["lines"] == ["1"] and observed[2]["lines"] == ["-1"]
    pool = [{"stdin": text, "case": None, "kind": "dense", "probe": o} for text, o in zip(offered, observed[1:])]
    picks, report = ctx.choose(REFERENCE, ["-1"], observed[:1], pool, 2)
    assert picks[0]["stdin"] == "3\n1 3 5\n" and picks[0]["reason"] == "special_answer"
    assert report["answers_reached_before"] == [] and report["answers_reached"] == ["-1"]
    assert report["steps_after"] > report["steps_before"]
    loop = next(r for r in report["branches"]["lines"] if r["kind"] == "for")
    assert loop["both_ways"]


def test_unreachable_statement_answer_is_reported_not_hidden():
    observed = ctx.read_probe(probe_locally(["3\n1 4 6\n", "1\n2\n"]), 2)
    pool = [{"stdin": "1\n2\n", "case": None, "kind": "small", "probe": observed[1]}]
    picks, report = ctx.choose(REFERENCE, ["-1", "IMPOSSIBLE"], observed[:1], pool, 4)
    assert report["answers_unreached"] == ["-1", "IMPOSSIBLE"]


@pytest.mark.parametrize("stdout", [
    "not json",
    json.dumps({"v": 2, "done": 0, "arcs": [], "runs": []}),
    json.dumps({"v": 1, "done": 2, "arcs": [], "runs": [{"s": "ok", "m": "", "h": "x", "l": []}]}),
    json.dumps({"v": 1, "done": 1, "arcs": [[1, 2]], "runs": [{"s": "ok", "m": "6", "h": "x", "l": []}]}),
    json.dumps({"v": 1, "done": 1, "arcs": [[1, "2"]], "runs": [{"s": "ok", "m": "1", "h": "x", "l": []}]}),
    json.dumps({"v": 1, "done": 1, "arcs": [], "runs": [{"s": "accepted", "m": "", "h": "x", "l": []}]}),
])
def test_malformed_probe_observations_are_unavailable(stdout):
    assert ctx.read_probe({"status": "ok", "stdout": stdout}, 3) is None
    assert ctx.read_probe({"status": "timeout", "stdout": "{}"}, 3) is None


def test_preparation_adds_context_picks_through_the_oracle_and_reaches_the_special_answer():
    pkg = package()
    limits = PreparationLimits(wall_seconds=120, worker_calls=200, cases=14, mutants=3, model_steps=1)
    artifact = prepare(pkg, limits=limits, image=IMAGE, run=run_local, policy="fixed")
    info = artifact["quality"]["context_selection"]
    assert info["status"] == "completed", info
    # Boundary levels give constant or far-apart values: the answer YES is never seen.
    assert info["statement_answers"] == ["YES", "NO"]
    assert "YES" not in info["answers_reached_before"] and "YES" in info["answers_reached"]
    picked = [r for r in artifact["tests"] if r["strategy"].startswith("context_")]
    assert picked and len(picked) <= ctx.CONTEXT_PICKS
    assert picked[0]["strategy"] == "context_special_answer" and picked[0]["expected"].strip() == "YES"
    assert all(r["reference_repetitions"] == 2 for r in picked)
    assert info["branches"]["both_ways"] > info["branches_before"]["both_ways"]
    assert {p["outcome"] for p in info["picks"]} == {"accepted"}
    validate_artifact(pkg, artifact, IMAGE)
    allowed = {sha(ADJ_REFERENCE), sha(ctx.PROBE_SOURCE), *(m["id"] for m in artifact["mutants"])}
    assert all(w["source_sha256"] in allowed for w in artifact["workers"])
    assert sum(w["source_sha256"] == sha(ctx.PROBE_SOURCE) for w in artifact["workers"]) == 1


def test_preparation_continues_when_the_probe_is_unavailable():
    pkg = package()
    def broken_probe(source, stdin, **kwargs):
        if source == ctx.PROBE_SOURCE:
            return {**run_local(source, "", **kwargs), "status": "exception", "stdout": ""}
        return run_local(source, stdin, **kwargs)
    limits = PreparationLimits(wall_seconds=120, worker_calls=200, cases=14, mutants=3, model_steps=1)
    artifact = prepare(pkg, limits=limits, image=IMAGE, run=broken_probe, policy="fixed")
    assert artifact["status"] == "completed"
    assert artifact["quality"]["context_selection"]["status"] == "probe_unavailable"
    assert not any(r["strategy"].startswith("context_") for r in artifact["tests"])


def test_no_slots_means_no_probe_call():
    pkg = package()
    limits = PreparationLimits(wall_seconds=120, worker_calls=200, cases=7, mutants=3, model_steps=1)
    artifact = prepare(pkg, limits=limits, image=IMAGE, run=run_local, policy="fixed")
    assert artifact["quality"]["context_selection"]["status"] in ("no_case_slots", "no_worker_capacity")
    assert not any(w["source_sha256"] == sha(ctx.PROBE_SOURCE) for w in artifact["workers"])
