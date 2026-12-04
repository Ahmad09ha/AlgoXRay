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
