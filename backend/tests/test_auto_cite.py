"""DE-15: deterministic source citation and grounded correction (synthetic statements)."""
import copy
import string

from algoxray.problem_engine_v3 import NOTE_GUIDANCE, compile_ir
from algoxray.v4_auto_cite import cite, correct, source_sentences, subjects
from algoxray.v4_clause_coverage import repair_hint
from algoxray.v4_draft_review import explicit_token_choices, review_draft

ABSENT = "The statement does not provide any further input constraints."


def ir(rows, evidence=(), relations=None):
    out = {"rows": rows, "output": {"policy": "tokens"}, "evidence": list(evidence), "unresolved": [ABSENT]}
    if relations:
        out["relations"] = relations
    return out


def compiled(statement, model_ir):
    return compile_ir(statement, model_ir)["compiler"]


BOXES = ("Input\nThe first line contains an integer k (1 ≤ k ≤ 100) — the number of boxes.\n"
         "The second line contains the weights of the boxes from left to right. The weights are distinct integers from 1 to 1000.\n"
         "Output\nPrint one integer.\n")


def boxes_ir(**extra):
    w = {"name": "weights", "kind": "ints", "min": 1, "max": 1000, "length_from": "k", **extra}
    return ir([[{"name": "k", "kind": "int", "min": 1, "max": 100}], [w]],
              [{"field": "k", "attribute": "min", "quote": "1"}, {"field": "k", "attribute": "max", "quote": "100"}])


def test_subjects_by_name_ordinal_and_paragraph():
    s = source_sentences(BOXES)
    m = {"fields": [{"name": "k"}, {"name": "weights"}], "lines": [["k"], ["weights"]]}
    about = subjects(s, m)
    assert about[0] == {"k"}
    assert about[1] == {"weights"} and about[2] == {"weights"}  # ordinal, then same paragraph


def test_bare_number_quotes_distinct_words_and_counted_length_validate():
    c = compiled(BOXES, boxes_ir())
    assert c["status"] == "draft_validated", c["blockers"]
    notes = " ".join(c["canonicalization"])
    assert "weights.unique set" in notes and "source citation weights.length_from" in notes


def test_negated_distinct_is_not_unique():
    s = BOXES.replace("are distinct integers", "are not necessarily distinct integers")
    c = compiled(s, boxes_ir())
    assert "weights.unique set" not in " ".join(c["canonicalization"])


def test_unsupported_value_is_corrected_only_from_a_source_statement():
    model = boxes_ir()
    model["rows"][0][0]["max"] = 1000  # the model's value; the source chain says 100
    c = compiled(BOXES, model)
    assert c["status"] == "draft_validated"
    assert any("k.max 1000 replaced by 100" in x for x in c["canonicalization"])
    # Without any source statement for a value, nothing is invented.
    silent = BOXES.replace(" (1 ≤ k ≤ 100)", "")
    c = compiled(silent, model)
    assert c["status"] == "needs_review"
    assert not any("k.max" in x and "replaced" in x for x in c["canonicalization"])


WORDS3 = ("Input\nThe input consists of three lines: a first word, a second word and a pile of letters. "
          "All lines are not empty and contain only uppercase Latin letters. The length of each line does not exceed 100.\n"
          "Output\nPrint YES or NO.\n")


def test_word_alphabet_nonempty_and_length_bound_of_every_line():
    rows = [[{"name": n, "kind": "word", "min": 1, "max": hi, "alphabet": string.ascii_uppercase}]
            for n, hi in (("first", 100), ("second", 100), ("pile", 300))]
    c = compiled(WORDS3, ir(rows, [{"field": "first", "attribute": "max", "quote": "The length of each line does not exceed 100."}]))
    assert c["status"] == "draft_validated", c["blockers"]
    assert any("pile.max 300 replaced by 100" in x for x in c["canonicalization"])
    lower = WORDS3.replace("uppercase", "lowercase")
    c = compiled(lower, ir(copy.deepcopy(rows)))
    assert any("alphabet" in b for b in c["blockers"])  # the source says lowercase: never cited


def test_natural_numbers_not_exceeding_bound_a_list():
    s = ("Input\nThe first line contains integer n (3 ≤ n ≤ 100). The second line contains n space-separated natural numbers, not exceeding 100.\n"
         "Output\nx\n")
    rows = [[{"name": "n", "kind": "int", "min": 3, "max": 100}], [{"name": "values", "kind": "ints", "min": 1, "max": 100, "length_from": "n"}]]
    c = compiled(s, ir(rows, [{"field": "n", "attribute": "min", "quote": "3 ≤ n ≤ 100"}, {"field": "n", "attribute": "max", "quote": "3 ≤ n ≤ 100"}]))
    assert c["status"] == "draft_validated", c["blockers"]


def test_element_bound_by_an_earlier_field_and_scalar_relation_chain():
    s = ("Input\nThe first line contains two integers n and m (2 ≤ n ≤ m ≤ 50).\n"
         "The second line contains n integers w_1, w_2, ..., w_n (1 ≤ w_i ≤ m).\nOutput\nx\n")
    rows = [[{"name": "n", "kind": "int", "min": 2, "max": 50}, {"name": "m", "kind": "int", "min": 2, "max": 50}],
            [{"name": "weights", "kind": "ints", "min": 1, "max": 50, "length_from": "n"}]]
    c = compiled(s, ir(rows))
    notes = " ".join(c["canonicalization"])
    assert "relation n le m added" in notes and "weights.max_from set to m" in notes
    assert c["status"] == "draft_validated", c["blockers"]


def test_quoted_alternatives_one_per_line():
    s = ('Input\nThe first line contains n (1 ≤ n ≤ 1000). Each of the following n lines contains a string. It can be:\n'
         '"Red" (without quotes), if the i-th ball is red.\n"Blue" (without quotes), if the i-th ball is blue.\n'
         '"Green" (without quotes), if the i-th ball is green.\nOutput\nx\n')
    assert explicit_token_choices('"Red" (without quotes), if red.\n"Blue" (without quotes), if blue.') == ["Blue", "Red"]
    assert explicit_token_choices('"Red" (without quotes), if red.') is None
    m = {"schema_version": 2, "fields": [{"name": "ball", "kind": "word", "min": 3, "max": 5, "choices": ["Blue", "Green", "Red"]}],
         "lines": [["ball"]], "repeat": {"min": 1, "max": 1000}, "statement": s}
    added, _ = cite(s, m, [])
    assert [e["attribute"] for e in added] == ["choices"]


def test_digits_and_capital_letters_alphabets():
    ok = lambda value, quote: review_draft(quote, {"fields": [{"name": "s", "kind": "word", "min": 1, "max": 9, "alphabet": value}], "lines": [["s"]]},
                                           [{"field": "s", "attribute": "alphabet", "quote": quote}], [])["checks"][0]["status"].startswith("literal")
    assert ok(string.digits, "The string consists only of digits.")
    assert ok(string.ascii_uppercase, "It consists of capital Latin letters.")
    assert not ok(string.ascii_uppercase, "It consists of lowercase Latin letters.")
    assert not ok(string.digits, "It consists of digits and letters.")


def test_repair_feedback_for_parity_and_model_notes():
    hint = repair_hint({"kind": "exactly", "text": "exactly"}, False, "exactly one of these numbers differs from the others in evenness")
    assert '"mod": [2, 0]' in hint and '"any"' in hint
    assert "overflow" in NOTE_GUIDANCE and "unresolved" in NOTE_GUIDANCE
