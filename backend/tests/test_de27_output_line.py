"""DE-27: a print line only shows a value; hints point at the line that computed it."""
import subprocess
import sys

from algoxray import learning_repair as repair
from algoxray.learning_hints import candidate_pool, evidence, tutor

SUM = "n=int(input())\ns=0\nfor i in range(1,n):\n    s+=i\nprint(s)\n"  # should sum 1..n
DOUBLE = "n=int(input())\nans=n*2\nprint(ans)\n"


def local_run(source, stdin, **kwargs):
    done = subprocess.run([sys.executable, "-I", "-c", source], input=stdin, capture_output=True, text=True,
                          timeout=60, encoding="utf-8")
    return {"status": "ok" if done.returncode == 0 else "exception", "stdout": done.stdout}


def events_for(*lines):
    return [{"event_id": "e%d" % i, "kind": "line", "frame_id": "f", "line": line, "locals": {"n": 3}}
            for i, line in enumerate(lines)]


def data(source, stdin, actual, expected, events):
    return {"status": "observed_mismatch", "student_source": source,
            "witness": {"stdin": stdin, "student": {"status": "ok", "stdout": actual},
                        "reference": {"status": "ok", "stdout": expected}, "judgment": {"status": "rejected"},
                        "trace": {"events": events}}}


def test_output_lines_tell_a_pure_print_from_one_that_computes():
    assert repair.output_lines(SUM) == {5: True}
    assert repair.output_lines("a,b=1,2\nprint(a+b)\nprint(' '.join(map(str,[a,b])))\n") == {2: False, 3: True}
    assert repair.output_lines("import sys\nx=1\nsys.stdout.write(str(x))\n") == {3: True}
    # A call that computes (isqrt, len, max ...) makes the print line compute too.
    assert repair.output_lines("from math import isqrt\nc=4\nprint(isqrt(c))\n") == {3: False}
    assert repair.output_lines("def f(n):\n    return n\nprint(f(2))\n") == {3: True}


def test_value_source_is_the_last_executed_assignment_or_the_returning_function():
    assert repair.value_source(SUM, events_for(1, 2, 3, 4, 3, 4, 3, 5), 5) == 4
    assert repair.value_source(SUM, [], 5) == 4
    assert repair.value_source("def f(n):\n    return n*2\nprint(f(int(input())))\n", [], 3) == 2
    assert repair.value_source("print(7)\n", [], 1) is None


def test_the_real_fault_is_verified_not_the_print():
    d = data(SUM, "3\n", "3", "6", events_for(1, 2, 3, 4, 3, 4, 3, 5))
    screen = repair.isolated_screen(run=local_run, image="test")
    probe = lambda c: "witness_passed" if local_run(c["source"], "3\n")["stdout"].split() == ["6"] else "witness_still_fails"
    fix, report = repair.search(d, d["witness"]["trace"]["events"], probe, screen,
                                extra_cases=[{"stdin": "4\n", "expected": "10"}, {"stdin": "1\n", "expected": "1"}])
    assert report["status"] == "verified" and fix["line"] == 3, report


def _screen(source, passed_lines=(), witness_lines=(3,)):
    cands = repair.rank(repair.repair_candidates(source), [])
    def pick(lines):
        return [i for i, c in enumerate(cands) if c["line"] in lines and c["family"] == "offset"]
    passed, witness = pick(passed_lines), pick(witness_lines)
    assert witness or passed
    return lambda s, c: {"passed": passed, "witness": sorted(set(passed + witness)), "screened": len(s), "calls": 1}


def test_a_print_tweak_that_fixes_only_the_failing_input_points_at_the_value():
    tried = []

    def probe(c):
        tried.append(c["line"])
        return "witness_passed"
    d = data(DOUBLE, "3\n", "6", "7", events_for(1, 2, 3))
    fix, report = repair.search(d, d["witness"]["trace"]["events"], probe, _screen(DOUBLE))
    assert fix is None and tried == []
    assert report["located"]["line"] == 2 and report["located"]["family"] == "value_source"
    assert report["located"]["printed_line"] == 3


def test_a_print_fix_that_passes_every_case_is_kept_but_tried_after_the_computation():
    tried = []

    def probe(c):
        tried.append(c["line"])
        return "witness_passed" if c["line"] == 3 else "witness_still_fails"
    d = data(DOUBLE, "3\n", "6", "7", events_for(1, 2, 3))
    # A 1-based answer printed 0-based is a real fault of the print line.
    fix, report = repair.search(d, [], probe, _screen(DOUBLE, passed_lines=(2, 3), witness_lines=()))
    assert tried[0] == 2 and fix["line"] == 3 and report["status"] == "verified"


def test_tutor_explains_that_the_printed_value_is_wrong_before_the_print():
    d = data(DOUBLE, "3\n", "6", "7", events_for(1, 2, 3))
    r = tutor(d, None, lambda c: {"status": "no_witness_found"}, screen=_screen(DOUBLE))
    assert r["status"] != "ok" and r["located"]["line"] == 2
    last = r["learning_hints"][-1]
    assert last["level"] == 3 and last["line"] == 2 and last["authority"] == "candidate"
    assert "سطر الطباعة نفسه لا يغيّر أي قيمة" in last["text"]
    assert not any(h.get("line") == 3 for h in r["learning_hints"] if h["level"] >= 3)


def test_fallback_pointer_and_experiments_skip_a_print_line():
    d = data(DOUBLE, "3\n", "6", "7", events_for(1, 2, 3))
    hints, events = evidence(d)
    pointers = [h for h in hints if h["level"] == 3]
    assert pointers and pointers[-1]["line"] == 2
    pool = candidate_pool(DOUBLE, hints, None, events)
    assert pool and all(m["line"] != 3 for m in pool.values())


LANTERNS = ("n, d = map(int, input().split())\na = list(map(int, input().split()))\n\na.sort()\nans = float(a[0])\n\n"
            "for i in range(1, n):\n    ans = max(ans, (a[i] - a[i - 1]) / 2.0)\n\nprint(ans)\n")


def test_the_main_program_end_is_not_shown_as_a_return_on_the_print_line():
    import json
    from algoxray.v4_code_story import code_story
    from algoxray.v4_isolation import GUEST
    out = json.loads(subprocess.check_output([sys.executable, "-I", "-B", "-c", GUEST], input=json.dumps(
        {"source": LANTERNS, "stdin": "1 1\n0\n", "seconds": 2, "trace_limit": 3000, "mode": "trace_profile"}).encode(), timeout=20))
    story = code_story(LANTERNS, out["events"])
    assert story["steps"][-1]["line"] == 10
    assert not any("returns" in s for s in story["steps"])
    # The hint for this program points at the value, not at the print.
    events = [e for e in out["events"] if e.get("kind") == "line"]
    assert repair.value_source(LANTERNS, events, 10) == 5
