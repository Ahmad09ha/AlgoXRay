"""R7: input constraints that the manifest language could not state before.

Every statement below is written for these tests (no problem text is copied).
Each kind is checked end to end: admission, exact parsing of legal and illegal
inputs, constructive generation at every level, shrinking and the composed path.
"""
import random

import pytest

from algoxray.v4_contracts import validate_manifest, parse_stdin, serialize, generate, smaller, validate_case
from algoxray.v4_test_plan import construct, LEVELS


def manifest(fields, lines, **extra):
    return {"id": "r7_case", "title": "R7", "statement": "Synthetic statement for R7 tests.", "schema_version": 2,
            "fields": fields, "lines": lines, "output": "tokens", **extra}


def legal(m, text):
    return parse_stdin(m, text)


def illegal(m, text):
    with pytest.raises(ValueError):
        parse_stdin(m, text)


def exercise(m, check, seeds=12):
    """Every construct level and generate() yields inputs that round-trip and satisfy `check`."""
    validate_manifest(m)
    for level in LEVELS[1:]:
        for seed in range(seeds):
            case = construct(m, seed, level)
            stdin = serialize(m, case)
            assert parse_stdin(m, stdin) == case
            check(case)
    for case in generate(m, 7, 6):
        check(case)


def shrinks_legally(m, case, check):
    count = 0
    for smaller_case in smaller(m, case):
        validate_case(m, smaller_case)
        check(smaller_case)
        count += 1
        if count > 40:
            break


def scalars(*names, low=0, high=10):
    return [{"name": x, "kind": "int", "min": low, "max": high} for x in names]


# ---- 5: scalar relations with an offset, ne, exact ratio ---------------------------------

def test_relation_offset_is_exact():
    # "0 <= k <= n-1": n + (-1) >= k.
    m = manifest(scalars("n", low=1, high=5) + scalars("k", low=0, high=4), [["n", "k"]],
                 relations=[{"left": "n", "right": "k", "op": "ge", "offset": -1}])
    legal(m, "3 2\n")
    illegal(m, "3 3\n")
    illegal(m, "1 1\n")
    legal(m, "1 0\n")
    exercise(m, lambda c: c["k"] <= c["n"] - 1)


def test_relation_offset_proof_rejects_empty_interval():
    # n = 0 has no k with k <= n-1, and n can only be 0: no legal input at all.
    m = manifest(scalars("n", low=0, high=0) + scalars("k", low=0, high=4), [["n", "k"]],
                 relations=[{"left": "n", "right": "k", "op": "ge", "offset": -1}])
    with pytest.raises(ValueError):
        validate_manifest(m)


def test_relation_offset_dead_end_values_are_only_avoided_by_generation():
    # n = 0 is declared but has no legal k; generation draws n from 1..5, inputs stay exact.
    m = manifest(scalars("n", low=0, high=5) + scalars("k", low=0, high=4), [["n", "k"]],
                 relations=[{"left": "n", "right": "k", "op": "ge", "offset": -1}])
    illegal(m, "0 0\n")
    exercise(m, lambda c: 0 <= c["k"] <= c["n"] - 1)


def test_relation_offset_zero_and_bad_values_rejected():
    for bad in (0, True, 1.5, "1"):
        m = manifest(scalars("n", "k"), [["n", "k"]], relations=[{"left": "n", "right": "k", "op": "ge", "offset": bad}])
        with pytest.raises(ValueError):
            validate_manifest(m)


def test_ne_relation_scalars():
    # "a > b": strict relation; "x != y" excluded single value.
    # a = 1 is declared but has no legal b: the manifest keeps 1..3, generation avoids a = 1.
    m = manifest(scalars("a", "b", low=1, high=3) + scalars("x", "y", low=0, high=1), [["a", "b", "x", "y"]],
                 relations=[{"left": "a", "right": "b", "op": "gt"}, {"left": "x", "right": "y", "op": "ne"}])
    assert m["fields"][0]["min"] == 1
    legal(m, "3 1 0 1\n")
    illegal(m, "1 1 0 1\n")
    illegal(m, "2 1 1 1\n")
    exercise(m, lambda c: c["a"] > c["b"] and c["x"] != c["y"])


def test_generation_bounds_only_when_the_declared_proof_fails():
    from algoxray.v4_domain_proof import generation_bounds
    fields = scalars("a", "b", low=1, high=1000)
    assert generation_bounds(fields, [{"left": "a", "right": "b", "op": "gt"}])["bounds"] == {"a": (2, 1000), "b": (1, 999)}
    assert generation_bounds(fields, [{"left": "a", "right": "b", "op": "ge"}]) == {}
    with pytest.raises(ValueError):
        generation_bounds(scalars("a", "b", low=1, high=1), [{"left": "a", "right": "b", "op": "gt"}])


def test_ne_relation_needs_room():
    m = manifest(scalars("x", "y", low=0, high=0), [["x", "y"]], relations=[{"left": "x", "right": "y", "op": "ne"}])
    with pytest.raises(ValueError):
        validate_manifest(m)


def test_distinct_group_of_four_scalars_repeated():
    names = ["a", "b", "c", "d"]
    rel = [{"left": x, "right": y, "op": "ne"} for i, x in enumerate(names) for y in names[i + 1:]]
    m = manifest(scalars(*names, low=0, high=3), [names], relations=rel, repeat={"min": 1, "max": 50})
    legal(m, "2\n0 1 2 3\n3 2 1 0\n")
    illegal(m, "1\n0 1 2 2\n")
    illegal(m, "1\n5 1 2 3\n")
    exercise(m, lambda c: all(len({b[x] for x in names}) == 4 for b in c["cases"]))
    # Only four values: every body is a permutation of 0..3, at every level.
    case = construct(m, 3, "maximum")
    shrinks_legally(m, case, lambda c: all(len({b[x] for x in names}) == 4 for b in c["cases"]))


def test_ratio_constraint_is_exact():
    # "1 <= y, k, n <= 10^9; n/k <= 10^5".
    m = manifest(scalars("y", "k", "n", low=1, high=10**9), [["y", "k", "n"]],
                 constraints=[{"le": [{"ratio": [{"ref": "n"}, {"ref": "k"}]}, 100000]}])
    legal(m, "1 1 100000\n")
    illegal(m, "1 1 100001\n")
    illegal(m, "1 1 1000000000\n")
    legal(m, "5 10000 1000000000\n")
    illegal(m, "5 9999 1000000000\n")
    exercise(m, lambda c: c["n"] <= 100000 * c["k"], seeds=4)


