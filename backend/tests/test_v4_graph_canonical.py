"""1.5 generic fixes: exact rewrites of edge-list counts, cited by the source text only."""
import pytest

from algoxray.problem_engine_v3 import CompileError, compile_ir
from algoxray.v4_contracts import parse_stdin
from algoxray.v4_draft_review import pair_count_divisor

TREE = ("Tree\nInput\nThe first line contains an integer n (1 ≤ n ≤ 100).\n"
        "The next n - 1 lines contain integers u and v (1 ≤ u, v ≤ n, u ≠ v).\n"
        "It's guaranteed that the given graph is a tree.\nOutput\nPrint one integer.\n")
PAIRS = ("Rail\nInput\nThe first line contains two integers n and m (2 ≤ n ≤ 400, 0 ≤ m ≤ n(n - 1) / 2).\n"
         "Each of the next m lines contains two integers u and v (1 ≤ u, v ≤ n, u ≠ v).\nOutput\nPrint one integer.\n")


def ev(field, attribute, quote):
    return {"field": field, "attribute": attribute, "quote": quote}


def tree_ir(count="n-1", directed=None):
    edges = {"name": "edges", "kind": "edges", "min": 1, "max": 100, "vertices_from": "n", "count_from": count, "base": 1}
    if directed is not None:
        edges["directed"] = directed
    return {"rows": [[{"name": "n", "kind": "int", "min": 1, "max": 100}], [edges]], "output": {"policy": "tokens"},
            "evidence": [ev("n", "min", "1 ≤ n ≤ 100"), ev("n", "max", "1 ≤ n ≤ 100"),
                         ev("edges", "vertices_from", "1 ≤ u, v ≤ n"), ev("edges", "count_from", "The next n - 1 lines")],
            "unresolved": []}


def test_n_minus_one_edges_of_a_stated_tree_become_tree():
    draft = compile_ir(TREE, tree_ir())
    edges = draft["manifest"]["fields"][1]
    assert edges["tree"] is True and "count_from" not in edges
    notes = draft["compiler"]["canonicalization"]
    assert any("tree=true" in note and "guaranteed that the given graph is a tree" in note for note in notes)
    assert not any("edges.tree" in x or "count_from" in x for x in draft["compiler"]["blockers"])
    assert parse_stdin(draft["manifest"], "3\n1 2\n1 3\n") == {"n": 3, "edges": [[1, 2], [1, 3]]}


def test_counts_that_are_not_a_stated_tree_are_rejected():
    with pytest.raises(CompileError, match="without a stated tree"):
        compile_ir(TREE.replace("It's guaranteed that the given graph is a tree.\n", ""), tree_ir())
    with pytest.raises(CompileError, match="must name an earlier integer"):
        compile_ir(TREE, tree_ir(count="n-2"))
    with pytest.raises(CompileError, match="directed tree"):
        compile_ir(TREE, tree_ir(directed=True))


@pytest.mark.parametrize("quote,expected", [
    ("0 ≤ m ≤ n(n - 1) / 2", 2), ("0 <= m <= n · (n-1)/2", 2), ("$$$0 \\le m \\le n \\cdot (n-1) / 2$$$", 2),
    ("m ≤ n(n-1)", 1), ("m ≤ n(n-1)/3", None), ("m ≤ k(n-1)/2", None), ("mm ≤ n(n-1)/2", None)])
def test_pair_count_divisor_reads_only_the_literal_inequality(quote, expected):
    assert pair_count_divisor(quote, "m", "n") == expected


def pairs_ir(m_max):
    return {"rows": [[{"name": "n", "kind": "int", "min": 2, "max": 400}, {"name": "m", "kind": "int", "min": 0, "max": m_max}],
                     [{"name": "edges", "kind": "edges", "min": 1, "max": 400, "vertices_from": "n", "count_from": "m"}]],
            "output": {"policy": "tokens"},
            "evidence": [ev("n", "min", "2 ≤ n ≤ 400"), ev("n", "max", "2 ≤ n ≤ 400"),
                         ev("m", "min", "0 ≤ m ≤ n(n - 1) / 2"), ev("m", "max", "0 ≤ m ≤ n(n - 1) / 2"),
                         ev("edges", "vertices_from", "1 ≤ u, v ≤ n"), ev("edges", "count_from", "Each of the next m lines")],
            "unresolved": []}


def test_quoted_pair_bound_sets_the_maximum_and_the_per_case_constraint():
    draft = compile_ir(PAIRS, pairs_ir(100100))
    m = draft["manifest"]
    assert next(f for f in m["fields"] if f["name"] == "m")["max"] == 400 * 399 // 2
    assert {"le": [{"ref": "m"}, {"div": [{"mul": [{"ref": "n"}, {"sub": [{"ref": "n"}, 1]}]}, 2]}]} in m["constraints"]
    assert not any("m.max" in x for x in draft["compiler"]["blockers"])
    with pytest.raises(ValueError):
        parse_stdin(m, "2 2\n1 2\n2 1\n")  # m = 2 > 2*1/2 for this n
    # An unrelated literal maximum is left exactly as cited and reviewed as usual.
    plain = pairs_ir(1000)
    plain["evidence"][3] = ev("m", "max", "0 ≤ m ≤ 1000")
    assert next(f for f in compile_ir(PAIRS.replace("n(n - 1) / 2", "1000"), plain)["manifest"]["fields"] if f["name"] == "m")["max"] == 1000


