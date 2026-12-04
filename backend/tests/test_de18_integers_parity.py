"""DE-18: TeX exponents, integers written as digit strings, data-type notes, one value per line,
"consisting of n letters", stated parity, wide integers, second held-out set."""
from algoxray.problem_engine_v3 import compile_ir
from algoxray.v4_auto_cite import chain_bounds, source_sentences
from algoxray.v4_draft_review import notation
from algoxray.v4_test_plan import construct

ABSENT = "The statement does not provide any further input constraints."


def ev(field, quote, attrs=("min", "max")):
    return [{"field": field, "attribute": a, "quote": quote} for a in attrs]


def test_tex_brace_exponents_are_read_as_powers():
    assert notation("$$$2 \\le n \\le 10^{14}$$$") == "2 \u2264 n \u2264 10^14"
    s = "Input\nEach test case contains one integer $$$n$$$ ($$$2 \\le n \\le 10^{14}$$$).\nOutput\nx\n"
    assert chain_bounds(source_sentences(s), ["n"])[("n", "max")] == {10**14}


BIG = ("Input\nThe first line contains one integer $$$t$$$ ($$$1 \\le t \\le 10^4$$$) \u2014 the number of test cases. Then $$$t$$$ test cases follow.\n"
       "Each test case contains one integer $$$n$$$ ($$$2 \\le n \\le 10^{14}$$$).\n"
       "Please note, that the input for some test cases won't fit into $$$32$$$-bit integer type, so you should use at least $$$64$$$-bit integer type in your programming language.\n"
       "Output\nx\n")
BIG_SAMPLE = {"samples": [{"stdin": "3\n2\n6\n1099511627776\n", "stdout": "NO\nYES\nNO"}]}


def test_an_integer_drafted_as_a_digit_string_and_a_type_note_do_not_block():
    # 1475A: the model wrote n as a digit word and listed the 64-bit note as unresolved.
    ir = {"rows": [[{"name": "t", "kind": "int", "min": 1, "max": 10000}], [{"name": "n", "kind": "word", "min": 2, "max": 15, "alphabet": "0123456789"}]],
          "output": {"policy": "tokens"},
          "evidence": ev("t", "1 \\le t \\le 10^4") + ev("n", "2 \\le n \\le 10^{14}") + [{"field": "n", "attribute": "alphabet", "quote": "0123456789"}],
          "unresolved": ["The input for some test cases won't fit into 32-bit integer type, so you should use at least 64-bit integer type in your programming language."]}
    x = compile_ir(BIG, ir, BIG_SAMPLE)
    n = next(f for f in x["manifest"]["fields"] if f["name"] == "n")
    assert n == {"name": "n", "kind": "int", "min": 2, "max": 10**14}
    assert x["compiler"]["status"] == "draft_validated", x["compiler"]["blockers"]
    # A note that does state a bound is still a blocker.
    ir["unresolved"] = ["It is guaranteed that n \u2264 10^9 in the 64-bit tests."]
    assert compile_ir(BIG, ir, BIG_SAMPLE)["compiler"]["status"] == "needs_review"


def test_t_values_one_per_line_drafted_as_a_list_become_cases():
    s = ("Input\nThe first line of the input contains one integer $$$t$$$ ($$$1 \\le t \\le 2 \\cdot 10^4$$$) \u2014 the number of test cases. Then $$$t$$$ test cases follow.\n"
         "The only line of the test case contains one integer $$$n$$$ ($$$1 \\le n \\le 10^9$$$).\nOutput\nx\n")
    ir = {"rows": [[{"name": "t", "kind": "int", "min": 1, "max": 20000}], [{"name": "n", "kind": "ints", "min": 1, "max": 10**9, "length_from": "t"}]],
          "output": {"policy": "tokens"}, "evidence": ev("t", "1 \\le t \\le 2 \\cdot 10^4") + ev("n", "1 \\le n \\le 10^9"), "unresolved": [ABSENT]}
    x = compile_ir(s, ir, {"samples": [{"stdin": "3\n1\n2\n3\n", "stdout": "0\n-1\n2"}]})
    m = x["manifest"]
    assert m["fields"] == [{"name": "n", "kind": "int", "min": 1, "max": 10**9}] and m["repeat"]["min"] == 1
    assert x["compiler"]["status"] == "draft_validated", x["compiler"]["blockers"]


