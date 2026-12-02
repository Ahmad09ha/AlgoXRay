"""DE-23: verified repair search behind hints (no Docker, no model)."""
import json
import subprocess
import sys

from algoxray import learning_repair as repair
from algoxray.learning_hints import tutor

SOURCE = 't=int(input())\nfor _ in range(t):\n    s=input()\n    if len(s)<10:\n        print(s)\n    else:\n        print(s[0]+str(len(s)-2)+s[-1])\n'
FIXED = SOURCE.replace("len(s)<10", "len(s)<=10")


def data(source=SOURCE):
    return {"status": "observed_mismatch", "student_source": source,
            "witness": {"stdin": "1\nabcdefghij\n", "student": {"status": "ok", "stdout": "a8j"},
                        "reference": {"status": "ok", "stdout": "abcdefghij"}, "judgment": {"status": "rejected"},
                        "trace": {"events": [
                            {"event_id": "e1", "kind": "line", "frame_id": "f", "line": 4, "locals": {"s": "abcdefghij"}},
                            {"event_id": "e2", "kind": "line", "frame_id": "f", "line": 7, "locals": {"s": "abcdefghij"}}]}}}


def local_run(source, stdin, **kwargs):
    done = subprocess.run([sys.executable, "-I", "-c", source], input=stdin, capture_output=True, text=True,
                          timeout=60, encoding="utf-8")
    return {"status": "ok" if done.returncode == 0 else "exception", "stdout": done.stdout}


def run_python(source, stdin):
    return local_run(source, stdin)["stdout"]


def probe_for(witness_stdin, expected):
    def probe(source):
        out = run_python(source, witness_stdin)
        accepted = out.split() == expected.split()
        return {"status": "no_witness_found" if accepted else "observed_mismatch",
                "witness": {"stdin": witness_stdin, "judgment": {"status": "accepted" if accepted else "rejected"}}}
    return probe


def changes(source):
    return {(c["family"], c["change"], c["line"]) for c in repair.repair_candidates(source)}


def test_edit_families_cover_common_single_mistakes():
    assert ("arithmetic_any", "BitXor_to_BitOr", 2) in changes("a,b=map(int,input().split())\nprint(a^b)\n")
    assert ("insert_operation", "insert_lower", 1) in changes("s=input().strip()\nprint(s.count('a'))\n")
    assert ("offset", "expression_plus_one", 3) in changes("from bisect import bisect_right\na=[1,2,3]\nprint(bisect_right(a,2))\n")
    assert ("call_swap", "bisect_right_to_bisect_left", 3) in changes("from bisect import bisect_right\na=[1,2,3]\nprint(bisect_right(a,2))\n")
    assert ("insert_operation", "expression_times_two", 2) in changes("n=int(input())\nd=max(n,3)\nprint(d)\n")
    assert ("boolean", "drop_operand_1", 2) in changes("a,b=map(int,input().split())\nprint(a>0 and b>0)\n")
    # no edit of the original program itself, and every candidate compiles
    for c in repair.repair_candidates(SOURCE):
        compile(c["source"], "c", "exec")
        assert c["line"] >= 1


def test_screen_program_reports_full_and_witness_only_passes():
    cases = [{"stdin": "1\nabcdefghij\n", "expected": "abcdefghij"},
             {"stdin": "1\nabcdefghijk\n", "expected": "a9k"}]
    overfit = SOURCE.replace("len(s)<10", "len(s)<12")  # fixes the witness, breaks the second case
    crash = "raise SystemExit(3)\n"
    loop = "while True:\n    pass\n"
    out = local_run(repair.SCREEN_SOURCE, repair.screen_request([crash, overfit, FIXED, loop], cases, seconds=3.0))
    data_ = repair.read_screen(out, 4)
    assert data_["pass"] == [2]
    assert data_["witness"] == [1, 2]


def test_read_screen_rejects_out_of_range_indices():
    good = {"status": "ok", "stdout": json.dumps({"v": 1, "done": 2, "pass": [1], "witness": [0, 1]})}
    assert repair.read_screen(good, 2)["witness"] == [0, 1]
    for bad in ({"v": 1, "done": 2, "pass": [2], "witness": []}, {"v": 1, "done": 2, "pass": [], "witness": [5]},
                {"v": 1, "done": 3, "pass": [], "witness": []}, {"v": 2, "done": 1, "pass": [], "witness": []}):
        assert repair.read_screen({"status": "ok", "stdout": json.dumps(bad)}, 2) is None
    assert repair.read_screen({"status": "timeout", "stdout": ""}, 2) is None


def test_isolated_screen_skips_a_stuck_candidate_and_continues():
    calls = []

    def fake(source, stdin, **kwargs):
        req = json.loads(stdin)
        calls.append(len(req["sources"]))
        if req["sources"][0] == "stuck":
            return {"status": "timeout", "stdout": ""}
        return {"status": "ok", "stdout": json.dumps({"v": 1, "done": len(req["sources"]),
                                                       "pass": [0], "witness": [0]})}
    result = repair.isolated_screen(run=fake, image="test")(["stuck", "a", "b"], [{"stdin": "", "expected": ""}])
    assert result == {"passed": [1], "witness": [1], "screened": 3, "calls": 2}


