"""DE-26: missing constraints in problem understanding (offline, compiler only, no model)."""
import copy

import pytest

from algoxray.problem_engine_v3 import compile_ir
from algoxray.v4_contracts import parse_stdin, validate_manifest
from algoxray.v4_test_plan import construct

ABSENT = "The statement does not provide any further input constraints."
TWO_TOTALS = ("Input\nThe first line contains one integer t (1 ≤ t ≤ 100) — the number of test cases.\n"
              "The first line of each test case contains two integers n and q (1 ≤ n, q ≤ 2·10^5).\n"
              "The second line of each test case contains n integers a_1, ..., a_n (1 ≤ a_i ≤ 10^9).\n"
              "The third line of each test case contains q integers k_1, ..., k_q (0 ≤ k_i ≤ 10^9).\n"
              "It is guaranteed that the sum of n does not exceed 2·10^5, and the sum of q does not exceed 2·10^5.\nOutput\nx\n")
SAMPLE = {"samples": [{"stdin": "2\n2 1\n1 2\n5\n1 2\n7\n0 3\n", "stdout": "x"}]}


def two_totals_ir():
    ev = [{"field": "t", "attribute": a, "quote": "1 ≤ t ≤ 100"} for a in ("min", "max")]
    ev += [{"field": f, "attribute": a, "quote": "1 ≤ n, q ≤ 2·10^5"} for f in ("n", "q") for a in ("min", "max")]
    ev += [{"field": "a", "attribute": a, "quote": "1 ≤ a_i ≤ 10^9"} for a in ("min", "max")]
    ev += [{"field": "k", "attribute": a, "quote": "0 ≤ k_i ≤ 10^9"} for a in ("min", "max")]
    return {"rows": [[{"name": "t", "kind": "int", "min": 1, "max": 100}],
                     [{"name": "n", "kind": "int", "min": 1, "max": 200000}, {"name": "q", "kind": "int", "min": 1, "max": 200000}],
                     [{"name": "a", "kind": "ints", "min": 1, "max": 10 ** 9, "length_from": "n"}],
                     [{"name": "k", "kind": "ints", "min": 0, "max": 10 ** 9, "length_from": "q"}]],
            "output": {"policy": "tokens"}, "evidence": ev, "unresolved": [ABSENT]}


def test_two_totals_over_all_cases_are_both_kept_and_respected():
    x = compile_ir(TWO_TOTALS, two_totals_ir(), SAMPLE)
    m, c = x["manifest"], x["compiler"]
    assert c["status"] == "draft_validated", c["blockers"]
    assert m["repeat"]["total"] == [{"of": "n", "max": 200000}, {"of": "q", "max": 200000}]
    for level in ("minimum", "maximum", "near_limits", "middle", "varied"):
        case = construct(m, 7, level)
        assert sum(item["n"] for item in case["cases"]) <= 200000
        assert sum(item["q"] for item in case["cases"]) <= 200000
    over = copy.deepcopy(m)
    over["repeat"]["total"][1]["max"] = 1  # the parser checks every source total
    with pytest.raises(ValueError, match="total"):
        parse_stdin(over, SAMPLE["samples"][0]["stdin"])


def test_one_total_keeps_the_single_form():
    s = TWO_TOTALS.replace(", and the sum of q does not exceed 2·10^5", "")
    m = compile_ir(s, two_totals_ir(), SAMPLE)["manifest"]
    assert m["repeat"]["total"] == {"of": "n", "max": 200000}


def test_invalid_total_lists_are_rejected():
    m = compile_ir(TWO_TOTALS, two_totals_ir(), SAMPLE)["manifest"]
    for bad in ([m["repeat"]["total"][0]], [m["repeat"]["total"][0], m["repeat"]["total"][0]],
                [{"of": "missing", "max": 5}, m["repeat"]["total"][1]]):
        broken = copy.deepcopy(m)
        broken["repeat"]["total"] = bad
        with pytest.raises(ValueError):
            validate_manifest(broken)


# DE-26b: a repeated failed proposal keeps its first reason.
class Sequence:
    def __init__(self, items):
        self.items = list(items)
        self.calls = []

    def propose(self, task, context, schema):
        self.calls.append((task, context))
        return copy.deepcopy(self.items.pop(0))


ONE_N = "Input\nAn integer n (1 <= n <= 9).\nOutput\nPrint n.\nExamples\nInput\n3\nOutput\n3"


def _n_ir(*names):
    ev = [{"field": "n", "attribute": a, "quote": "1 <= n <= 9"} for a in ("min", "max")]
    return {"rows": [[{"name": x, "kind": "int", "min": 1, "max": 9} for x in names]],
            "output": {"policy": "tokens"}, "evidence": ev, "unresolved": []}


def test_an_identical_failed_proposal_reports_its_first_reason():
    from algoxray.problem_engine_v3 import CompileError, understand
    bad = _n_ir("n", "k")  # two numbers where every sample has one
    provider = Sequence([bad, bad, bad])
    with pytest.raises(CompileError) as error:
        understand(ONE_N, None, provider, attempts=3)
    assert error.value.code == "sample_mismatch"
    third = provider.calls[2][1]
    assert third["repair_feedback"][0].startswith("sample_mismatch")
    assert "identical to an earlier one" in third["repair_feedback"][-1]
    assert "previous_proposal" not in third  # the repeated contract is not shown again


def test_a_different_proposal_after_a_duplicate_is_still_accepted():
    from algoxray.problem_engine_v3 import understand
    bad = _n_ir("n", "k")
    out = understand(ONE_N, None, Sequence([bad, bad, _n_ir("n")]), attempts=3)
    assert out["compiler"]["status"] == "draft_validated"
    assert [h.get("code") for h in out["compiler"]["history"] if h["status"] == "rejected"] == ["sample_mismatch", "duplicate_proposal"]


def test_a_model_note_repeating_the_two_totals_sentence_does_not_block():
    ir = two_totals_ir()
    ir["unresolved"] = ["The sum of n does not exceed 2·10^5, and the sum of q does not exceed 2·10^5."]
    x = compile_ir(TWO_TOTALS, ir, SAMPLE)
    assert x["compiler"]["status"] == "draft_validated", x["compiler"]["blockers"]
    assert x["compiler"]["model_notes"] == ir["unresolved"]
    # A note that adds anything beyond the mapped clauses still blocks.
    ir["unresolved"] = ["The sum of n does not exceed 2·10^5, and the sum of q does not exceed 2·10^5, and k is sorted."]
    assert compile_ir(TWO_TOTALS, ir, SAMPLE)["compiler"]["status"] == "needs_review"