def test_ratio_needs_positive_denominator_and_comparison_position():
    bad = [{"le": [{"ratio": [{"ref": "n"}, {"ref": "k"}]}, 5]}]
    m = manifest(scalars("n", low=1, high=9) + scalars("k", low=0, high=9), [["n", "k"]], constraints=bad)
    with pytest.raises(ValueError):
        validate_manifest(m)
    nested = [{"le": [{"add": [{"ratio": [{"ref": "n"}, {"ref": "k"}]}, 1]}, 5]}]
    m = manifest(scalars("n", "k", low=1, high=9), [["n", "k"]], constraints=nested)
    with pytest.raises(ValueError):
        validate_manifest(m)


def test_sum_ne_zero_expression():
    # "0 <= a, b, n, m <= 10^18, n+m != 0".
    m = manifest(scalars("a", "b", "n", "m", low=0, high=10**18), [["a", "b", "n", "m"]],
                 constraints=[{"ne": [{"add": [{"ref": "n"}, {"ref": "m"}]}, 0]}], repeat={"min": 1, "max": 20})
    legal(m, "1\n0 0 0 1\n")
    illegal(m, "1\n1 1 0 0\n")
    exercise(m, lambda c: all(b["n"] + b["m"] != 0 for b in c["cases"]), seeds=4)


def test_relations_keep_legacy_path_unchanged():
    from algoxray.v4_domain_adapter import project_simple_v2
    plain = manifest(scalars("n", "k"), [["n", "k"]])
    assert project_simple_v2(plain) is not None
    related = manifest(scalars("n", "k"), [["n", "k"]], relations=[{"left": "n", "right": "k", "op": "ne"}])
    assert project_simple_v2(related) is None


# ---- 1, 2, 3: record blocks: column order/distinctness, row order, row relations ---------------

def records(name, count, columns, **extra):
    cols = [{"name": c[0], "kind": "int", "min": c[1], "max": c[2], **(c[3] if len(c) > 3 else {})} for c in columns]
    return {"name": name, "kind": "records", "min": min(c["min"] for c in cols), "max": max(c["max"] for c in cols),
            "count_from": count, "columns": cols, **extra}


def test_record_rows_strictly_increasing():
    # "n lines h m (0 <= h <= 23, 0 <= m <= 59); the times are given in increasing order".
    m = manifest(scalars("n", low=1, high=100) + [records("times", "n", [("h", 0, 23), ("m", 0, 59)], sorted=True, unique=True)],
                 [["n"], ["times"]])
    legal(m, "3\n0 5\n0 6\n1 0\n")
    illegal(m, "2\n0 5\n0 5\n")
    illegal(m, "2\n1 0\n0 59\n")
    check = lambda c: all(a < b for a, b in zip(c["times"], c["times"][1:]))
    exercise(m, check)
    shrinks_legally(m, construct(m, 1, "varied"), check)


def test_record_column_sorted_distinct():
    # "q lines t k d; tasks in chronological order and in distinct seconds; 1 <= k <= n".
    m = manifest(scalars("n", low=1, high=100) + scalars("q", low=1, high=50)
                 + [records("tasks", "q", [("t", 1, 10**6, {"sorted": True, "unique": True}), ("k", 1, 100, {"max_from": "n"}), ("d", 1, 1000)])],
                 [["n", "q"], ["tasks"]])
    legal(m, "5 2\n1 5 7\n3 1 1\n")
    illegal(m, "5 2\n3 5 7\n3 1 1\n")
    illegal(m, "5 2\n4 5 7\n3 1 1\n")
    illegal(m, "5 1\n1 6 7\n")
    check = lambda c: all(a[0] < b[0] for a, b in zip(c["tasks"], c["tasks"][1:])) and all(r[1] <= c["n"] for r in c["tasks"])
    exercise(m, check)
    shrinks_legally(m, construct(m, 2, "varied"), check)


def test_record_row_relation_and_bounds():
    # "q lines l r (1 <= l <= r <= n)".
    m = manifest(scalars("n", "q", low=1, high=40)
                 + [records("qs", "q", [("l", 1, 40, {"max_from": "n"}), ("r", 1, 40, {"max_from": "n"})],
                            relations=[{"left": "l", "right": "r", "op": "le"}])],
                 [["n", "q"], ["qs"]])
    legal(m, "5 2\n1 5\n3 3\n")
    illegal(m, "5 1\n4 3\n")
    illegal(m, "5 1\n1 6\n")
    check = lambda c: all(1 <= l <= r <= c["n"] for l, r in c["qs"])
    exercise(m, check)
    shrinks_legally(m, construct(m, 5, "varied"), check)


def test_record_order_validation_rejects_unprovable_or_mixed():
    too_many = manifest(scalars("n", low=1, high=30) + [records("p", "n", [("x", 1, 5, {"unique": True})])], [["n"], ["p"]])
    with pytest.raises(ValueError):
        validate_manifest(too_many)
    rows = manifest(scalars("n", low=1, high=30) + [records("p", "n", [("x", 1, 2), ("y", 1, 2)], unique=True)], [["n"], ["p"]])
    with pytest.raises(ValueError):
        validate_manifest(rows)
    mixed = manifest(scalars("n", low=1, high=3) + [records("p", "n", [("x", 1, 9, {"sorted": True}), ("y", 1, 9)],
                                                           relations=[{"left": "x", "right": "y", "op": "le"}])], [["n"], ["p"]])
    with pytest.raises(ValueError):
        validate_manifest(mixed)
    backwards = manifest(scalars("n", low=1, high=3) + [records("p", "n", [("x", 1, 9), ("y", 1, 9)],
                                                               relations=[{"left": "y", "right": "x", "op": "le"}])], [["n"], ["p"]])
    with pytest.raises(ValueError):
        validate_manifest(backwards)
    empty = manifest(scalars("n", low=1, high=3) + [records("p", "n", [("x", 5, 9), ("y", 1, 4)],
                                                           relations=[{"left": "x", "right": "y", "op": "le"}])], [["n"], ["p"]])
    with pytest.raises(ValueError):
        validate_manifest(empty)


