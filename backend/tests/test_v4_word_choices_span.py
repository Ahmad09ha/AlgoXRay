"""A word drawn from listed choices takes its length range from those choices."""
from algoxray.problem_engine_v3 import compile_ir

STATEMENT = ("Shapes\nInput\nThe only line contains one of the words Cube, Tetrahedron or Icosahedron.\n"
             "Output\nPrint one integer.\n")


def test_choice_lengths_fix_the_word_length_range():
    ir = {"rows": [[{"name": "s", "kind": "word", "min": 1, "max": 15, "choices": ["Cube", "Tetrahedron", "Icosahedron"]}]],
          "output": {"policy": "tokens"},
          "evidence": [{"field": "s", "attribute": "choices", "quote": "one of the words Cube, Tetrahedron or Icosahedron"}],
          "unresolved": []}
    draft = compile_ir(STATEMENT, ir)
    field = draft["manifest"]["fields"][0]
    assert (field["min"], field["max"]) == (4, 11)
    assert any("length range 1..15 replaced by 4..11" in note for note in draft["compiler"]["canonicalization"])
    already = {**ir, "rows": [[{**ir["rows"][0][0], "min": 4, "max": 11}]]}
    assert not any("length range" in note for note in compile_ir(STATEMENT, already)["compiler"]["canonicalization"])
