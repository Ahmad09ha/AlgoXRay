import pytest

from algoxray.problem_engine_v3 import CompileError, INSTRUCTIONS, canonical_ir, compile_ir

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
    echo = "output.policy is tokens unless exact, unordered or explicit float tolerance is required."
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
