"""Owner policy 2026-11-29: keep the declared domain, generate within worker capacity."""
import copy

import pytest

from algoxray.problem_engine_v3 import compile_ir
from algoxray.v4_contracts import parse_stdin, serialize, validate_manifest
from algoxray.v4_isolation import MAX_INPUT
from algoxray.v4_test_plan import LEVELS, construct

CYCLES = ("Cycles\nInput\nThe first line contains two integer numbers n and m (1 ≤ n ≤ 2 · 10^5, 0 ≤ m ≤ 2 · 10^5).\n"
          "The following m lines contains edges: edge i is given as a pair of vertices v, u (1 ≤ v, u ≤ n).\n"
          "Output\nPrint one integer.\n")
PRICES = ("Prices\nInput\nThe first line contains two integers n and m (2 ≤ n ≤ 2 · 10^5, 1 ≤ m ≤ 2 · 10^5).\n"
          "Then m lines follow, i-th contains three integers v, u and w (1 ≤ v, u ≤ n, 1 ≤ w ≤ 10^12).\n"
          "The next line contains n integers a1, a2, ... an (1 ≤ ai ≤ 10^12).\nOutput\nPrint n integers.\n")


def ev(field, attribute, quote):
    return {"field": field, "attribute": attribute, "quote": quote}


def cycles_ir():
    return {"rows": [[{"name": "n", "kind": "int", "min": 1, "max": 200000}, {"name": "m", "kind": "int", "min": 0, "max": 200000}],
                     [{"name": "edges", "kind": "edges", "min": 1, "max": 200000, "vertices_from": "n", "count_from": "m"}]],
            "output": {"policy": "tokens"},
            "evidence": [ev("n", "min", "1 ≤ n ≤ 2 · 10^5"), ev("n", "max", "1 ≤ n ≤ 2 · 10^5"),
                         ev("m", "min", "0 ≤ m ≤ 2 · 10^5"), ev("m", "max", "0 ≤ m ≤ 2 · 10^5"),
                         ev("edges", "vertices_from", "1 ≤ v, u ≤ n"), ev("edges", "count_from", "The following m lines")],
            "unresolved": []}


def test_declared_bounds_are_kept_and_generation_fits_the_worker():
    draft = compile_ir(CYCLES, cycles_ir())
    m = draft["manifest"]
    n, count = (next(f for f in m["fields"] if f["name"] == k) for k in ("n", "m"))
    assert n["declared_max"] == count["declared_max"] == 200000
    assert n["max"] < 200000 and count["max"] < 200000
    assert next(f for f in m["fields"] if f["name"] == "edges")["max"] == n["max"]
    assert any("generation capped to fit the worker" in note for note in draft["compiler"]["canonicalization"])
    # The source bound is still the one checked against the citation.
    assert not any("n.max" in x or "m.max" in x for x in draft["compiler"]["blockers"])
    assert any("worker capacity" in x for x in draft["provenance"]["unresolved"])
    for level in LEVELS[1:]:
        stdin = serialize(m, construct(m, 7, level))
        assert len(stdin.encode()) <= MAX_INPUT and parse_stdin(m, stdin)


def test_values_above_the_cap_are_legal_inputs_up_to_the_declared_bound():
    # R6 owner decision "separate limits" (supersedes the capacity error of 2026-11-29):
    # inputs are judged by the declared bound; only generation stays below the cap.
    m = compile_ir(CYCLES, cycles_ir())["manifest"]
    cap = next(f for f in m["fields"] if f["name"] == "n")["max"]
    assert parse_stdin(m, "%d 0\n" % (cap + 1))["n"] == cap + 1
    assert parse_stdin(m, "200000 1\n200000 1\n")["edges"] == [[200000, 1]]
    with pytest.raises(ValueError, match="Illegal n"):
        parse_stdin(m, "200001 0\n")
    for level in LEVELS[1:]:
        assert construct(m, 7, level)["n"] <= cap