def test_record_chain_with_possibly_empty_block():
    # "1 <= n <= 50, 0 <= m <= 100; m lines x y (1 <= x < y <= n)": n = 1 is legal only with m = 0.
    # Checker 6: a block that may be empty never narrows n for every input, so this is not admitted
    # (no generation plan can condition on m); with at least one row it is, and n = 1 is never drawn.
    def chain(m_low):
        return manifest(scalars("n", low=1, high=50) + scalars("m", low=m_low, high=100)
                        + [records("p", "m", [("x", 1, 50), ("y", 1, 50, {"max_from": "n"})],
                                   relations=[{"left": "x", "right": "y", "op": "lt"}])],
                        [["n", "m"], ["p"]])
    with pytest.raises(ValueError):
        validate_manifest(chain(0))
    m = chain(1)
    illegal(m, "1 1\n1 1\n")
    illegal(m, "3 1\n2 2\n")
    legal(m, "3 2\n1 3\n2 3\n")
    exercise(m, lambda c: all(1 <= x < y <= c["n"] for x, y in c["p"]))
    # Boundary judgement uses the declared bounds, not the plan's narrowing (n >= 2).
    from algoxray.v4_preparation_quality import extent_matches
    assert not extent_matches(m, construct(m, 1, "minimum"), "minimum")


def test_plain_records_generation_unchanged():
    """A block without R7 attributes draws exactly as before (same rng sequence)."""
    from algoxray.v4_domain_runtime import DomainRuntime, construct as construct_domain
    m = manifest(scalars("n", low=1, high=6) + [records("p", "n", [("x", 1, 9), ("y", 1, 9)])], [["n"], ["p"]])
    validate_manifest(m)
    rng = random.Random(11)
    case = construct_domain(DomainRuntime(m), rng, "varied")
    rng2 = random.Random(11)
    n = rng2.randint(1, 6)
    assert case["n"] == n and case["p"] == [[rng2.randint(1, 9), rng2.randint(1, 9)] for _ in range(n)]


# ---- 6: element value sets; 7: exact character counts -----------------------------------------

def test_allowed_value_set_and_nonzero_existence():
    # "14 integers (0 <= a_i <= 10^9); each a_i is either zero or odd; at least one a_i is positive".
    a = {"name": "a", "kind": "ints", "min": 0, "max": 10**9, "length": 14, "allowed": {"mod": 2, "residues": [1], "values": [0]}}
    m = manifest([a], [["a"]], constraints=[{"ge": [{"max_of": "a"}, 1]}])
    legal(m, " ".join(["0"] * 13 + ["7"]) + "\n")
    illegal(m, " ".join(["0"] * 13 + ["2"]) + "\n")
    illegal(m, " ".join(["0"] * 14) + "\n")
    check = lambda c: all(x == 0 or x % 2 == 1 for x in c["a"]) and max(c["a"]) >= 1
    exercise(m, check, seeds=6)
    shrinks_legally(m, construct(m, 4, "varied"), check)


def test_allowed_validation():
    base = {"name": "a", "kind": "ints", "min": 0, "max": 9, "length": 3}
    for bad in ({"mod": 2}, {"residues": [1]}, {"mod": 2, "residues": [0, 1]}, {"mod": 1, "residues": [0]},
                {"values": [10]}, {"values": []}, {"mod": 2, "residues": [2]}, {"other": 1}):
        with pytest.raises(ValueError):
            validate_manifest(manifest([{**base, "allowed": bad}], [["a"]]))
    with pytest.raises(ValueError):  # no odd value in 2..2
        validate_manifest(manifest([{**base, "min": 2, "max": 2, "allowed": {"mod": 2, "residues": [1]}}], [["a"]]))
    with pytest.raises(ValueError):  # unique lists are not combined with value sets
        validate_manifest(manifest([{**base, "unique": True, "allowed": {"mod": 2, "residues": [1]}}], [["a"]]))
    # Bounds that follow an earlier integer must always leave room for every residue.
    tight = manifest(scalars("n", low=0, high=9) + [{**base, "max_from": "n", "allowed": {"mod": 3, "residues": [2]}}], [["n"], ["a"]])
    with pytest.raises(ValueError):
        validate_manifest(tight)
    roomy = manifest(scalars("n", low=5, high=9) + [{**base, "max_from": "n", "allowed": {"mod": 3, "residues": [2]}}], [["n"], ["a"]])
    exercise(roomy, lambda c: all(x % 3 == 2 and x <= c["n"] for x in c["a"]), seeds=4)


def test_char_counts_exact():
    # "n (2 <= n <= 100); a string of length n over '.', '#', 'G', 'T'; 'G' and 'T' appear exactly once".
    line = {"name": "s", "kind": "word", "min": 2, "max": 100, "alphabet": ".#GT", "length_from": "n", "char_counts": {"G": 1, "T": 1}}
    m = manifest(scalars("n", low=2, high=100) + [line], [["n"], ["s"]])
    legal(m, "4\n.G#T\n")
    legal(m, "2\nTG\n")
    illegal(m, "4\nGG.T\n")
    illegal(m, "4\n.G#.\n")
    check = lambda c: c["s"].count("G") == 1 and c["s"].count("T") == 1 and len(c["s"]) == c["n"]
    exercise(m, check)
    shrinks_legally(m, construct(m, 9, "varied"), check)


def test_char_counts_validation():
    line = {"name": "s", "kind": "word", "min": 1, "max": 5, "alphabet": "GT"}
    for bad in ({"X": 1}, {"G": -1}, {"GT": 1}, {}):
        with pytest.raises(ValueError):
            validate_manifest(manifest([{**line, "char_counts": bad}], [["s"]]))
    with pytest.raises(ValueError):  # length 1 cannot hold one G and one T
        validate_manifest(manifest([{**line, "char_counts": {"G": 1, "T": 1}}], [["s"]]))
    with pytest.raises(ValueError):  # longer words would need a third character
        validate_manifest(manifest([{**line, "min": 2, "char_counts": {"G": 1, "T": 1}}], [["s"]]))


# ---- the dynamic path: source rules, citations and clause coverage of the new kinds ---------------

from algoxray.problem_engine_v3 import compile_ir  # noqa: E402


def ev(field, attribute, quote):
    return {"field": field, "attribute": attribute, "quote": quote}


def ir(rows, evidence, **extra):
    return {"rows": rows, "output": {"policy": "tokens"}, "evidence": evidence,
            "unresolved": ["The statement does not provide any further input constraints."], **extra}


def unmapped(draft):
    return draft["compiler"]["clause_coverage"]["unmapped"]


DISTINCT = ("Input\nThe only line contains four distinct integers a, b, c, d (0 ≤ a, b, c, d ≤ 100).\n"
            "Output\nPrint one integer.\n")


