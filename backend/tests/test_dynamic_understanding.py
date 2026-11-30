import pytest

from algoxray.problem_engine_v3 import (CompileError, INSTRUCTIONS, canonical_ir, cite_dependent_lengths, compile_ir, infer_layout,
                                        layout_hints, quoted_field_bounds, structural_repair)
from algoxray.v4_contracts import validate_manifest
from algoxray.v4_draft_review import element_bound_hints, quote_in_source, resolve_semantic_review, validate_provenance

STATEMENT = ("Input\nThe first line contains an integer n (3 ≤ n ≤ 5). The second line contains n integers a_i (1 ≤ a_i ≤ 100). "
             "Among the numbers there is exactly one whose evenness differs from all the others.\nOutput\nPrint one integer.\n")

ROWS = [[{"name": "n", "kind": "int", "min": 3, "max": 5}],
        [{"name": "a", "kind": "ints", "min": 1, "max": 100, "length_from": "n"}]]
EVIDENCE = [{"field": "n", "attribute": "min", "quote": "3 ≤ n ≤ 5"}, {"field": "n", "attribute": "max", "quote": "3 ≤ n ≤ 5"},
            {"field": "a", "attribute": "min", "quote": "1 ≤ a_i ≤ 100"}, {"field": "a", "attribute": "max", "quote": "1 ≤ a_i ≤ 100"},
            {"field": "a", "attribute": "length_from", "quote": "n integers"}]
PARITY = {"any": [{"eq": [{"count": {"of": "a", "mod": [2, 0]}}, 1]}, {"eq": [{"count": {"of": "a", "mod": [2, 1]}}, 1]}]}
QUOTE = "Among the numbers there is exactly one whose evenness differs from all the others."


def ir(**extra):
    return {"rows": ROWS, "output": {"policy": "tokens"}, "evidence": EVIDENCE, "unresolved": [], **extra}


def test_float_only_output_options_are_removed_only_when_meaningless():
    fixed, notes = canonical_ir(ir(output={"policy": "tokens", "output_count": 1, "relative_to": "max_magnitude"}))
    assert fixed["output"] == {"policy": "tokens"} and "output_count" in notes[0]
    kept, notes = canonical_ir(ir(output={"policy": "float_tokens", "tolerance": {"abs": 1e-6, "rel": 1e-6}, "output_count": 1}))
    assert kept["output"]["output_count"] == 1 and not notes


def test_only_verbatim_instruction_echoes_are_removed():
    echo = "Leave out optional attributes the statement does not require."
    assert echo.lower() in " ".join(INSTRUCTIONS.lower().split())
    genuine = "The statement guarantees a connected graph, which is not expressible."
    fixed, notes = canonical_ir(ir(unresolved=[echo, genuine, "tokens"]))
    assert fixed["unresolved"] == [genuine, "tokens"] and len(notes) == 1
    parrot = "The problem statement does not provide any constraints or guarantees between fields of one input body."
    fixed, _ = canonical_ir(ir(unresolved=[parrot, "The maximum length of the string is not stated."]))
    assert fixed["unresolved"] == ["The maximum length of the string is not stated."]
    fixed, _ = canonical_ir(ir(unresolved=["The problem statement does not provide any constraints or guarantees between the fields of one input body."]))
    assert fixed["unresolved"] == []


def test_declared_guarantee_reaches_the_manifest_and_requires_review():
    result = compile_ir(STATEMENT, ir(constraints=[{"predicate": PARITY, "quote": QUOTE}]))
    m = result["manifest"]
    assert m["constraints"] == [PARITY]
    pending = result["provenance"]["unresolved"]
    assert "Manual semantic review: declarative input guarantees and their source sentences." in pending
    assert any("constraint 1 must express exactly" in x for x in result["compiler"]["canonicalization"])
    assert not any("Unverified guarantee evidence" in x for x in pending)
    assert result["compiler"]["blockers"] == []
    approved = resolve_semantic_review({"manifest": m, "provenance": result["provenance"]})
    validate_provenance(approved)
    assert "Manual semantic review: declarative input guarantees and their source sentences." in approved["provenance"]["semantic_review"]