EDGE_ROW = ("Pairs\nInput\nThe first line contains n and m (1 ≤ n ≤ 50, 0 ≤ m ≤ 100).\n"
            "Each of the next m lines contains two integers x and y (1 ≤ x, y ≤ n).\nOutput\nPrint one integer.\n")


def row_ir(quote="1 ≤ x, y ≤ n"):
    return {"rows": [[{"name": "n", "kind": "int", "min": 1, "max": 50}, {"name": "m", "kind": "int", "min": 0, "max": 100}],
                     [{"name": "x", "kind": "int", "min": 1, "max": 50}, {"name": "y", "kind": "int", "min": 1, "max": 50}]],
            "output": {"policy": "tokens"},
            "evidence": [ev("n", "min", "1 ≤ n ≤ 50"), ev("n", "max", "1 ≤ n ≤ 50"),
                         ev("m", "min", "0 ≤ m ≤ 100"), ev("m", "max", "0 ≤ m ≤ 100"),
                         ev("x", "min", quote), ev("x", "max", quote), ev("y", "min", quote), ev("y", "max", quote)],
            "unresolved": []}


INTAKE = {"samples": [{"stdin": "3 2\n1 2\n2 3", "stdout": "1"}, {"stdin": "2 0", "stdout": "2"}, {"stdin": "4 3\n1 2\n3 4\n2 4", "stdout": "1"}]}


def test_counted_integer_rows_become_an_edge_list_when_every_sample_agrees():
    draft = compile_ir(EDGE_ROW, row_ir(), INTAKE)
    m = draft["manifest"]
    edges = next(f for f in m["fields"] if f["kind"] == "edges")
    assert {k: edges[k] for k in ("vertices_from", "count_from", "base")} == {"vertices_from": "n", "count_from": "m", "base": 1}
    assert m["lines"] == [["n", "m"], [edges["name"]]]
    assert any("edge list" in note for note in draft["compiler"]["canonicalization"])
    assert parse_stdin(m, "3 2\n1 2\n2 3\n")[edges["name"]] == [[1, 2], [2, 3]]


def test_an_order_between_endpoints_is_never_dropped_by_the_repair():
    quote = "1 ≤ x < y ≤ n"
    # R6: the counted rows are read as a record block, never as an edge list.
    # R7: the order between the endpoints becomes the block's row relation x < y (and y <= n
    # its column bound); before R7 the clause stayed unmapped and blocked the draft.
    draft = compile_ir(EDGE_ROW.replace("1 ≤ x, y ≤ n", quote), row_ir(quote), INTAKE)
    assert not any(f["kind"] == "edges" for f in draft["manifest"]["fields"])
    block = next(f for f in draft["manifest"]["fields"] if f["kind"] == "records")
    assert block["relations"] == [{"left": "x", "op": "lt", "right": "y"}] and block["columns"][1]["max_from"] == "n"
    assert not any(quote in b for b in draft["compiler"]["blockers"])
    with pytest.raises(ValueError):
        parse_stdin(draft["manifest"], "3 1\n2 2\n")


COUNTED = ("Routes\nInput\nThe first line contains two integers n and m (2 \u2264 n \u2264 100, 1 \u2264 m \u2264 100).\n"
           "Then m lines follow, i-th contains two integers v and u (1 \u2264 v, u \u2264 n).\nOutput\nPrint one integer.\n")


def counted_ir(m_quote="1 \u2264 m \u2264 100", m_max=100, cite_count=False):
    evidence = [ev("n", "min", "2 \u2264 n \u2264 100"), ev("n", "max", "2 \u2264 n \u2264 100"),
                ev("m", "min", m_quote), ev("m", "max", m_quote), ev("edges", "vertices_from", "1 \u2264 v, u \u2264 n")]
    if cite_count:
        evidence.append(ev("edges", "count_from", "two integers"))  # in the source, but does not name m
    return {"rows": [[{"name": "n", "kind": "int", "min": 2, "max": 100}, {"name": "m", "kind": "int", "min": 1, "max": m_max}],
                     [{"name": "edges", "kind": "edges", "min": 1, "max": 100, "vertices_from": "n", "count_from": "m"}]],
            "output": {"policy": "tokens"}, "evidence": evidence, "unresolved": []}


def test_an_uncited_edge_count_is_cited_from_its_input_sentence():
    for cite in (False, True):
        draft = compile_ir(COUNTED, counted_ir(cite_count=cite))
        assert not any("count_from" in x for x in draft["compiler"]["blockers"]), cite
        assert any(note.startswith("edge count cited from the Input sentence: Then m lines follow") for note in draft["compiler"]["canonicalization"])
    # Without such a sentence nothing is invented.
    draft = compile_ir(COUNTED.replace("Then m lines follow", "Then the routes follow"), counted_ir())
    assert any("edges.count_from" in x for x in draft["compiler"]["blockers"])


def test_a_maximum_bounded_by_another_field_takes_that_fields_declared_maximum():
    statement = COUNTED.replace("1 \u2264 m \u2264 100", "1 \u2264 m \u2264 n")
    ok = compile_ir(statement, counted_ir("1 \u2264 m \u2264 n", m_max=100))
    assert not any("m.max" in x for x in ok["compiler"]["blockers"])
    # quoted_field_bounds already sets m.max from the quote; the review itself rejects any other value.
    from algoxray.v4_draft_review import review_draft
    manifest = {**ok["manifest"], "fields": [{**f, "max": 60} if f["name"] == "m" else f for f in ok["manifest"]["fields"]]}
    checked = review_draft(statement, manifest, [ev("m", "max", "1 \u2264 m \u2264 n")], [])
    assert any("m.max" in x for x in checked["provenance"]["unresolved"])
