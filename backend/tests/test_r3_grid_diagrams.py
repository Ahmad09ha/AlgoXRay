"""AX-R3-009: character grids are drawn, and a passing run shows the problem's example."""
from algoxray.v4_catalog_diagrams import effective_visualization, input_diagram, sample_diagram

ALPHABET = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"


def grid_package(controls=None):
    return {
        "manifest": {"lines": [["n", "m"], ["board"]], "fields": [
            {"name": "n", "kind": "int", "min": 2, "max": 50},
            {"name": "m", "kind": "int", "min": 2, "max": 50},
            {"name": "board", "kind": "matrix", "min": 0, "max": 25, "rows_from": "n", "cols_from": "m", "alphabet": ALPHABET}]},
        "catalog": {"visualization": "execution"},
        "controls": controls if controls is not None else [
            {"case": {"n": 3, "m": 4, "board": [[0, 0, 0, 0], [0, 1, 2, 0], [0, 0, 0, 0]]}, "expected": "Yes\n", "origin": "published"}],
    }


def test_single_matrix_field_defaults_to_grid():
    assert effective_visualization(grid_package()) == ("grid", {"field": "board"})


def test_configured_visualization_is_kept():
    package = grid_package()
    package["catalog"] = {"visualization": "array", "visual_config": {"field": "x"}}
    assert effective_visualization(package) == ("array", {"field": "x"})


def test_grid_cells_are_shown_as_letters():
    diagram = input_diagram(grid_package(), {"case": {"n": 2, "m": 2, "board": [[0, 1], [25, 0]]}})
    assert diagram == {"kind": "grid", "values": [["A", "B"], ["Z", "A"]]}


def test_large_grid_is_reported_not_drawn():
    board = [[0] * 40 for _ in range(40)]
    diagram = input_diagram(grid_package(), {"case": {"n": 40, "m": 40, "board": board}})
    assert diagram == {"kind": "grid", "size": 40, "columns": 40, "too_large": True}


def test_passing_run_draws_the_published_example():
    diagram = sample_diagram(grid_package())
    assert diagram["source"] == "sample"
    assert diagram["values"][1] == ["A", "B", "C", "A"]


def test_no_example_means_no_sample_drawing():
    assert sample_diagram(grid_package(controls=[])) is None