def test_distinct_scalars_get_ne_relations_and_map():
    q = "0 ≤ a, b, c, d ≤ 100"
    rows = [[{"name": x, "kind": "int", "min": 0, "max": 100} for x in "abcd"]]
    draft = compile_ir(DISTINCT, ir(rows, [ev(x, a, q) for x in "abcd" for a in ("min", "max")]))
    rel = draft["manifest"]["relations"]
    assert sorted((r["left"], r["right"]) for r in rel if r["op"] == "ne") == [(x, y) for i, x in enumerate("abcd") for y in "abcd"[i + 1:]]
    assert unmapped(draft) == [] and draft["compiler"]["status"] == "draft_validated"
    with pytest.raises(ValueError):
        parse_stdin(draft["manifest"], "1 2 3 1\n")
    # Without the word nothing is added, and "not necessarily distinct" adds nothing either.
    for text in (DISTINCT.replace("distinct ", ""), DISTINCT.replace("four distinct integers", "four (not necessarily distinct) integers")):
        assert not compile_ir(text, ir(rows, [ev(x, a, q) for x in "abcd" for a in ("min", "max")]))["manifest"].get("relations")


OFFSET = ("Input\nThe only line contains two integers n and k (1 ≤ n ≤ 2000, 0 ≤ k ≤ n - 1).\nOutput\nPrint one integer.\n")


def test_offset_relation_replaces_a_wider_model_relation():
    q = "1 ≤ n ≤ 2000, 0 ≤ k ≤ n - 1"
    rows = [[{"name": "n", "kind": "int", "min": 1, "max": 2000}, {"name": "k", "kind": "int", "min": 0, "max": 1999}]]
    evidence = [ev("n", "min", q), ev("n", "max", q), ev("k", "min", q), ev("k", "max", q)]
    draft = compile_ir(OFFSET, ir(rows, evidence, relations=[{"left": "n", "right": "k", "op": "ge"}]))
    assert draft["manifest"]["relations"] == [{"left": "n", "op": "ge", "right": "k", "offset": -1}]
    assert unmapped(draft) == [] and draft["compiler"]["status"] == "draft_validated"
    with pytest.raises(ValueError):
        parse_stdin(draft["manifest"], "5 5\n")
    # Coverage itself never maps "k <= n - 1" to a relation without the constant.
    from algoxray.v4_clause_coverage import clause_coverage
    from algoxray.v4_draft_review import review_draft
    m = {**draft["manifest"], "relations": [{"left": "n", "right": "k", "op": "ge"}]}
    checks = review_draft(OFFSET, m, evidence, [])["checks"]
    assert clause_coverage(OFFSET, m, evidence, checks)["unmapped"] == ["0 ≤ k ≤ n - 1"]


EXPRESSION = ("Input\nThe first line contains t (1 ≤ t ≤ 100). Each of the next t lines contains four integers a, b, n, m "
              "(0 ≤ a, b, n, m ≤ 10^18, n + m ≠ 0).\nOutput\nPrint t lines.\n")
RATIO = ("Input\nThe only line contains three integers y, k, n (1 ≤ y, k, n ≤ 10^9; $$$\\frac{n}{k}$$$ $$$\\le 10^5$$$).\n"
         "Output\nPrint one integer.\n")


def test_expression_clauses_need_an_exact_constraint():
    # Coverage alone: without a constraint the clause is unmapped (it is never a field bound).
    from algoxray.v4_clause_coverage import clause_coverage
    from algoxray.v4_draft_review import review_draft
    q = "0 ≤ a, b, n, m ≤ 10^18"
    rows = [[{"name": x, "kind": "int", "min": 0, "max": 10**18} for x in ("a", "b", "n", "m")]]
    evidence = [ev(x, a, q) for x in ("a", "b", "n", "m") for a in ("min", "max")]
    rep = {"min": 1, "max": 100, "quote": "1 ≤ t ≤ 100"}
    plain = manifest(rows[0], [["a", "b", "n", "m"]], repeat={"min": 1, "max": 100})
    checks = review_draft(EXPRESSION, plain, evidence, [])["checks"]
    assert clause_coverage(EXPRESSION, plain, evidence, checks)["unmapped"] == ["n + m ≠ 0"]
    # The compiler reads the comparison into the exact constraint it writes.
    draft = compile_ir(EXPRESSION, ir(rows, evidence, repeat=rep))
    assert draft["manifest"]["constraints"] == [{"ne": [{"add": [{"ref": "n"}, {"ref": "m"}]}, 0]}] and unmapped(draft) == []
    constraint = {"predicate": {"ne": [{"add": [{"ref": "n"}, {"ref": "m"}]}, 0]}, "quote": "n + m ≠ 0"}
    draft = compile_ir(EXPRESSION, ir(rows, evidence, repeat=rep, constraints=[constraint]))
    assert unmapped(draft) == [] and len(draft["manifest"]["constraints"]) == 1
    with pytest.raises(ValueError):
        parse_stdin(draft["manifest"], "1\n1 1 0 0\n")
    q = "1 ≤ y, k, n ≤ 10^9"
    rows = [[{"name": x, "kind": "int", "min": 1, "max": 10**9} for x in ("y", "k", "n")]]
    evidence = [ev(x, a, q) for x in ("y", "k", "n") for a in ("min", "max")]
    plain = manifest(rows[0], [["y", "k", "n"]])
    checks = review_draft(RATIO, plain, evidence, [])["checks"]
    assert len(clause_coverage(RATIO, plain, evidence, checks)["unmapped"]) == 1
    draft = compile_ir(RATIO, ir(rows, evidence))
    assert draft["manifest"]["constraints"] == [{"le": [{"ratio": [{"ref": "n"}, {"ref": "k"}]}, 100000]}] and unmapped(draft) == []
    ratio = {"predicate": {"le": [{"ratio": [{"ref": "n"}, {"ref": "k"}]}, 100000]}, "quote": "$$$\\frac{n}{k}$$$ $$$\\le 10^5$$$"}
    draft = compile_ir(RATIO, ir(rows, evidence, constraints=[ratio]))
    assert unmapped(draft) == [] and not any("Unverified guarantee evidence" in b for b in draft["compiler"]["blockers"])
    with pytest.raises(ValueError):
        parse_stdin(draft["manifest"], "1 1 1000000000\n")


def test_expression_reader_is_exact_and_narrow():
    from algoxray.v4_auto_cite import _expression
    s = {"n", "m", "k", "a", "b"}
    assert _expression("n + m", s) == {"add": [{"ref": "n"}, {"ref": "m"}]}
    assert _expression("n/k", s) == {"ratio": [{"ref": "n"}, {"ref": "k"}]}
    assert _expression("2·10^5", s) == 200000
    assert _expression("(a - b)·k", s) == {"mul": [{"sub": [{"ref": "a"}, {"ref": "b"}]}, {"ref": "k"}]}
    for bad in ("n/k/m", "x + 1", "2n", "n^2", "a_i + 1", "(n/k)·m"):
        assert _expression(bad, s) is None, bad


