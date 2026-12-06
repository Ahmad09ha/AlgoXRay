"""R6: a string with one character per counted item must be tied to that count (replaces a template gate)."""
import pytest
from algoxray.problem_engine_v3 import compile_ir, extract_samples
from algoxray.v4_auto_cite import positional_length_gaps

LE = "≤"
TAIL = "\nOutput\nPrint the answer.\nExamples\nInput\n3\nRRG\nOutput\n1\nInput\n1\nB\nOutput\n0"
HEAD = "Input\nThe first line contains integer n (1 %s n %s 50) - the number of stones on the table.\n" % (LE, LE)


def ev(f, a, q):
    return {"field": f, "attribute": a, "quote": q}


def draft(count="n", alphabet="RGB", count_quote=None, word_quote=None):
    cq = count_quote or "1 %s %s %s 50" % (LE, count, LE)
    wq = word_quote or cq
    return {"rows": [[{"name": count, "kind": "int", "min": 1, "max": 50}],
                     [{"name": "s", "kind": "word", "min": 1, "max": 50, "alphabet": alphabet}]],
            "output": {"policy": "tokens"}, "unresolved": [],
            "evidence": [ev(count, "min", cq), ev(count, "max", cq), ev("s", "min", wq), ev("s", "max", wq)]}


DEPENDENT = {
    "plural noun": HEAD + 'The next line contains string s, which represents the colors of the stones. Then the i-th character s equals "R", if the i-th stone is red, "G", if it\'s green and "B", if it\'s blue.',
    "TeX index": HEAD + 'The next line contains string s, which represents the colors of the stones. Then the $$$i$$$-th character s equals "R", if the $$$i$$$-th stone is red, "G", if it\'s green and "B", if it\'s blue.',
    "singular noun": HEAD + 'The next line contains string s. The i-th character of s is "R", "G" or "B": the color of the i-th stone.',
    "position i": HEAD + 'The next line contains string s describing the stones: the character at position i of s is "R", "G" or "B", the color of stone i.',
    "s_i notation": HEAD + 'The next line contains string s describing the stones, where s_i is "R", "G" or "B", the color of the i-th stone.',
    "there are n": "Input\nThe first line contains integer n (1 %s n %s 50): there are n stones on the table.\nThe next line contains string s, which represents the colors of the stones. The i-th character of s is \"R\", \"G\" or \"B\"." % (LE, LE),
    "noun before variable": "Input\nThe first line contains the number of stones n (1 %s n %s 50).\nThe next line contains string s, which represents the colors of the stones. The i-th character of s is \"R\", \"G\" or \"B\"." % (LE, LE),
    "the string": HEAD + 'The next line contains a string of the colors of the stones. The i-th character of the string is "R", "G" or "B".',
}


@pytest.mark.parametrize("label", sorted(DEPENDENT))
def test_string_of_one_character_per_counted_item_needs_length_from(label):
    s = DEPENDENT[label] + TAIL
    d = compile_ir(s, draft(), {"samples": extract_samples(s)})
    assert d["compiler"]["status"] != "draft_validated", d["compiler"]
    assert positional_length_gaps(s, d["manifest"]), label
    tied = draft();tied["rows"][1][0]["length_from"] = "n"
    assert not positional_length_gaps(s, {"fields": [f for row in tied["rows"] for f in row]})


def test_stated_length_is_tied_automatically():
    s = "Input\nThe first line contains integer n (1 %s n %s 50).\nThe next line contains string s of length n consisting of characters \"R\", \"G\" and \"B\"." % (LE, LE) + TAIL
    d = compile_ir(s, draft(), {"samples": extract_samples(s)})
    assert d["manifest"]["fields"][1].get("length_from") == "n"


@pytest.mark.parametrize("statement,count", [
    ("Input\nThe first line contains an integer k (1 %s k %s 50) - the number of letters Polycarp removes.\n"
     "The second line contains a string s of lowercase letters (1 %s |s| %s 50); the i-th character of s is the i-th letter of the word.\n"
     "Output\nPrint the answer.\nExamples\nInput\n2\nabcde\nOutput\nabc\nInput\n1\nxy\nOutput\nx" % (LE, LE, LE, LE), "k"),
    ("Input\nThe first line contains an integer q (1 %s q %s 50) - the number of queries.\n"
     "The second line contains a string s (1 %s |s| %s 50); each of the queries asks about the i-th character of s.\n"
     "Output\nPrint the answer.\nExamples\nInput\n2\nabcde\nOutput\nabc\nInput\n1\nxy\nOutput\nx" % (LE, LE, LE, LE), "q"),
    # Items are counted, but a sample shows the string is not one character per item.
    ("Input\nThe first line contains integer n (1 %s n %s 50) - the number of stones on the table.\n"
     "The next line contains string s describing the stones; the i-th character of s is \"R\", \"G\" or \"B\".\n"
     "Output\nPrint the answer.\nExamples\nInput\n2\nRRG\nOutput\n1" % (LE, LE), "n"),
])
def test_independent_strings_are_not_tied(statement, count):
    x = draft(count=count, alphabet="abcdefghijklmnopqrstuvwxyzRGB")
    manifest = {"schema_version": 2, "fields": [f for row in x["rows"] for f in row], "lines": [[count], ["s"]]}
    assert positional_length_gaps(statement, manifest) == []
