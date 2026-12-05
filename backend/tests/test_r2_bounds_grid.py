"""Round 2: 10^18 bounds are no longer refused up front (AX-R2-005), and grid-shaped samples
produce a character-grid hint instead of a repeat hint (AX-R2-008)."""
from algoxray.problem_engine_source import explicit_unsupported, stated_integer_beyond_capacity
from algoxray.problem_engine_v3 import layout_hints


def test_ten_to_the_eighteen_fits_the_exact_integer_range():
    assert not stated_integer_beyond_capacity("The only line contains one integer n (1 ≤ n ≤ 10^18).")
    assert not stated_integer_beyond_capacity("1 ≤ a_i ≤ 3 · 10^18")
    assert stated_integer_beyond_capacity("1 ≤ n ≤ 10^19")
    assert stated_integer_beyond_capacity("1 ≤ n ≤ 10 * 10^18")
    # Codeforces statements written in TeX.
    assert not stated_integer_beyond_capacity("$$$1 \\le a_i \\le 3 \\cdot 10^{18}$$$")
    assert stated_integer_beyond_capacity("$$$1 \\le n \\le 10 \\cdot 10^{18}$$$")
    assert stated_integer_beyond_capacity("$$$1 \\le n \\le 10^{19}$$$")
    statement = "Input\nThe only line of the input contains one integer n (1 ≤ n ≤ 10^18).\nOutput\nOutput one integer."
    assert explicit_unsupported(statement) is None


def test_integers_beyond_the_range_are_still_refused():
    statement = "Input\nThe only line of the input contains one integer n (1 ≤ n ≤ 10^20).\nOutput\nOutput one integer."
    assert "exceeds the exact numeric capacity" in explicit_unsupported(statement)


MANIFEST = {"fields": [{"name": "n", "kind": "int", "min": 2, "max": 50}, {"name": "m", "kind": "int", "min": 2, "max": 50}],
            "lines": [["n", "m"]]}


def test_grid_samples_get_a_grid_hint_not_a_repeat_hint():
    intake = {"samples": [{"stdin": "3 4\nAAAA\nABCA\nAAAA\n"}, {"stdin": "2 2\nAB\nCD\n"}]}
    hints = layout_hints(MANIFEST, intake, [])
    assert len(hints) == 1 and "character grid" in hints[0]
    assert "rows_from=n, cols_from=m" in hints[0] and "repeat {" not in hints[0]


def test_counted_one_line_bodies_still_get_the_repeat_hint():
    manifest = {"fields": [{"name": "t", "kind": "int", "min": 1, "max": 100}], "lines": [["t"]]}
    intake = {"samples": [{"stdin": "2\n5\n7\n"}]}
    hints = layout_hints(manifest, intake, [])
    assert any("counts the following 1-line bodies" in h for h in hints)
    assert not any("character grid" in h for h in hints)


def test_an_echo_of_compiler_feedback_is_not_a_blocking_model_note():
    from algoxray.problem_engine_v3 import canonical_ir
    feedback = ["sample_mismatch: Sample 1: Unexpected extra input lines; Sample 2: Unexpected extra input lines; Hint: every sample is a header line"]
    ir = {"rows": [], "unresolved": [feedback[0][:120], "It is guaranteed that the answer exists."]}
    out, notes = canonical_ir(ir, feedback)
    assert out["unresolved"] == ["It is guaranteed that the answer exists."]
    assert any("repair feedback" in n for n in notes)
    # Without feedback sent, nothing is removed; a model note never matches the code form.
    assert canonical_ir(ir)[0]["unresolved"] == ir["unresolved"]
    own = {"rows": [], "unresolved": ["The output must be a valid rearrangement of the input sequence."]}
    assert canonical_ir(own, ["sample_mismatch: The output must be a valid rearrangement of the input sequence."])[0]["unresolved"] == own["unresolved"]


def test_coverage_is_recomputed_with_the_rule_the_artifact_was_prepared_under():
    """A suite published before the graph-coverage change keeps validating (revalidation on deploy)."""
    from test_graph_source_pipeline import make_ir
    from algoxray.problem_engine_v3 import compile_ir
    from algoxray.v4_preparation_quality import coverage, COVERAGE_DEFINITION
    from algoxray.v4_test_plan import construct
    source, ir = make_ir(False)
    m = compile_ir(source, ir)["manifest"]
    rows = [{"case": construct(m, 1, level), "level": level} for level in ("minimum", "maximum")]
    old, new = coverage(m, rows, 1), coverage(m, rows)
    assert COVERAGE_DEFINITION == 2
    # rule 1 never counted an edge list at its extent; rule 2 does
    assert old["minimum"] == 0 and new["minimum"] == 1
    import pytest
    from algoxray.v4_preparation_quality import extent_matches
    with pytest.raises(ValueError):
        extent_matches(m, rows[0]["case"], "minimum", 3)