def test_search_verifies_the_fix_at_the_fault_line():
    d = data()
    screen = repair.isolated_screen(run=local_run, image="test")
    fix, report = repair.search(d, d["witness"]["trace"]["events"],
                                lambda c: "witness_passed" if run_python(c["source"], d["witness"]["stdin"]).split() == ["abcdefghij"]
                                else "witness_still_fails", screen)
    assert report["status"] == "verified" and fix["line"] == 4


def test_saved_tests_reject_an_overfit_and_only_locate_the_line():
    source = "s=input()\nif s=='abc':\n    print(1)\nelse:\n    print(0)\n"  # should print 1 for any s starting with 'a'
    d = data(source)
    d["witness"].update(stdin="abd\n", student={"status": "ok", "stdout": "0"}, reference={"status": "ok", "stdout": "1"})
    d["witness"]["trace"]["events"] = [{"event_id": "e1", "kind": "line", "frame_id": "f", "line": 2, "locals": {"s": "abd"}}]
    extra = [{"stdin": "xyz\n", "expected": "0"}, {"stdin": "aaa\n", "expected": "1"}]
    screen = repair.isolated_screen(run=local_run, image="test")
    fix, report = repair.search(d, d["witness"]["trace"]["events"], lambda c: "witness_passed", screen, extra_cases=extra)
    assert fix is None and report["status"] == "no_edit_passed_screen"
    assert report["located"]["line"] == 2 and report["witness_passed"] >= 1


def test_tutor_without_a_model_gives_verified_hints():
    d = data()
    screen = repair.isolated_screen(run=local_run, image="test")
    r = tutor(d, None, probe_for(d["witness"]["stdin"], "abcdefghij"), screen=screen)
    assert r["status"] == "ok" and r["recovery"]["selected_by"] == "verified_repair_search"
    levels = [h["level"] for h in r["learning_hints"]]
    assert levels[-2:] == [4, 5] and r["learning_hints"][-1]["authority"] == "witness_verified"
    assert r["learning_hints"][-1]["after"] == "if len(s) <= 10:"
    assert all(h.get("line", 4) == 4 for h in r["learning_hints"] if h["level"] >= 3)


def test_tutor_marks_a_located_line_as_candidate_only():
    source = "s=input()\nif s=='abc':\n    print(1)\nelse:\n    print(0)\n"
    d = data(source)
    d["witness"].update(stdin="abd\n", student={"status": "ok", "stdout": "0"}, reference={"status": "ok", "stdout": "1"})
    d["witness"]["trace"]["events"] = [{"event_id": "e1", "kind": "line", "frame_id": "f", "line": 2, "locals": {"s": "abd"}}]
    screen = repair.isolated_screen(run=local_run, image="test")
    r = tutor(d, None, probe_for("abd\n", "1"), screen=screen,
              extra_cases=[{"stdin": "xyz\n", "expected": "0"}, {"stdin": "aaa\n", "expected": "1"}])
    assert r["status"] != "ok", r
    assert r["located"]["line"] == 2, {k: v for k, v in r.items() if k != "learning_hints"}
    last = r["learning_hints"][-1]
    assert last["level"] == 3 and last["line"] == 2 and last["authority"] == "candidate"
    assert not any(h["authority"] == "witness_verified" for h in r["learning_hints"])


def test_saved_cases_stay_on_the_server_and_are_bounded():
    repair._PRIVATE_CASES.clear()
    for i in range(40):
        repair.remember_cases("a" + str(i), [{"stdin": str(i), "expected": str(i)}])
    assert len(repair._PRIVATE_CASES) == 32 and repair.cases_for("a0") == [] and repair.cases_for("a39")
    artifact = {"tests": [{"stdin": "x" * 5000, "expected": "1"}, {"stdin": "22", "expected": "2"}, {"stdin": "1", "expected": "3"}]}
    assert repair.prepared_cases(artifact) == [{"stdin": "1", "expected": "3"}, {"stdin": "22", "expected": "2"}]


def test_no_expected_output_means_no_search():
    d = data()
    d["witness"]["judgment"]["reference_output_is_example"] = True
    fix, report = repair.search(d, [], lambda c: "witness_passed", lambda s, c: {"passed": [0], "screened": 1, "calls": 1})
    assert fix is None and report["status"] == "no_expected_output"


def test_sort_order_edits():
    assert ("call_swap", "toggle_reverse", 1) in changes("a=sorted(map(int,input().split()))\nprint(a[0])\n")
    assert ("insert_operation", "insert_sorted", 1) in changes("a=input().strip().split('+')\nprint('+'.join(a))\n")


def test_best_supported_line_is_verified_first():
    tried = []

    def probe(c):
        tried.append(c["line"])
        return "witness_passed"
    source = "a=int(input())\nb=a+1\nprint(b)\n"
    d = data(source)
    d["witness"].update(stdin="1\n", student={"status": "ok", "stdout": "2"}, reference={"status": "ok", "stdout": "3"})
    cands = repair.rank(repair.repair_candidates(source), [])
    on_two = [i for i, c in enumerate(cands) if c["line"] == 2][:3]
    on_three = [i for i, c in enumerate(cands) if c["line"] == 3][:1]
    fix, report = repair.search(d, [], probe, lambda s, c: {"passed": on_three + on_two, "witness": [], "screened": len(s), "calls": 1})
    assert fix["line"] == 2 and tried == [2]