def test_model_cannot_disguise_a_concern_as_a_manual_review_reminder():
    fixed, _ = canonical_ir(ir(unresolved=["Manual semantic review: the bound on n may be wrong."]))
    assert fixed["unresolved"] == ["Model note: the bound on n may be wrong."]
    result = compile_ir(STATEMENT, fixed)
    assert "Model note: the bound on n may be wrong." in result["compiler"]["blockers"]


GRAPH = ("Input\nThe first line contains two integers n and m (2 ≤ n ≤ 100, 1 ≤ m ≤ 200) — the number of vertices and edges. "
         "Each of the next m lines contains two integers u and v (1 ≤ u, v ≤ n). The graph is connected and has no multiple edges or self-loops.\n"
         "Output\nPrint the answer.\n")


def test_graph_statement_compiles_cites_and_can_be_approved():
    graph_ir = {"rows": [[{"name": "n", "kind": "int", "min": 2, "max": 100}, {"name": "m", "kind": "int", "min": 1, "max": 200}],
                         [{"name": "e", "kind": "edges", "min": 0, "max": 0, "vertices_from": "n", "count_from": "m", "simple": True, "connected": True}]],
                "output": {"policy": "tokens"}, "unresolved": [],
                "evidence": [{"field": "n", "attribute": "min", "quote": "2 ≤ n ≤ 100"}, {"field": "n", "attribute": "max", "quote": "2 ≤ n ≤ 100"},
                             {"field": "m", "attribute": "min", "quote": "1 ≤ m ≤ 200"}, {"field": "m", "attribute": "max", "quote": "1 ≤ m ≤ 200"},
                             {"field": "e", "attribute": "vertices_from", "quote": "1 ≤ u, v ≤ n"},
                             {"field": "e", "attribute": "count_from", "quote": "Each of the next m lines"},
                             {"field": "e", "attribute": "simple", "quote": "The graph is connected and has no multiple edges or self-loops."},
                             {"field": "e", "attribute": "connected", "quote": "The graph is connected and has no multiple edges or self-loops."}]}
    result = compile_ir(GRAPH, graph_ir)
    e = result["manifest"]["fields"][2]
    assert (e["min"], e["max"]) == (1, 100)          # derived from base and n, not from the model
    assert result["compiler"]["blockers"] == []
    assert "Manual semantic review: graph edges, numbering and graph guarantees." in result["provenance"]["unresolved"]
    approved = resolve_semantic_review({"manifest": result["manifest"], "provenance": result["provenance"]})
    validate_provenance(approved)
    uncited = {**graph_ir, "evidence": graph_ir["evidence"][:6]}
    # Flags the statement states in words are cited from that sentence (3.1) ...
    cited = compile_ir(GRAPH, uncited)["compiler"]
    assert cited["blockers"] == [] and any("graph flag cited" in x for x in cited["canonicalization"])
    # ... but a flag the statement does not state stays uncited and blocks.
    silent = GRAPH.replace(" The graph is connected and has no multiple edges or self-loops.", "")
    assert any("e.simple" in b or "e.connected" in b for b in compile_ir(silent, uncited)["compiler"]["blockers"])


def test_guarantee_quote_must_come_from_the_statement():
    result = compile_ir(STATEMENT, ir(constraints=[{"predicate": PARITY, "quote": "Invented sentence."}]))
    assert any("Unverified guarantee evidence for constraint 1" in x for x in result["compiler"]["blockers"])


@pytest.mark.parametrize("predicate", [{"eval": "x"}, {"gt": [{"ref": "n"}, 99]}, {"ge": [{"ref": "zz"}, 1]}])
def test_invalid_or_impossible_guarantees_are_rejected(predicate):
    with pytest.raises(CompileError):
        compile_ir(STATEMENT, ir(constraints=[{"predicate": predicate, "quote": QUOTE}]))


