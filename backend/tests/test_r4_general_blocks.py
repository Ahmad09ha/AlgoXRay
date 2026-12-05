"""R4: general replacements for literal review rules (RULE_COUNT_AR.md).

Every statement here is written for the test; none is a Codeforces sentence.
"""
from copy import deepcopy

from algoxray.v4_auto_cite import correct, cite
from algoxray.v4_draft_review import counted_numbers, ones_counts, listed_characters, review_draft
from algoxray.problem_engine_v3 import binary_grid_from_counts


def statement(*input_lines):
    return "\n".join(["Toy problem", "Some story.", "Input", *input_lines, "Output", "Print the answer."])


def list_manifest(name="vals", **extra):
    return {"schema_version": 2, "fields": [{"name": "n", "kind": "int", "min": 1, "max": 100},
                                            {"name": name, "kind": "ints", "min": 1, "max": 1000, "length_from": "n", **extra}],
            "lines": [["n"], [name]], "output": "tokens"}


def test_counted_numbers_reads_words_and_digits():
    assert counted_numbers("Each of the next m lines contains four integers.") == {"4"}
    assert counted_numbers("The grid has 7 rows and twelve columns.") == {"7", "12"}
    assert counted_numbers("at least one of them") == set()


def test_ones_counts():
    assert ones_counts("The board holds exactly 3 ones.") == {"3"}
    assert ones_counts("It contains 15 zeros and a single number one.") == {"1"}
    assert ones_counts("one of the numbers") == set()


def test_listed_characters():
    assert listed_characters("It uses only digits 4, 5 and 6.") == {"4", "5", "6"}
    assert listed_characters("characters x or y") == {"x", "y"}
    assert listed_characters("only lowercase letters") == set()


def test_order_in_words_sets_the_flag_on_the_described_list():
    s = statement("The first line contains n (1 ≤ n ≤ 100).",
                  "The second line contains n integers b1, b2, ..., bn (1 ≤ bi ≤ 1000).",
                  "The given sequence is non-decreasing.")
    m = list_manifest()
    notes = correct(s, m)
    assert m["fields"][1].get("sorted") is True and not m["fields"][1].get("descending")
    assert any("vals.sorted set" in n for n in notes)


def test_neighbour_order_strict_sets_descending_and_unique():
    s = statement("The first line contains n (1 ≤ n ≤ 100).",
                  "The second line contains n integers c1, c2, ..., cn (1 ≤ ci ≤ 1000), where ci > ci + 1 for all i.")
    m = list_manifest()
    correct(s, m)
    f = m["fields"][1]
    assert f.get("descending") is True and f.get("unique") is True


def test_negated_or_conflicting_order_changes_nothing():
    for line in ("The sequence is not necessarily sorted.", "The sequence is non-decreasing and non-increasing."):
        s = statement("The first line contains n (1 ≤ n ≤ 100).",
                      "The second line contains n integers b1, b2, ..., bn (1 ≤ bi ≤ 1000).", line)
        m = list_manifest()
        correct(s, m)
        assert not m["fields"][1].get("sorted") and not m["fields"][1].get("descending")


def test_order_needs_one_list():
    s = statement("The first line contains n (1 ≤ n ≤ 100).",
                  "The next two lines contain n integers each (1 ≤ x ≤ 1000).", "The numbers are non-decreasing.")
    m = list_manifest()
    m["fields"].append({"name": "other", "kind": "ints", "min": 1, "max": 1000, "length_from": "n"})
    m["lines"].append(["other"])
    correct(s, m)
    assert not any(f.get("sorted") for f in m["fields"])


def test_rows_of_a_counted_binary_grid_become_one_matrix():
    s = statement("The input consists of three lines, each line contains four integers.",
                  "It is guaranteed that the grid consists of 9 zeroes and 3 ones.")
    m = {"schema_version": 2, "output": "tokens", "lines": [["r1"], ["r2"], ["r3"]],
         "fields": [{"name": "r%d" % i, "kind": "ints", "min": 0, "max": 1, "length": 4} for i in (1, 2, 3)]}
    evidence = [{"field": "r1", "attribute": "length", "quote": "4"}]
    kept, notes = binary_grid_from_counts(s, m, evidence)
    assert m["fields"] == [{"name": "grid", "kind": "matrix", "min": 0, "max": 1, "rows": 3, "cols": 4, "ones": 3}]
    assert m["lines"] == [["grid"]] and kept == [] and notes


def test_grid_counts_that_do_not_add_up_change_nothing():
    s = statement("The input consists of three lines, each line contains four integers.",
                  "It is guaranteed that the grid consists of 8 zeroes and 3 ones.")
    m = {"schema_version": 2, "output": "tokens", "lines": [["r1"], ["r2"], ["r3"]],
         "fields": [{"name": "r%d" % i, "kind": "ints", "min": 0, "max": 1, "length": 4} for i in (1, 2, 3)]}
    before = deepcopy(m)
    assert binary_grid_from_counts(s, m, []) == ([], []) and m == before


def test_counted_grid_is_cited_by_its_sentences():
    s = statement("The input consists of three lines, each line contains four integers.",
                  "It is guaranteed that the grid consists of 9 zeroes and 3 ones.")
    m = {"schema_version": 2, "output": "tokens", "lines": [["grid"]],
         "fields": [{"name": "grid", "kind": "matrix", "min": 0, "max": 1, "rows": 3, "cols": 4, "ones": 3}]}
    added, _ = cite(s, m, [])
    review = review_draft(s, m, added, [])
    assert review["uncited_attributes"] == []


def test_word_length_is_cited_from_a_counted_line_sentence():
    s = statement("The first line contains a single integer n (1 ≤ n ≤ 500).",
                  "Then n lines follow, each contains four integers, every integer is 0 or 1.")
    m = {"schema_version": 2, "output": "tokens", "lines": [["row"]], "repeat": {"min": 1, "max": 500},
         "fields": [{"name": "row", "kind": "ints", "min": 0, "max": 1, "length": 4}]}
    added, _ = cite(s, m, [])
    assert {"field": "row", "attribute": "length", "quote": "Then n lines follow, each contains four integers, every integer is 0 or 1."} in added


def test_separated_word_alphabet_is_listed_tokens_plus_separator():
    s = statement('The only line contains a word w of at most 50 characters, which uses digits 4, 5 and 6 separated by characters "*".')
    m = {"schema_version": 2, "output": "tokens", "lines": [["w"]],
         "fields": [{"name": "w", "kind": "word", "min": 1, "max": 50, "alphabet": "456*", "separator": "*"}]}
    quote = 'The only line contains a word w of at most 50 characters, which uses digits 4, 5 and 6 separated by characters "*".'
    review = review_draft(s, m, [{"field": "w", "attribute": "alphabet", "quote": quote}], [])
    assert "w.alphabet" not in review["uncited_attributes"]
    m["fields"][0]["alphabet"] = "4567*"
    review = review_draft(s, m, [{"field": "w", "attribute": "alphabet", "quote": quote}], [])
    assert "w.alphabet" in review["uncited_attributes"]
