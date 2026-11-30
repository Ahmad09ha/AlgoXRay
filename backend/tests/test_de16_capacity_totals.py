"""DE-16: multi-test structure, capacity of long words, |x| bounds, answer guarantees, totals over all cases."""
import copy
import string

import pytest

from algoxray.problem_engine_v3 import compile_ir, scale_to_capacity, uncapped
from algoxray.v4_contracts import parse_stdin, validate_manifest
from algoxray.v4_test_plan import construct

ABSENT = "The statement does not provide any further input constraints."
MULTI = ("Input\nThe first line contains one integer t (1 ≤ t ≤ 10^4) — the number of test cases.\n"
         "The first line of each test case contains one integer n (1 ≤ n ≤ 2·10^5).\n"
         "The second line of each test case contains n integers a_1, ..., a_n (1 ≤ a_i ≤ 10^9).\n"
         "It is guaranteed that the sum of n over all test cases does not exceed 2·10^5.\nOutput\nx\n")
SAMPLE = {"samples": [{"stdin": "3\n2\n1 2\n1\n5\n3\n3 1 2\n", "stdout": "x"}]}


def multi_ir():
    ev = [{"field": "t", "attribute": a, "quote": "1 ≤ t ≤ 10^4"} for a in ("min", "max")]
    ev += [{"field": "n", "attribute": a, "quote": "1 ≤ n ≤ 2·10^5"} for a in ("min", "max")]
    ev += [{"field": "a", "attribute": a, "quote": "1 ≤ a_i ≤ 10^9"} for a in ("min", "max")]
    return {"rows": [[{"name": "t", "kind": "int", "min": 1, "max": 10000}], [{"name": "n", "kind": "int", "min": 1, "max": 200000}],
                     [{"name": "a", "kind": "ints", "min": 1, "max": 10 ** 9, "length_from": "n"}]],
            "output": {"policy": "tokens"}, "evidence": ev, "unresolved": [ABSENT]}


def test_t_as_a_row_becomes_repeat_with_joint_caps_and_the_total():
    x = compile_ir(MULTI, multi_ir(), SAMPLE)
    m, c = x["manifest"], x["compiler"]
    assert m["repeat"]["total"] == {"of": "n", "max": 200000}
    assert m["repeat"]["max"] >= 3 and m["repeat"]["declared_max"] == 10000
    # Every generated case respects the total: one case's peak times the case count.
    n = next(f for f in m["fields"] if f["name"] == "n")
    assert n["max"] * m["repeat"]["max"] <= 200000
    assert c["status"] == "draft_validated", c["blockers"]
    for level in ("minimum", "maximum", "near_limits", "middle", "varied"):
        case = construct(m, 5, level)
        assert sum(item["n"] for item in case["cases"]) <= 200000
    # An input over the total is rejected by the parser.
    over = copy.deepcopy(m)
    over["repeat"]["total"]["max"] = 2  # the parser checks the source total itself
    with pytest.raises(ValueError, match="total"):
        parse_stdin(over, "3\n1\n1\n1\n1\n1\n1\n")
    assert parse_stdin(over, "2\n1\n1\n1\n1\n")["t"] == 2


def test_uncapped_restores_declared_bounds():
    m = {"fields": [{"name": "n", "kind": "int", "min": 1, "max": 5, "declared_max": 50}], "repeat": {"min": 1, "max": 2, "declared_max": 9}}
    u = uncapped(m)
    assert u["fields"][0] == {"name": "n", "kind": "int", "min": 1, "max": 50} and u["repeat"] == {"min": 1, "max": 9}
    assert m["fields"][0]["max"] == 5  # the argument is untouched


def test_long_words_are_generated_below_their_declared_length():
    m = {"id": "w", "title": "w", "statement": "s", "schema_version": 2, "output": "tokens",
         "fields": [{"name": "s", "kind": "word", "min": 1, "max": 200000, "alphabet": string.ascii_lowercase}], "lines": [["s"]]}
    with pytest.raises(ValueError):
        validate_manifest(m)
    capped, note = scale_to_capacity(m)
    word = capped["fields"][0]
    assert word["declared_max"] == 200000 and word["max"] <= 1000
    validate_manifest(capped)