def test_quotation_matching_tolerates_typography_only():
    from algoxray.v4_draft_review import literal_numbers
    assert "2000000000" in literal_numbers("1 ≤ n ≤ 2 ⋅ 10^9")
    assert "2000000000" in literal_numbers("1 \\le n \\le 2 \\cdot 10^{9}".replace("{", "(").replace("}", ")"))
    assert "1000000000" in literal_numbers("1 ≤ l ≤ 10^(9)")
    source = "The first line contains n, l (1 ≤ n ≤ 1000, 1 ≤ l ≤ 10^(9))."
    assert quote_in_source("1 ≤ n ≤ 1000", source)
    assert quote_in_source("1 <= l <= 10^9", source)
    assert quote_in_source("$$$1 \\le n \\le 1000$$$", source)
    assert not quote_in_source("1 ≤ n ≤ 100", source)  # normalized match must not end inside a number
    assert not quote_in_source("2 ≤ n ≤ 1000", source)
    assert not quote_in_source("1 ≤ l ≤ 10^8", source)


def test_element_bound_named_by_earlier_field_gets_a_precise_repair_hint():
    m = {"fields": [{"name": "n", "kind": "int", "min": 1, "max": 1000}, {"name": "l", "kind": "int", "min": 1, "max": 10**9},
                    {"name": "a", "kind": "ints", "min": 0, "max": 10**9, "length_from": "n"}]}
    evidence = [{"field": "a", "attribute": "max", "quote": "0 ≤ ai ≤ l"}, {"field": "a", "attribute": "min", "quote": "0 ≤ ai ≤ l"}]
    hints = element_bound_hints(m, evidence, covered={("a", "min")})
    assert hints == ['a.max: the quotation bounds every element by the earlier field l; declare max_from: "l" and set max to the max of l']


def test_line_layout_is_inferred_only_when_samples_decide_it_uniquely():
    base = {"schema_version": 2, "id": "t", "title": "t", "statement": "s", "output": "tokens",
            "fields": [{"name": "n", "kind": "int", "min": 1, "max": 100}, {"name": "a", "kind": "ints", "min": 0, "max": 1, "length_from": "n"}]}
    wrong = validate_manifest({**base, "lines": [["n", "a"]]})
    intake = {"samples": [{"stdin": "3\n0 0 1", "stdout": "HARD"}, {"stdin": "1\n0", "stdout": "EASY"}]}
    assert infer_layout(wrong, intake) == [["n"], ["a"]]
    pair = {**base, "fields": [{"name": "x", "kind": "int", "min": 1, "max": 9}, {"name": "y", "kind": "int", "min": 1, "max": 9}]}
    assert infer_layout(validate_manifest({**pair, "lines": [["x"], ["y"]]}), {"samples": [{"stdin": "3 4", "stdout": "7"}]}) == [["x", "y"]]
    assert infer_layout(wrong, {"samples": []}) is None


def test_sample_shapes_produce_repeat_and_length_hints_without_editing_the_draft():
    base = {"schema_version": 2, "id": "t", "title": "t", "statement": "s", "output": "tokens"}
    flat = validate_manifest({**base, "fields": [{"name": "n", "kind": "int", "min": 1, "max": 100},
        {"name": "x", "kind": "int", "min": -100, "max": 100}, {"name": "y", "kind": "int", "min": -100, "max": 100}],
        "lines": [["n"], ["x", "y"]]})
    hints = layout_hints(flat, {"samples": [{"stdin": "3\n1 2\n3 4\n5 6", "stdout": "x"}, {"stdin": "1\n0 0", "stdout": "y"}]}, ["extra lines"])
    assert any("counts the following 1-line bodies" in h for h in hints)
    fixed = validate_manifest({**base, "fields": [{"name": "n", "kind": "int", "min": 3, "max": 100},
        {"name": "a", "kind": "ints", "min": 1, "max": 100, "length": 1}], "lines": [["n"], ["a"]]})
    hints = layout_hints(fixed, {"samples": [{"stdin": "3\n2 4 7", "stdout": "3"}]}, ["Wrong number of tokens for a"])
    assert any("use length_from (one of: n)" in h for h in hints)