STONES = ("Input\nThe only line contains 14 integers a_1, a_2, ..., a_14 (0 ≤ a_i ≤ 10^9).\n"
          "It is guaranteed that each a_i is either zero or odd.\nOutput\nPrint one integer.\n")
CELLS = ("Input\nThe first line contains an integer n (2 ≤ n ≤ 100).\nThe second line contains a string s of length n "
         "consisting of characters '.', '#', 'G' and 'T'. It is guaranteed that characters 'G' and 'T' appear in this line exactly once.\n"
         "Output\nPrint YES or NO.\n")


def test_value_set_and_char_counts_from_the_source():
    q = "0 ≤ a_i ≤ 10^9"
    rows = [[{"name": "a", "kind": "ints", "min": 0, "max": 10**9, "length": 14}]]
    draft = compile_ir(STONES, ir(rows, [ev("a", "min", q), ev("a", "max", q), ev("a", "length", "14 integers")]))
    assert draft["manifest"]["fields"][0]["allowed"] == {"mod": 2, "residues": [1], "values": [0]}
    assert unmapped(draft) == [] and draft["compiler"]["status"] == "draft_validated"
    with pytest.raises(ValueError):
        parse_stdin(draft["manifest"], " ".join(["2"] * 14) + "\n")
    rows = [[{"name": "n", "kind": "int", "min": 2, "max": 100}],
            [{"name": "s", "kind": "word", "min": 2, "max": 100, "alphabet": ".#GT", "length_from": "n"}]]
    evidence = [ev("n", "min", "2 ≤ n ≤ 100"), ev("n", "max", "2 ≤ n ≤ 100"), ev("s", "length_from", "a string s of length n"),
                ev("s", "alphabet", "consisting of characters '.', '#', 'G' and 'T'")]
    draft = compile_ir(CELLS, ir(rows, evidence))
    assert draft["manifest"]["fields"][1]["char_counts"] == {"G": 1, "T": 1}
    assert unmapped(draft) == []
    with pytest.raises(ValueError):
        parse_stdin(draft["manifest"], "3\nGT.\nX\n")
    with pytest.raises(ValueError):
        parse_stdin(draft["manifest"], "3\nGG.\n")


TIMES = ("Input\nThe first line contains an integer n (1 ≤ n ≤ 100). Each of the next n lines contains two integers h and m "
         "(0 ≤ h ≤ 23, 0 ≤ m ≤ 59) — the time, in hours and minutes. These times are given in increasing order.\nOutput\nPrint one integer.\n")
QUERIES = ("Input\nThe first line contains two integers n and q (1 ≤ n, q ≤ 1000). Each of the next q lines contains two integers "
           "l_i and r_i (1 ≤ l_i ≤ r_i ≤ n).\nOutput\nPrint q lines.\n")


def test_record_order_and_row_relations_map_their_clauses():
    block = {"name": "times", "kind": "records", "min": 0, "max": 59, "count_from": "n", "sorted": True, "unique": True,
             "columns": [{"name": "h", "kind": "int", "min": 0, "max": 23}, {"name": "m", "kind": "int", "min": 0, "max": 59}]}
    rows = [[{"name": "n", "kind": "int", "min": 1, "max": 100}], [block]]
    evidence = [ev("n", "min", "1 ≤ n ≤ 100"), ev("n", "max", "1 ≤ n ≤ 100"), ev("h", "min", "0 ≤ h ≤ 23"), ev("h", "max", "0 ≤ h ≤ 23"),
                ev("m", "min", "0 ≤ m ≤ 59"), ev("m", "max", "0 ≤ m ≤ 59"), ev("times", "count_from", "Each of the next n lines")]
    draft = compile_ir(TIMES, ir(rows, evidence))
    assert unmapped(draft) == [] and draft["compiler"]["status"] == "draft_validated"
    with pytest.raises(ValueError):
        parse_stdin(draft["manifest"], "2\n1 5\n1 5\n")
    unordered = {k: v for k, v in block.items() if k not in ("sorted", "unique")}
    # The source rule reads the order sentence about every column as the order of whole rows.
    draft = compile_ir(TIMES, ir([rows[0], [unordered]], evidence))
    assert draft["manifest"]["fields"][1].get("sorted") and draft["manifest"]["fields"][1].get("unique") and unmapped(draft) == []
    for words in ("are given in non-decreasing order", "are not given in increasing order"):
        draft = compile_ir(TIMES.replace("are given in increasing order", words), ir([rows[0], [unordered]], evidence))
        assert not draft["manifest"]["fields"][1].get("unique")
    q = "1 ≤ l_i ≤ r_i ≤ n"
    block = {"name": "qs", "kind": "records", "min": 1, "max": 1000, "count_from": "q",
             "columns": [{"name": "l", "kind": "int", "min": 1, "max": 1000, "max_from": "n"},
                         {"name": "r", "kind": "int", "min": 1, "max": 1000, "max_from": "n"}],
             "relations": [{"left": "l", "right": "r", "op": "le"}]}
    rows = [[{"name": "n", "kind": "int", "min": 1, "max": 1000}, {"name": "q", "kind": "int", "min": 1, "max": 1000}], [block]]
    evidence = [ev(x, a, "1 ≤ n, q ≤ 1000") for x in "nq" for a in ("min", "max")] + [
        ev(c, a, q) for c in "lr" for a in ("min", "max")] + [ev("qs", "count_from", "Each of the next q lines")]
    draft = compile_ir(QUERIES, ir(rows, evidence))
    assert unmapped(draft) == [] and draft["compiler"]["status"] == "draft_validated"
    with pytest.raises(ValueError):
        parse_stdin(draft["manifest"], "5 1\n4 3\n")
    loose = {**block}
    loose.pop("relations")
    # The source rule restores the row relation the chain states; coverage alone would not map it.
    draft = compile_ir(QUERIES, ir([rows[0], [loose]], evidence))
    assert draft["manifest"]["fields"][2]["relations"] == [{"left": "l", "op": "le", "right": "r"}] and unmapped(draft) == []
    from algoxray.v4_clause_coverage import clause_coverage
    from algoxray.v4_draft_review import review_draft
    m = {**draft["manifest"], "fields": draft["manifest"]["fields"][:2] + [loose]}
    checks = review_draft(QUERIES, m, evidence, [])["checks"]
    assert clause_coverage(QUERIES, m, evidence, checks)["unmapped"] == ["1 ≤ l_i ≤ r_i ≤ n"]


