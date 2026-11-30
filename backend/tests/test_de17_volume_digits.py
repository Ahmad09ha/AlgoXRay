"""DE-17: Hypothesis draw volume, digit strings, held-out controls."""
import copy

from hypothesis import given, settings

from algoxray.problem_engine_v3 import compile_ir
from algoxray.v4_contracts import parse_stdin, validate_manifest
from algoxray.v4_spec_v2 import HYPOTHESIS_DRAWS, draw_volume, strategy
from algoxray.v4_test_plan import construct

ABSENT = "The statement does not provide any further input constraints."
CANDIES = {"id": "c", "title": "c", "statement": "s", "schema_version": 2, "output": "tokens",
           "fields": [{"name": "n", "kind": "int", "min": 1, "max": 200, "declared_max": 1000},
                      {"name": "a", "kind": "ints", "min": 1, "max": 1000, "length_from": "n"}],
           "lines": [["n"], ["a"]],
           "repeat": {"min": 1, "max": 1000, "total": {"of": "n", "max": 200000}, "declared_max": 5000}}


def test_many_long_cases_are_drawn_by_seeded_construction():
    # 1352D: 1000 cases of up to 200 numbers exceeded Hypothesis' entropy limit.
    validate_manifest(CANDIES)
    assert draw_volume(CANDIES) > HYPOTHESIS_DRAWS

    @given(strategy(CANDIES))
    @settings(max_examples=8, deadline=None)  # default health checks stay on
    def check(case):
        assert 1 <= case["t"] <= 1000 and sum(x["n"] for x in case["cases"]) <= 200000

    check()


def test_small_repeats_keep_the_hypothesis_strategy():
    small = copy.deepcopy(CANDIES)
    small["fields"][0] = {"name": "n", "kind": "int", "min": 1, "max": 5}
    small["repeat"] = {"min": 1, "max": 3}
    assert draw_volume(small) == 18

    @given(strategy(small))
    @settings(max_examples=20, deadline=None)
    def check(case):
        assert all(len(x["a"]) == x["n"] for x in case["cases"])

    check()


DIGITS = ("Input\nThe first line contains one integer t (1 ≤ t ≤ 1000) — the number of test cases.\n"
          "The first line of each test case contains one integer n (1 ≤ n ≤ 10^5) — the length of the array a.\n"
          "The second line of each test case contains a string consisting of n decimal digits.\n"
          "It is guaranteed that the sum of n over all test cases does not exceed 10^5.\nOutput\nx\n")
DIGIT_SAMPLE = {"samples": [{"stdin": "3\n3\n120\n5\n11011\n6\n600005\n", "stdout": "3\n6\n1"}]}


def digit_ir(rows):
    ev = [{"field": "t", "attribute": a, "quote": "1 ≤ t ≤ 1000"} for a in ("min", "max")]
    ev += [{"field": "n", "attribute": a, "quote": "1 ≤ n ≤ 10^5"} for a in ("min", "max")]
    ev += [{"field": "a", "attribute": a, "quote": q} for a, q in (("min", "0"), ("max", "9"), ("length_from", "n"))]
    return {"rows": rows, "output": {"policy": "tokens"}, "evidence": ev, "unresolved": [ABSENT]}


def test_a_list_of_digits_given_as_one_string_is_read_as_a_digit_word():
    t = {"name": "t", "kind": "int", "min": 1, "max": 1000}
    n = {"name": "n", "kind": "int", "min": 1, "max": 100000}
    a = {"name": "a", "kind": "ints", "min": 0, "max": 9, "length_from": "n"}
    # The model's repeated proposal of 1398C: t as a row and the digits as a spaced list.
    x = compile_ir(DIGITS, digit_ir([[t], [n, a]]), DIGIT_SAMPLE)
    m, c = x["manifest"], x["compiler"]
    word = next(f for f in m["fields"] if f["name"] == "a")
    assert word["kind"] == "word" and word["alphabet"] == "0123456789" and word["length_from"] == "n"
    assert "repeat" in m and m["repeat"]["total"]["of"] == "n"
    assert c["status"] == "draft_validated", c["blockers"]
    assert parse_stdin(m, DIGIT_SAMPLE["samples"][0]["stdin"])["cases"][1]["a"] == "11011"
    for level in ("minimum", "maximum", "varied"):
        case = construct(m, 7, level)
        assert all(len(x["a"]) == x["n"] and x["a"].isdigit() for x in case["cases"])


def test_spaced_digits_are_never_rewritten():
    # 1873B gives n digits separated by spaces: a spaced list stays a list.
    s = ("Input\nThe first line contains a single integer t (1 ≤ t ≤ 10^4).\n"
         "The first line of each test case contains a single integer n (1 ≤ n ≤ 9) — the number of digits.\n"
         "The second line of each test case contains n space-separated integers a_i (0 ≤ a_i ≤ 9) — the digits in the array.\nOutput\nx\n")
    ev = [{"field": "t", "attribute": a, "quote": "1 ≤ t ≤ 10^4"} for a in ("min", "max")]
    ev += [{"field": "n", "attribute": a, "quote": "1 ≤ n ≤ 9"} for a in ("min", "max")]
    ev += [{"field": "a", "attribute": a, "quote": "0 ≤ a_i ≤ 9"} for a in ("min", "max")]
    ir = {"rows": [[{"name": "t", "kind": "int", "min": 1, "max": 10000}], [{"name": "n", "kind": "int", "min": 1, "max": 9}],
                   [{"name": "a", "kind": "ints", "min": 0, "max": 9, "length_from": "n"}]],
          "output": {"policy": "tokens"}, "evidence": ev, "unresolved": [ABSENT]}
    x = compile_ir(s, ir, {"samples": [{"stdin": "2\n2\n1 2\n1\n9\n", "stdout": "4\n10"}]})
    assert next(f for f in x["manifest"]["fields"] if f["name"] == "a")["kind"] == "ints"


def test_heldout_controls_are_self_consistent():
    import subprocess
    import sys
    from pathlib import Path
    tools = Path(__file__).resolve().parents[2] / "tools"
    sys.path.insert(0, str(tools))
    from dynamic_journey_heldout import HELDOUT_CASES
    assert len(HELDOUT_CASES) == 20
    for pid, spec in HELDOUT_CASES.items():
        old, new = spec["bug"]
        assert spec["reference"].count(old) == 1, pid
        want = spec["oracle"](spec["witness"]).split()
        run = lambda src: subprocess.run([sys.executable, "-c", src], input=spec["witness"], capture_output=True, text=True, timeout=30).stdout.split()
        assert spec["legal"](spec["witness"]) and run(spec["reference"]) == want, pid
        assert run(spec["reference"].replace(old, new)) != want, pid
        for raw in spec["invalid"]:
            try:
                legal = spec["legal"](raw)
            except (ValueError, IndexError, KeyError):
                legal = False
            assert not legal, (pid, raw)