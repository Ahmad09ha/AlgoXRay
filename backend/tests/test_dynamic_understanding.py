import pytest

from algoxray.problem_engine_v3 import CompileError, INSTRUCTIONS, canonical_ir, compile_ir, infer_layout, layout_hints
from algoxray.v4_contracts import validate_manifest
from algoxray.v4_draft_review import element_bound_hints, quote_in_source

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


def test_declared_guarantee_reaches_the_manifest_and_requires_review():
    result = compile_ir(STATEMENT, ir(constraints=[{"predicate": PARITY, "quote": QUOTE}]))
    m = result["manifest"]
    assert m["constraints"] == [PARITY]
    pending = result["provenance"]["unresolved"]
    assert any(x.startswith("Manual semantic review: constraint 1") for x in pending)
    assert not any("Unverified guarantee evidence" in x for x in pending)


def test_guarantee_quote_must_come_from_the_statement():
    result = compile_ir(STATEMENT, ir(constraints=[{"predicate": PARITY, "quote": "Invented sentence."}]))
    assert any("Unverified guarantee evidence for constraint 1" in x for x in result["compiler"]["blockers"])


@pytest.mark.parametrize("predicate", [{"eval": "x"}, {"gt": [{"ref": "n"}, 99]}, {"ge": [{"ref": "zz"}, 1]}])
def test_invalid_or_impossible_guarantees_are_rejected(predicate):
    with pytest.raises(CompileError):
        compile_ir(STATEMENT, ir(constraints=[{"predicate": predicate, "quote": QUOTE}]))


def test_quotation_matching_tolerates_typography_only():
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