def test_single_character_choices_of_a_longer_word_are_its_alphabet():
    rows = [[{"name": "n", "kind": "int", "min": 2, "max": 100}],
            [{"name": "s", "kind": "word", "min": 2, "max": 100, "choices": ["G", "T", ".", "#"]}]]
    evidence = [ev("n", "min", "2 ≤ n ≤ 100"), ev("n", "max", "2 ≤ n ≤ 100"), ev("s", "choices", "consisting of characters '.', '#', 'G' and 'T'")]
    intake = {"samples": [{"stdin": "4\n.G#T", "stdout": "YES"}]}
    draft = compile_ir(CELLS, ir(rows, evidence), intake)
    s = draft["manifest"]["fields"][1]
    assert s["alphabet"] == "GT.#" and "choices" not in s and s["length_from"] == "n" and s["char_counts"] == {"G": 1, "T": 1}
    assert unmapped(draft) == []


def test_side_by_side_lists_of_one_count_become_record_columns():
    # The model writes "l" and "r" as two lists of length q on one line; every sample has q lines "l r".
    rows = [[{"name": "n", "kind": "int", "min": 1, "max": 1000}, {"name": "q", "kind": "int", "min": 1, "max": 1000}],
            [{"name": "l", "kind": "ints", "min": 1, "max": 1000, "length_from": "q"}, {"name": "r", "kind": "ints", "min": 1, "max": 1000, "length_from": "q"}]]
    evidence = [ev(x, a, "1 ≤ n, q ≤ 1000") for x in "nq" for a in ("min", "max")] + [ev(c, a, "1 ≤ l_i ≤ r_i ≤ n") for c in "lr" for a in ("min", "max")]
    intake = {"samples": [{"stdin": "5 2\n1 3\n2 5", "stdout": "1\n2"}]}
    draft = compile_ir(QUERIES, ir(rows, evidence), intake)
    block = next(f for f in draft["manifest"]["fields"] if f["kind"] == "records")
    assert [c["name"] for c in block["columns"]] == ["l", "r"] and block["relations"] == [{"left": "l", "op": "le", "right": "r"}]
    assert all(c.get("max_from") == "n" for c in block["columns"]) and unmapped(draft) == []
    with pytest.raises(ValueError):
        parse_stdin(draft["manifest"], "5 1\n3 2\n")


def test_unstated_guarantees_copied_from_examples_are_removed():
    # A draft copies "allowed", "char_counts", "ne" and row order into a statement that says none of them.
    statement = ("Input\nThe first line contains n (2 ≤ n ≤ 10). The second line contains n integers a_i (1 ≤ a_i ≤ 9). "
                 "The third line contains a string s of length n of letters G and T. The next n lines contain x and y (1 ≤ x, y ≤ 9).\n"
                 "Output\nPrint one integer.\n")
    block = {"name": "p", "kind": "records", "min": 1, "max": 9, "count_from": "n", "sorted": True, "unique": True,
             "columns": [{"name": "x", "kind": "int", "min": 1, "max": 9, "unique": True}, {"name": "y", "kind": "int", "min": 1, "max": 9}]}
    rows = [[{"name": "n", "kind": "int", "min": 2, "max": 10}, {"name": "k", "kind": "int", "min": 1, "max": 9}],
            [{"name": "a", "kind": "ints", "min": 1, "max": 9, "length_from": "n", "allowed": {"mod": 2, "residues": [1]}}],
            [{"name": "s", "kind": "word", "min": 2, "max": 10, "alphabet": "GT", "length_from": "n", "char_counts": {"G": 1, "T": 1}}],
            [block]]
    draft = compile_ir(statement, ir(rows, [], relations=[{"left": "n", "right": "k", "op": "ne"}]))
    m = draft["manifest"]
    assert "allowed" not in m["fields"][2] and "char_counts" not in m["fields"][3] and not m.get("relations")
    assert not any(m["fields"][4].get(k) for k in ("sorted", "unique")) and not m["fields"][4]["columns"][0].get("unique")
    assert sum("no source sentence states" in n for n in draft["compiler"]["canonicalization"]) == 6


# ---- checker round (r7/constraints rejected at c2e56aa): the checker's exact phrasings ---------

def checked(statement, rows, evidence, legal_inputs=(), illegal_inputs=(), samples=None, **extra):
    """Compile; a validated draft must accept every legal input and reject every illegal one."""
    d = compile_ir(statement, ir(rows, evidence, **extra), {"samples": samples} if samples else None)
    if d["compiler"]["status"] == "draft_validated":
        for s in legal_inputs:
            legal(d["manifest"], s)
        for s in illegal_inputs:
            illegal(d["manifest"], s)
    return d


LIST_A = "Input\nThe first line contains an integer n (1 ≤ n ≤ 100). The second line contains n integers a_1, a_2, ..., a_n (%s). %s\nOutput\nPrint one integer.\n"


def list_a(lo, hi, bound):
    rows = [[{"name": "n", "kind": "int", "min": 1, "max": 100}], [{"name": "a", "kind": "ints", "min": lo, "max": hi, "length_from": "n"}]]
    evd = [ev("n", "min", "1 ≤ n ≤ 100"), ev("n", "max", "1 ≤ n ≤ 100"), ev("a", "min", bound), ev("a", "max", bound),
           ev("a", "length_from", "The second line contains n integers a_1, a_2, ..., a_n")]
    return rows, evd


def test_checker_1_value_sets_read_the_whole_disjunction():
    from algoxray.v4_clause_coverage import element_set
    # A conditional/descriptive sentence is no guarantee: no value set, ever (also with an even sample).
    rows, evd = list_a(1, 100, "1 ≤ a_i ≤ 100")
    s = LIST_A % ("1 ≤ a_i ≤ 100", "If a_i is odd, the i-th cake is sweet.")
    d = checked(s, rows, evd, ["2\n2 4\n"], samples=[{"stdin": "2\n1 2\n", "stdout": "1"}])
    assert "allowed" not in d["manifest"]["fields"][1]
    # "either zero or one" is {0, 1}, never {0}; "zero or positive" is a range, never a value set.
    rows, evd = list_a(0, 1, "0 ≤ a_i ≤ 1")
    for clause in ("Each a_i is either zero or one.", "Each a_i is either 0 or 1."):
        d = checked(LIST_A % ("0 ≤ a_i ≤ 1", clause), rows, evd, ["2\n1 0\n"])
        assert d["manifest"]["fields"][1].get("allowed", {"values": [0, 1]}) == {"values": [0, 1]}
    rows, evd = list_a(0, 100, "0 ≤ a_i ≤ 100")
    d = checked(LIST_A % ("0 ≤ a_i ≤ 100", "a_i is zero or positive."), rows, evd, ["2\n5 0\n"])
    assert "allowed" not in d["manifest"]["fields"][1]
    assert element_set("each a_i is either zero or odd") == ("a_i", {"mod": 2, "residues": [1], "values": [0]})
    for text in ("if a_i is odd", "each a_i is zero or positive", "a_i is odd", "each a_i is odd or even",
                 "each a_i is either zero or prime", "the number of i such that a_i is odd"):
        assert element_set(text) is None, text