def test_absolute_value_bound_and_an_existence_guarantee_keeps_blocking():
    s = ("Input\nThe first line contains integer n (1 ≤ n ≤ 100). The second line contains n integers a[1], ..., a[n] (|a[i]| ≤ 10^9).\n"
         "It is guaranteed that at least one correct cutting exists.\nOutput\nx\n")
    ir = {"rows": [[{"name": "n", "kind": "int", "min": 1, "max": 100}], [{"name": "a", "kind": "ints", "min": -10 ** 9, "max": 10 ** 9, "length_from": "n"}]],
          "output": {"policy": "tokens"}, "evidence": [], "unresolved": [ABSENT]}
    c = compile_ir(s, ir)["compiler"]
    # An existence guarantee can constrain the input (n must be a combination of a, b, c):
    # treating it as an answer guarantee generated illegal inputs, so it keeps blocking.
    assert c["status"] == "needs_review" and any("at least one correct cutting exists" in x for x in c["blockers"])
    assert not any("a.min" in x for x in c["blockers"])  # |a[i]| <= 10^9 states the lower bound
    no_guarantee = compile_ir(s.replace("\nIt is guaranteed that at least one correct cutting exists.", ""), ir)["compiler"]
    assert no_guarantee["status"] == "draft_validated", no_guarantee["blockers"]

def test_tex_thin_space_grouping_quoted_alphabet_and_total_value():
    from algoxray.v4_draft_review import notation, review_draft
    from algoxray.v4_auto_cite import repeat_total
    assert notation("1 \\le n \\le 150\\,000") == "1 \u2264 n \u2264 150 000"
    assert notation("x_1\\,x_2") == "x_1\\,x_2"  # only digit grouping is touched
    q = "The second line contains the string, consisting of letters 'a' and 'b' only."
    ok = lambda value: review_draft(q, {"fields": [{"name": "s", "kind": "word", "min": 1, "max": 9, "alphabet": value}], "lines": [["s"]]},
                                    [{"field": "s", "attribute": "alphabet", "quote": q}], [])["checks"][0]["status"].startswith("literal")
    assert ok("ab") and not ok("abc")  # (a one-letter alphabet still passes the older substring rule)
    s = "Input\nThe first line contains t.\nIt is guaranteed that the sum of $$$n$$$ for all test cases does not exceed $$$150\\,000$$$.\nOutput\nx\n"
    m = {"fields": [{"name": "n", "kind": "int", "min": 1, "max": 150000}], "lines": [["n"]], "repeat": {"min": 1, "max": 10}}
    assert repeat_total(s, m) and m["repeat"]["total"] == {"of": "n", "max": 150000}


def test_described_length_of_the_string_binds_the_word_or_blocks():
    s = ("Input\nThe first line contains two integers n and k (1 \u2264 n \u2264 100 000, 0 \u2264 k \u2264 n) \u2014 the length of the string and the number of changes.\n"
         "The second line contains the string, consisting of letters 'a' and 'b' only.\nOutput\nx\n")
    ir = {"rows": [[{"name": "n", "kind": "int", "min": 1, "max": 100000}, {"name": "k", "kind": "int", "min": 0, "max": 100000}],
                   [{"name": "s", "kind": "word", "min": 1, "max": 100000, "alphabet": "ab"}]],
          "output": {"policy": "tokens"}, "evidence": [], "unresolved": [ABSENT]}
    x = compile_ir(s, ir, {"samples": [{"stdin": "4 2\nabba\n", "stdout": "4"}]})
    m = x["manifest"]
    word = next(f for f in m["fields"] if f["name"] == "s")
    assert word["length_from"] == "n" and x["compiler"]["status"] == "draft_validated", x["compiler"]["blockers"]
    for level in ("minimum", "maximum", "varied"):
        case = construct(m, 3, level)
        assert len(case["s"]) == case["n"] and case["k"] <= case["n"]
    # The bound 100 000 belongs to n's chain: it is never borrowed as the word's own citation.
    assert not any(e["field"] == "s" and e["attribute"] in ("min", "max") for e in x["provenance"]["evidence"])
    # A described length that no field can represent blocks instead of passing.
    from algoxray.v4_auto_cite import length_gaps
    loose = {"fields": [{"name": "n", "kind": "int", "min": 1, "max": 9}, {"name": "s", "kind": "word", "min": 1, "max": 9, "alphabet": "ab"}], "lines": [["n"], ["s"]]}
    assert length_gaps(s, loose)
