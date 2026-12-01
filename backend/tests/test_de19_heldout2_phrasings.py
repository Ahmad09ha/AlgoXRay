"""DE-19: phrasings found on the second held-out set (after its score was recorded)."""
from algoxray.problem_engine_v3 import compile_ir
from algoxray.v4_auto_cite import repeat_total
from algoxray.v4_test_plan import construct

ABSENT = "The statement does not provide any further input constraints."


def ev(field, quote, attrs=("min", "max")):
    return [{"field": field, "attribute": a, "quote": quote} for a in attrs]


def test_a_string_of_length_n_binds_the_word():
    s = ("Input\nThe first line contains an integer $$$t$$$ ($$$1 \\le t \\le 1000$$$). Then $$$t$$$ test cases follow.\n"
         "The first line of each test case contains one integer $$$n$$$ ($$$1 \\le n \\le 50$$$) \u2014 the number of days.\n"
         "The second line contains a string of length $$$n$$$, consisting of uppercase Latin letters.\nOutput\nx\n")
    ir = {"rows": [[{"name": "t", "kind": "int", "min": 1, "max": 1000}], [{"name": "n", "kind": "int", "min": 1, "max": 50}],
                   [{"name": "s", "kind": "word", "min": 1, "max": 50, "alphabet": "ABCDEFGHIJKLMNOPQRSTUVWXYZ"}]],
          "output": {"policy": "tokens"}, "evidence": ev("t", "1 \\le t \\le 1000") + ev("n", "1 \\le n \\le 50")
          + [{"field": "s", "attribute": "alphabet", "quote": "consisting of uppercase Latin letters"}], "unresolved": [ABSENT]}
    x = compile_ir(s, ir, {"samples": [{"stdin": "2\n3\nABA\n2\nAA\n", "stdout": "NO\nYES"}]})
    m = x["manifest"]
    assert next(f for f in m["fields"] if f["name"] == "s")["length_from"] == "n"
    assert x["compiler"]["status"] == "draft_validated", x["compiler"]["blockers"]
    for level in ("minimum", "maximum", "varied"):
        assert all(len(c["s"]) == c["n"] for c in construct(m, 3, level)["cases"])


def test_a_written_out_order_is_the_sorted_flag():
    s = ("Input\nThe first line contains a single integer $$$t$$$ ($$$1 \\le t \\le 100$$$).\n"
         "The first line of each test case contains a single integer $$$n$$$ ($$$1 \\le n \\le 100$$$).\n"
         "The second line of each test case contains $$$n$$$ integers $$$a_1,a_2,\\ldots,a_n$$$ ($$$1 \\le a_i \\le n$$$). "
         "It is guaranteed that $$$a_1 \\leq a_2 \\leq \\ldots \\leq a_n$$$.\nOutput\nx\n")
    ir = {"rows": [[{"name": "t", "kind": "int", "min": 1, "max": 100}], [{"name": "n", "kind": "int", "min": 1, "max": 100}],
                   [{"name": "a", "kind": "ints", "min": 1, "max": 100, "length_from": "n", "max_from": "n"}]],
          "output": {"policy": "tokens"}, "evidence": ev("t", "1 \\le t \\le 100") + ev("n", "1 \\le n \\le 100") + ev("a", "1 \\le a_i \\le n"),
          "unresolved": [ABSENT]}
    x = compile_ir(s, ir, {"samples": [{"stdin": "2\n3\n1 1 2\n1\n1\n", "stdout": "2\n1"}]})
    a = next(f for f in x["manifest"]["fields"] if f["name"] == "a")
    assert a.get("sorted") is True and not a.get("unique")
    assert x["compiler"]["status"] == "draft_validated", x["compiler"]["blockers"]
    for level in ("maximum", "varied"):
        for c in construct(x["manifest"], 9, level)["cases"]:
            assert c["a"] == sorted(c["a"])


def test_totals_written_overall_or_as_the_sum_of_values():
    m = {"fields": [{"name": "n", "kind": "int", "min": 1, "max": 10}], "lines": [["n"]], "repeat": {"min": 1, "max": 5}}
    s = "Input\nThe first line contains t.\nIt is guaranteed that the sum of n overall test cases does not exceed 2 \\cdot 10^5.\nOutput\nx\n"
    assert repeat_total(s, m) and m["repeat"]["total"] == {"of": "n", "max": 200000}
    m = {"fields": [{"name": "n", "kind": "int", "min": 1, "max": 10}], "lines": [["n"]], "repeat": {"min": 1, "max": 5}}
    s = "Input\nThe first line contains t.\nIt is guaranteed that the sum of values n does not exceed 2\\cdot10^5.\nOutput\nx\n"
    assert repeat_total(s, m) and m["repeat"]["total"]["max"] == 200000
    # A sum of a list inside one case is not a total over the cases.
    m = {"fields": [{"name": "n", "kind": "int", "min": 1, "max": 10}, {"name": "a", "kind": "ints", "min": 1, "max": 9, "length_from": "n"}],
         "lines": [["n"], ["a"]], "repeat": {"min": 1, "max": 5}}
    s = "Input\nThe first line contains t.\nThe sum of values a_i does not exceed 100.\nOutput\nx\n"
    assert not repeat_total(s, m) and "total" not in m["repeat"]


def test_unquoted_listed_characters_are_the_alphabet():
    from algoxray.v4_draft_review import review_draft
    q = "Only line of each test case contains one string s (1 \\le |s| \\le 100), consisting of only characters 0 and 1."
    check = lambda value: review_draft(q, {"fields": [{"name": "s", "kind": "word", "min": 1, "max": 100, "alphabet": value}], "lines": [["s"]]},
                                       [{"field": "s", "attribute": "alphabet", "quote": q}], [])["checks"][0]["status"].startswith("literal")
    assert check("01") and not check("012")