def test_checker_2_shifted_index_is_never_a_row_relation():
    block = {"name": "rows", "kind": "records", "min": 1, "max": 1000, "count_from": "k",
             "columns": [{"name": "l", "kind": "int", "min": 1, "max": 1000, "max_from": "n"}, {"name": "r", "kind": "int", "min": 1, "max": 1000, "max_from": "n"}]}
    rows = [[{"name": "n", "kind": "int", "min": 1, "max": 1000}, {"name": "k", "kind": "int", "min": 1, "max": 100}], [block]]
    evd = [ev("n", "min", "1 ≤ n ≤ 1000"), ev("n", "max", "1 ≤ n ≤ 1000"), ev("k", "min", "1 ≤ k ≤ 100"), ev("k", "max", "1 ≤ k ≤ 100")]
    s = ("Input\nThe first line contains two integers n and k (1 ≤ n ≤ 1000, 1 ≤ k ≤ 100). Each of the next k lines contains two integers l_i and r_i "
         "(1 ≤ l_i, r_i ≤ n). It is guaranteed that r_i < l_{i+1} for 1 ≤ i < k.\nOutput\nPrint one integer.\n")
    d = checked(s, rows, evd, ["10 2\n5 1\n3 4\n", "10 2\n1 2\n3 4\n"], ["10 2\n1 5\n3 4\n"])
    assert not d["manifest"]["fields"][2].get("relations") and d["compiler"]["status"] == "needs_review"


def test_checker_3_whole_rows_only_when_the_rows_are_the_ordered_noun():
    block = {"name": "rows", "kind": "records", "min": 1, "max": 1000, "count_from": "n",
             "columns": [{"name": "t", "kind": "int", "min": 1, "max": 1000}, {"name": "v", "kind": "int", "min": 1, "max": 1000}]}
    rows = [[{"name": "n", "kind": "int", "min": 1, "max": 100}], [block]]
    evd = [ev("n", "min", "1 ≤ n ≤ 100"), ev("n", "max", "1 ≤ n ≤ 100"), ev("t", "min", "1 ≤ t_i ≤ 1000"), ev("t", "max", "1 ≤ t_i ≤ 1000"),
           ev("v", "min", "1 ≤ v_i ≤ 1000"), ev("v", "max", "1 ≤ v_i ≤ 1000")]
    s = ("Input\nThe first line contains an integer n (1 ≤ n ≤ 100). Each of the next n lines contains two integers t_i and v_i "
         "(1 ≤ t_i ≤ 1000, 1 ≤ v_i ≤ 1000) — the moment and the value of the i-th measurement. The measurements are given in increasing order.\n"
         "Output\nPrint one integer.\n")
    d = checked(s, rows, evd, ["2\n1 9\n2 1\n"], ["2\n1 5\n1 6\n", "2\n2 5\n1 6\n"])
    assert not d["manifest"]["fields"][1].get("sorted") and d["compiler"]["status"] == "needs_review"
    d = checked(s.replace("The measurements are given", "The moments t_i are given"), rows, evd, ["2\n1 9\n2 1\n"], ["2\n1 5\n1 6\n", "2\n2 5\n1 6\n"])
    t = d["manifest"]["fields"][1]["columns"][0]
    assert t.get("sorted") and t.get("unique") and not d["manifest"]["fields"][1].get("sorted")


def test_checker_4_char_counts_bound_to_their_own_phrase():
    from algoxray.v4_clause_coverage import stated_counts
    assert stated_counts("It is guaranteed that exactly one character is 'B' and that '.' marks an empty cell.") == {"B": 1}
    assert stated_counts("It is guaranteed that s contains exactly two characters 'G' and one character 'T'.") is None
    assert stated_counts("It's guaranteed that characters 'G' and 'T' appear in this line exactly once.") == {"G": 1, "T": 1}
    rows = [[{"name": "n", "kind": "int", "min": 3, "max": 100}], [{"name": "s", "kind": "word", "min": 3, "max": 100, "alphabet": ".GT", "length_from": "n"}]]
    evd = [ev("n", "min", "3 ≤ n ≤ 100"), ev("n", "max", "3 ≤ n ≤ 100"), ev("s", "length_from", "a string s of length n"),
           ev("s", "alphabet", "consisting of characters '.', 'G' and 'T'")]
    s = ("Input\nThe first line contains an integer n (3 ≤ n ≤ 100). The second line contains a string s of length n consisting of characters '.', 'G' and 'T'. "
         "It is guaranteed that s contains exactly two characters 'G' and one character 'T'.\nOutput\nPrint YES or NO.\n")
    d = checked(s, rows, evd, ["3\nGGT\n"], ["4\nGGTT\n"])
    assert "char_counts" not in d["manifest"]["fields"][1] and d["compiler"]["status"] == "needs_review"
    rows = [[{"name": "n", "kind": "int", "min": 2, "max": 100}], [{"name": "s", "kind": "word", "min": 2, "max": 100, "alphabet": ".WB", "length_from": "n"}]]
    evd = [ev("n", "min", "2 ≤ n ≤ 100"), ev("n", "max", "2 ≤ n ≤ 100"), ev("s", "length_from", "a string s of length n"),
           ev("s", "alphabet", "consisting of characters '.', 'W' and 'B'")]
    s = ("Input\nThe first line contains an integer n (2 ≤ n ≤ 100). The second line contains a string s of length n consisting of characters '.', 'W' and 'B'. "
         "It is guaranteed that exactly one character is 'B' and that '.' marks an empty cell.\nOutput\nPrint YES or NO.\n")
    d = checked(s, rows, evd, ["3\nB..\n", "2\nBW\n"], ["3\nBB.\n", "3\n..W\n"])
    assert d["manifest"]["fields"][1].get("char_counts") in (None, {"B": 1})


ABC = "Input\nThe only line contains three integers a, b, c (1 ≤ a, b, c ≤ 1000, %s).\nOutput\nPrint one integer.\n"
ABC_ROWS = [[{"name": x, "kind": "int", "min": 1, "max": 1000} for x in ("a", "b", "c")]]
ABC_EV = [ev(x, y, "1 ≤ a, b, c ≤ 1000") for x in "abc" for y in ("min", "max")]