def test_quotations_of_undeclared_attributes_are_removed_and_recorded():
    fixed, notes = canonical_ir(ir(evidence=EVIDENCE + [{"field": "a", "attribute": "unique", "quote": "n integers"},
                                                        {"field": "zz", "attribute": "min", "quote": "3"}]))
    assert fixed["evidence"] == EVIDENCE and any("2 quotation" in x for x in notes)


def test_cited_inequalities_naming_an_earlier_field_become_exact_bounds():
    m = {"fields": [{"name": "n", "kind": "int", "min": 1, "max": 1000}, {"name": "l", "kind": "int", "min": 1, "max": 10**9},
                    {"name": "k", "kind": "int", "min": 1, "max": 10**9},
                    {"name": "a", "kind": "ints", "min": 0, "max": 10**9, "length_from": "n"}]}
    evidence = [{"field": "a", "attribute": "max", "quote": "0 ≤ ai ≤ l"},
                {"field": "a", "attribute": "min", "quote": "0 ≤ ai ≤ l"},
                {"field": "k", "attribute": "max", "quote": "1 <= k <= n"},
                {"field": "n", "attribute": "max", "quote": "0 < n < l"}]
    notes = quoted_field_bounds(m, evidence)
    a = m["fields"][3]; k = m["fields"][2]
    assert a["max_from"] == "l" and a["max"] == 10**9 and "min_from" not in a
    assert m["relations"] == [{"left": "n", "right": "k", "op": "ge"}] and k["max"] == 1000
    assert len(notes) == 2


BASE = {"schema_version": 2, "id": "t", "title": "t", "statement": "s", "output": "tokens"}


def test_samples_decide_repeat_structure():
    m = validate_manifest({**BASE, "fields": [{"name": "n", "kind": "int", "min": 1, "max": 100},
        {"name": "x", "kind": "int", "min": -100, "max": 100}, {"name": "y", "kind": "int", "min": -100, "max": 100}],
        "lines": [["n"], ["x", "y"]]})
    intake = {"samples": [{"stdin": "3\n1 2\n3 4\n-5 6", "stdout": "NO"}, {"stdin": "1\n0 0", "stdout": "YES"}]}
    fixed, evidence, note = structural_repair(m, intake, [{"field": "n", "attribute": "min", "quote": "1 ≤ n ≤ 100"}])
    assert fixed["repeat"] == {"min": 1, "max": 100} and [f["name"] for f in fixed["fields"]] == ["x", "y"]
    assert evidence == [] and "repeat" in note
    same_line = validate_manifest({**BASE, "fields": [{"name": "t", "kind": "int", "min": 1, "max": 10000},
        {"name": "n", "kind": "int", "min": 1, "max": 2 * 10**9}], "lines": [["t", "n"]]})
    fixed, _, _ = structural_repair(same_line, {"samples": [{"stdin": "3\n7\n1\n2000000000", "stdout": "3\n0\n999999999"}]}, [])
    assert fixed["repeat"] == {"min": 1, "max": 10000} and fixed["lines"] == [["n"]]


def test_samples_falsify_a_wrong_element_reference_and_fix_a_cited_length():
    m = validate_manifest({**BASE, "fields": [{"name": "n", "kind": "int", "min": 3, "max": 100},
        {"name": "a", "kind": "ints", "min": 1, "max": 100, "length": 1, "min_from": "n"}], "lines": [["n"], ["a"]]})
    intake = {"samples": [{"stdin": "5\n2 4 7 8 10", "stdout": "3"}, {"stdin": "4\n1 2 1 1", "stdout": "2"}]}
    evidence = [{"field": "a", "attribute": "length", "quote": "n space-separated natural numbers"}]
    fixed, _, note = structural_repair(m, intake, evidence)
    a = fixed["fields"][1]
    assert a["length_from"] == "n" and "length" not in a and "min_from" not in a and a["min"] == 1 and a["max"] == 100
    assert "length_from n" in note and "min_from n removed" in note