def test_lists_and_weighted_edges_are_capped_together():
    ir = {"rows": [[{"name": "n", "kind": "int", "min": 2, "max": 200000}, {"name": "m", "kind": "int", "min": 1, "max": 200000}],
                   [{"name": "edges", "kind": "edges", "min": 1, "max": 200000, "vertices_from": "n", "count_from": "m",
                     "weights": {"min": 1, "max": 10**12}}],
                   [{"name": "a", "kind": "ints", "min": 1, "max": 10**12, "length_from": "n"}]],
          "output": {"policy": "tokens"},
          "evidence": [ev("n", "min", "2 ≤ n ≤ 2 · 10^5"), ev("n", "max", "2 ≤ n ≤ 2 · 10^5"),
                       ev("m", "min", "1 ≤ m ≤ 2 · 10^5"), ev("m", "max", "1 ≤ m ≤ 2 · 10^5"),
                       ev("edges", "vertices_from", "1 ≤ v, u ≤ n"), ev("edges", "count_from", "Then m lines follow"),
                       ev("edges", "weights", "1 ≤ w ≤ 10^12"), ev("a", "min", "1 ≤ ai ≤ 10^12"),
                       ev("a", "max", "1 ≤ ai ≤ 10^12"), ev("a", "length_from", "n integers")],
          "unresolved": []}
    m = compile_ir(PRICES, ir)["manifest"]
    a = next(f for f in m["fields"] if f["name"] == "a")
    assert (a["min"], a["max"], "declared_max" in a) == (1, 10**12, False)  # values keep their full range
    assert next(f for f in m["fields"] if f["name"] == "n")["declared_max"] == 200000
    stdin = serialize(m, construct(m, 3, "maximum"))
    assert len(stdin.encode()) <= MAX_INPUT


def test_only_size_fields_may_carry_a_cap():
    base = {"schema_version": 2, "id": "cap", "title": "Cap", "statement": "Cap.", "output": "tokens",
            "fields": [{"name": "n", "kind": "int", "min": 1, "max": 10}, {"name": "a", "kind": "ints", "min": 1, "max": 9, "length_from": "n"},
                       {"name": "k", "kind": "int", "min": 1, "max": 5}],
            "lines": [["n"], ["a"], ["k"]]}
    ok = copy.deepcopy(base); ok["fields"][0]["declared_max"] = 100
    assert validate_manifest(ok)["fields"][0]["declared_max"] == 100
    value = copy.deepcopy(base); value["fields"][2]["declared_max"] = 50
    with pytest.raises(ValueError, match="set a size"):
        validate_manifest(value)
    smaller = copy.deepcopy(base); smaller["fields"][0]["declared_max"] = 10
    with pytest.raises(ValueError, match="generation cap"):
        validate_manifest(smaller)


def test_manifests_that_fit_are_unchanged():
    small = cycles_ir()
    for f in small["rows"][0]:
        f["max"] = 1000
    small["evidence"] = [ev(e["field"], e["attribute"], e["quote"].replace("2 · 10^5", "1000")) for e in small["evidence"]]
    m = compile_ir(CYCLES.replace("2 · 10^5", "1000"), small)["manifest"]
    assert not any("declared_max" in f for f in m["fields"])


SHAPES = ("Faces\nInput\nThe first line contains a single integer n (1 \u2264 n \u2264 200 000) \u2014 the number of polyhedrons.\n"
          "Each of the following n lines contains a string si \u2014 the name of the i-th polyhedron, one of Tetrahedron, Cube, Octahedron.\n"
          "Output\nPrint one integer.\n")


def test_a_repeated_body_beyond_the_case_limit_is_generated_within_it():
    ir = {"rows": [[{"name": "n", "kind": "int", "min": 1, "max": 200000}],
                   [{"name": "s", "kind": "word", "min": 1, "max": 15, "choices": ["Tetrahedron", "Cube", "Octahedron"]}]],
          "output": {"policy": "tokens"},
          "evidence": [ev("n", "min", "1 \u2264 n \u2264 200 000"), ev("n", "max", "1 \u2264 n \u2264 200 000"),
                       ev("s", "choices", "one of Tetrahedron, Cube, Octahedron")],
          "unresolved": []}
    intake = {"samples": [{"stdin": "3\nCube\nOctahedron\nCube", "stdout": "20"}, {"stdin": "1\nTetrahedron", "stdout": "4"}]}
    draft = compile_ir(SHAPES, ir, intake)
    m = draft["manifest"]
    assert m["repeat"]["declared_max"] == 200000 and m["repeat"]["max"] < 200000
    notes = " ".join(draft["compiler"]["canonicalization"])
    assert "repeat" in notes and "generation capped" in notes
    assert parse_stdin(m, "3\nCube\nOctahedron\nCube\n")["t"] == 3
    stdin = serialize(m, construct(m, 5, "maximum"))
    assert len(stdin.encode()) <= MAX_INPUT