def test_checker_5_unsatisfiable_by_generation_stays_a_blocker_not_a_failure():
    d = checked(ABC % "a·b - c ≤ 7", ABC_ROWS, ABC_EV, ["3 3 2\n"], ["3 3 1\n"])
    assert d["compiler"]["status"] in ("needs_review", "draft_validated")
    # The other arithmetic forms are read exactly (a - (b - c), a - b - c), a/b/c is left blocking.
    checked(ABC % "a - b - c ≥ 0", ABC_ROWS, ABC_EV, ["10 5 5\n"], ["10 6 5\n", "10 5 6\n"])
    checked(ABC % "a - (b - c) ≤ 7", ABC_ROWS, ABC_EV, ["10 5 2\n", "10 5 1\n"], ["10 1 1\n"])
    assert checked(ABC % "a/b/c ≤ 2", ABC_ROWS, ABC_EV)["compiler"]["status"] == "needs_review"
    nk = [[{"name": x, "kind": "int", "min": 1, "max": 1000} for x in ("n", "k")]]
    checked("Input\nThe only line contains two integers n and k (1 ≤ n, k ≤ 1000, n - k ≥ 2).\nOutput\nPrint one integer.\n", nk,
            [ev(x, y, "1 ≤ n, k ≤ 1000") for x in "nk" for y in ("min", "max")], ["5 3\n"], ["5 4\n"])


def test_checker_7_stated_ne_and_written_column_order_are_kept():
    ab = [[{"name": "a", "kind": "int", "min": 1, "max": 100}, {"name": "b", "kind": "int", "min": 1, "max": 100}]]
    evd = [ev(x, y, "1 ≤ a, b ≤ 100") for x in "ab" for y in ("min", "max")]
    for s in ("Input\nThe only line contains two integers a and b (1 ≤ a, b ≤ 100, a != b).\nOutput\nPrint one integer.\n",
              "Input\nThe only line contains two integers a and b (1 ≤ a, b ≤ 100). It is guaranteed that a is not equal to b.\nOutput\nPrint one integer.\n"):
        d = checked(s, ab, evd, ["5 6\n"], ["5 5\n"], relations=[{"left": "a", "right": "b", "op": "ne"}])
        assert {"left": "a", "right": "b", "op": "ne"} in d["manifest"].get("relations", [])
    block = {"name": "rows", "kind": "records", "min": 1, "max": 1000, "count_from": "n",
             "columns": [{"name": "x", "kind": "int", "min": 1, "max": 1000, "sorted": True, "unique": True}, {"name": "y", "kind": "int", "min": 1, "max": 1000}]}
    s = ("Input\nThe first line contains an integer n (1 ≤ n ≤ 100). Each of the next n lines contains two integers x_i and y_i "
         "(1 ≤ x_i, y_i ≤ 1000). It is guaranteed that x_1 < x_2 < ... < x_n.\nOutput\nPrint one integer.\n")
    d = checked(s, [[{"name": "n", "kind": "int", "min": 1, "max": 100}], [block]], [ev("n", "min", "1 ≤ n ≤ 100"), ev("n", "max", "1 ≤ n ≤ 100")],
                ["2\n1 1\n2 1\n"], ["2\n3 1\n2 1\n", "2\n3 1\n3 2\n"])
    x = d["manifest"]["fields"][1]["columns"][0]
    assert x.get("sorted") and x.get("unique")


def test_existence_guarantee_is_not_mapped_by_an_unrelated_relation():
    # "at least one <thing>" claims existence; a relation n >= m between the sizes does not state it.
    statement = ("Input\nThe first line contains n and m (2 ≤ m ≤ n ≤ 50). The second line contains a string s of length n, "
                 "the third a string t of length m. It is guaranteed that there is at least one good pairing of the strings.\n"
                 "Output\nPrint one integer.\n")
    from algoxray.v4_clause_coverage import clause_coverage
    m = manifest(scalars("n", "m", low=2, high=50) + [{"name": "s", "kind": "word", "min": 2, "max": 50, "alphabet": "ab", "length_from": "n"},
                                                      {"name": "t", "kind": "word", "min": 2, "max": 50, "alphabet": "ab", "length_from": "m"}],
                 [["n", "m"], ["s"], ["t"]], relations=[{"left": "n", "right": "m", "op": "ge"}])
    unmapped_clauses = clause_coverage(statement, m, [], [])["unmapped"]
    assert any("at least one good pairing" in x for x in unmapped_clauses)


def test_subsequence_of_a_word():
    s = {"name": "s", "kind": "word", "min": 2, "max": 50, "alphabet": "abc", "length_from": "n"}
    t = {"name": "t", "kind": "word", "min": 2, "max": 50, "alphabet": "abc", "length_from": "m", "subsequence_of": "s"}
    m = manifest(scalars("n", "m", low=2, high=50) + [s, t], [["n", "m"], ["s"], ["t"]],
                 relations=[{"left": "n", "right": "m", "op": "ge"}])
    legal(m, "4 2\nabca\nba\n")
    illegal(m, "4 2\nabca\ncb\n")
    check = lambda c: (lambda it: all(ch in it for ch in c["t"]))(iter(c["s"]))
    exercise(m, check)
    shrinks_legally(m, construct(m, 3, "varied"), check)
    # Without m <= n the subsequence could be longer than its source: not admitted.
    with pytest.raises(ValueError):
        validate_manifest({**m, "relations": []})
    with pytest.raises(ValueError):  # the source alphabet must fit the subsequence's alphabet
        validate_manifest({**m, "fields": m["fields"][:3] + [{**t, "alphabet": "ab"}]})
    statement = ("Input\nThe first line contains n and m (2 ≤ m ≤ n ≤ 50). The second line contains a string s of length n, "
                 "the third a string t of length m, both of letters a, b and c. It is guaranteed that t is a subsequence of s.\n"
                 "Output\nPrint one integer.\n")
    from algoxray.v4_clause_coverage import clause_coverage
    from algoxray.v4_draft_review import review_draft
    evidence = [ev("t", "subsequence_of", "It is guaranteed that t is a subsequence of s.")]
    checks = review_draft(statement, m, evidence, [])["checks"]
    assert checks[0]["status"] == "literal_present_requires_semantic_review"
    assert "It is guaranteed that t is a subsequence of s" not in clause_coverage(statement, m, evidence, checks)["unmapped"]
    plain = {**m, "fields": m["fields"][:3] + [{k: v for k, v in t.items() if k != "subsequence_of"}]}
    assert "It is guaranteed that t is a subsequence of s" in clause_coverage(statement, plain, [], [])["unmapped"]