def test_structural_repair_refuses_uncited_or_ambiguous_changes():
    m = validate_manifest({**BASE, "fields": [{"name": "n", "kind": "int", "min": 3, "max": 100},
        {"name": "a", "kind": "ints", "min": 1, "max": 100, "length": 1}], "lines": [["n"], ["a"]]})
    intake = {"samples": [{"stdin": "5\n2 4 7 8 10", "stdout": "3"}]}
    assert structural_repair(m, intake, [{"field": "a", "attribute": "length", "quote": "some numbers"}]) is None


def test_uncited_dependent_length_gets_the_exact_source_phrase_only_when_unique():
    m = {"fields": [{"name": "n", "kind": "int", "min": 1, "max": 9}, {"name": "a", "kind": "ints", "min": 0, "max": 9, "length_from": "n"}]}
    added, _ = cite_dependent_lengths("Input\nThe next line contains n integers ai.\nOutput\nx\n", m, [])
    assert added == [{"field": "a", "attribute": "length_from", "quote": "n integers"}]
    assert cite_dependent_lengths("Input\nn integers, then n integers again.\nOutput\nx\n", m, [])[0] == []


def test_count_quotations_keep_two_named_arrays_distinct_with_math_delimiters():
    m = {"fields": [{"name": "n", "kind": "int", "min": 1, "max": 9},
                    {"name": "a", "kind": "ints", "length_from": "n"},
                    {"name": "b", "kind": "ints", "length_from": "n"}]}
    text = ("Input\nThe second line contains $$$n$$$ integers $$$a_1, a_2, a_n$$$. "
            "The third line contains $$$n$$$ integers $$$b_1, b_2, b_n$$$.\nOutput\nOne integer.\n")
    added, _ = cite_dependent_lengths(text, m, [])
    assert [(item["field"], item["quote"]) for item in added] == [("a", "n integers a_1"), ("b", "n integers b_1")]
    assert all(quote_in_source(item["quote"], text) for item in added)


def test_permission_for_duplicate_values_is_not_a_uniqueness_guarantee():
    statement = ("Input\nThe first line contains an integer n (3 ≤ n ≤ 5). The second line contains "
                 "$$$n$$$ integers $$$a_i$$$ (1 ≤ a_i ≤ 100). Please note that a values may not be distinct.\n"
                 "Output\nPrint one integer.\n")
    result = compile_ir(statement, ir())
    assert result["compiler"]["blockers"] == []
    assert not any("unique" in note for note in result["compiler"]["canonicalization"])
    # DE-15: a stated uniqueness on the list's own line is set by the compiler, with a note.
    required = compile_ir(statement.replace("may not be distinct", "must be distinct"), ir())
    assert required["manifest"]["fields"][1].get("unique") is True
    assert any("unique set" in note for note in required["compiler"]["canonicalization"])
    assert required["compiler"]["blockers"] == []


def test_scalar_oddness_requires_the_matching_cited_predicate():
    statement = ("Input\nThe first line contains an integer n (3 ≤ n ≤ 5, n is odd). "
                 "The second line contains n integers a_i (1 ≤ a_i ≤ 100).\nOutput\nPrint one integer.\n")
    odd = {"eq": [{"mod": [{"ref": "n"}, 2]}, 1]}
    unrelated = {"ge": [{"ref": "n"}, 3]}
    # DE-18: with no constraint the stated parity is added exactly ...
    auto = compile_ir(statement, ir())
    assert odd in auto["manifest"]["constraints"] and not any("n is odd" in item for item in auto["compiler"]["blockers"])
    # ... but a model constraint that quotes the clause with another predicate still blocks.
    assert any("n is odd" in item for item in compile_ir(
        statement, ir(constraints=[{"predicate": unrelated, "quote": "n is odd"}]))["compiler"]["blockers"])
    ready = compile_ir(statement, ir(constraints=[{"predicate": odd, "quote": "n is odd"}]))
    assert ready["compiler"]["blockers"] == []