def test_a_string_consisting_of_n_letters_has_length_n():
    s = ("Input\nThe first line of the input contains a single integer n (1 \u2264 n \u2264 100 000) \u2014 the number of games played.\n"
         "The second line contains a string s, consisting of n uppercase English letters 'A' and 'D' \u2014 the outcome of each of the games.\nOutput\nx\n")
    ir = {"rows": [[{"name": "n", "kind": "int", "min": 1, "max": 100000}, {"name": "s", "kind": "word", "min": 1, "max": 100000, "alphabet": "AD"}]],
          "output": {"policy": "tokens"}, "evidence": ev("n", "1 \u2264 n \u2264 100 000") + ev("s", "1 \u2264 n \u2264 100 000"), "unresolved": [ABSENT]}
    x = compile_ir(s, ir, {"samples": [{"stdin": "6\nADAAAA\n", "stdout": "Anton"}]})
    m = x["manifest"]
    word = next(f for f in m["fields"] if f["name"] == "s")
    assert word["length_from"] == "n" and x["compiler"]["status"] == "draft_validated", x["compiler"]["blockers"]
    for level in ("minimum", "maximum", "near_limits", "varied"):
        case = construct(m, 11, level)
        assert len(case["s"]) == case["n"]


def test_stated_parity_becomes_the_exact_constraint():
    s = ("Input\nThe first line contains two integers $$$n$$$ and $$$k$$$ ($$$1 \\le n \\le 199999$$$, $$$n$$$ is odd; $$$1 \\le k \\le 10^9$$$).\n"
         "The second line contains $$$n$$$ integers $$$a_1, a_2, \\ldots, a_n$$$ ($$$1 \\le a_i \\le 10^9$$$).\nOutput\nx\n")
    ir = {"rows": [[{"name": "n", "kind": "int", "min": 1, "max": 199999}, {"name": "k", "kind": "int", "min": 1, "max": 10**9}],
                   [{"name": "a", "kind": "ints", "min": 1, "max": 10**9, "length_from": "n"}]],
          "output": {"policy": "tokens"}, "evidence": ev("n", "1 \\le n \\le 199999") + ev("k", "1 \\le k \\le 10^9") + ev("a", "1 \\le a_i \\le 10^9"),
          "unresolved": [ABSENT]}
    x = compile_ir(s, ir, {"samples": [{"stdin": "3 2\n1 3 5\n", "stdout": "5"}]})
    m = x["manifest"]
    assert {"eq": [{"mod": [{"ref": "n"}, 2]}, 1]} in m["constraints"]
    assert x["compiler"]["status"] == "draft_validated", x["compiler"]["blockers"]
    for level in ("minimum", "maximum", "varied"):
        assert construct(m, 5, level)["n"] % 2 == 1


def test_integers_above_the_worker_range_keep_their_exact_domain_for_review():
    s = ("Input\nThe first line contains one integer $$$t$$$ ($$$1 \\le t \\le 10^4$$$).\n"
         "Each test case is described as a pair of positive integers $$$k$$$ and $$$x$$$ ($$$1 \\le k \\le 10^9$$$; $$$1 \\le x \\le 10^{18}$$$).\nOutput\nx\n")
    ir = {"rows": [[{"name": "t", "kind": "int", "min": 1, "max": 10000}], [{"name": "k", "kind": "int", "min": 1, "max": 10**9}, {"name": "x", "kind": "int", "min": 1, "max": 10**15}]],
          "output": {"policy": "tokens"}, "evidence": ev("t", "1 \\le t \\le 10^4") + ev("k", "1 \\le k \\le 10^9") + ev("x", "1 \\le x \\le 10^{18}"), "unresolved": [ABSENT]}
    x = compile_ir(s, ir, {"samples": [{"stdin": "2\n4 6\n1000000000 923456789987654321\n", "stdout": "3\n1608737403"}]})
    wide = next(f for f in x["manifest"]["fields"] if f["name"] == "x")
    # AX-R2-005: integers are exact up to 2**63-1, so the cited 10^18 bound is kept as an int
    # (before, it became a decimal word that always needed manual review).
    assert wide["kind"] == "int" and wide["max"] == 10**18 and wide["min"] == 1


def test_second_heldout_controls_are_self_consistent():
    import subprocess
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
    from dynamic_journey_heldout2 import HELDOUT2_CASES
    from dynamic_journey_heldout import HELDOUT_CASES
    assert len(HELDOUT2_CASES) == 20 and not set(HELDOUT2_CASES) & set(HELDOUT_CASES)
    for pid, spec in HELDOUT2_CASES.items():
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