def _ev(field, quote):
    return [{"field": field, "attribute": a, "quote": quote} for a in ("min", "max")]


def test_parity_stated_as_an_adjective_becomes_a_constraint():
    """1360C: "an even positive integer n" was accepted without the parity (wrong_domain in m188)."""
    from algoxray.problem_engine_v3 import compile_ir
    from algoxray.v4_contracts import parse_stdin
    import pytest
    s = ("Input\nThe first line contains an even positive integer $$$n$$$ ($$$2 \\le n \\le 50$$$).\n"
         "Output\nPrint n.")
    ir = {"rows": [[{"name": "n", "kind": "int", "min": 2, "max": 50}]], "output": {"policy": "tokens"},
          "evidence": _ev("n", "2 \\le n \\le 50"), "unresolved": []}
    x = compile_ir(s, ir, {"samples": [{"stdin": "4\n", "stdout": "4"}]})
    assert x["compiler"]["blockers"] == []
    assert parse_stdin(x["manifest"], "4\n") == {"n": 4}
    with pytest.raises(ValueError):
        parse_stdin(x["manifest"], "5\n")


def test_strict_order_written_with_tex_lt_must_be_represented():
    """1613C: "a_i \\lt a_{i + 1}" was not seen as a relation, so an unsorted list was accepted."""
    from algoxray.problem_engine_v3 import compile_ir
    s = ("Input\nThe first line contains one integer $$$n$$$ ($$$1 \\le n \\le 100$$$).\n"
         "The second line contains $$$n$$$ integers $$$a_1, a_2, \\dots, a_n$$$ ($$$1 \\le a_i \\le 10^9; a_i \\lt a_{i + 1}$$$).\n"
         "Output\nPrint one integer.")
    n = {"name": "n", "kind": "int", "min": 1, "max": 100}
    loose = {"name": "a", "kind": "ints", "min": 1, "max": 10**9, "length_from": "n"}
    ev = _ev("n", "1 \\le n \\le 100") + _ev("a", "1 \\le a_i \\le 10^9")
    sample = {"samples": [{"stdin": "2\n1 5\n", "stdout": "1"}]}
    x = compile_ir(s, {"rows": [[n], [loose]], "output": {"policy": "tokens"}, "evidence": ev, "unresolved": []}, sample)
    # R4: the compiler now reads the stated order itself; the list it accepts is sorted and unique, never unsorted.
    a = next(f for f in x["manifest"]["fields"] if f["name"] == "a")
    assert a.get("sorted") is True and a.get("unique") is True, "an unsorted list must not pass the strict-order clause"
    assert any("a.sorted set" in c for c in x["compiler"]["canonicalization"])
    strict = {**loose, "sorted": True, "unique": True}
    ev2 = ev  # order flags are checked against the clause, not cited
    y = compile_ir(s, {"rows": [[n], [strict]], "output": {"policy": "tokens"}, "evidence": ev2, "unresolved": []}, sample)
    assert y["compiler"]["blockers"] == []


def test_saved_suite_selection_is_rederived_with_its_own_extent_rule():
    from test_graph_source_pipeline import make_ir
    from algoxray.problem_engine_v3 import compile_ir
    from algoxray.v4_preparation_suite import select_suite
    from algoxray.v4_test_plan import construct, LEVELS
    from algoxray.v4_contracts import serialize
    source, ir = make_ir(False)
    m = compile_ir(source, ir)["manifest"]
    rows = []
    for i, level in enumerate(("varied", "minimum", "maximum")):
        case = construct(m, 3, level)
        rows.append({"id": "t%d" % i, "level": level, "case": case, "stdin": serialize(m, case), "mandatory": False})
    old = select_suite(rows, [], [], [], LEVELS, manifest=m, coverage_definition=1)
    new = select_suite(rows, [], [], [], LEVELS, manifest=m)
    # rule 1 never counted edge lists at an extent, so only the generation labels select tests
    assert old["core"] != new["core"] or old == new
    assert select_suite(rows, [], [], [], LEVELS, manifest=m, coverage_definition=2) == new
