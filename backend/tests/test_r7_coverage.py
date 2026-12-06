"""R7: per-clause coverage gate, exact arithmetic and relations, notes, and grounded citations.

Statements are synthetic or use the exact phrasings from the H4 audit (239A, 1371C, 1081C,
938B, 1492C, 1244A, 593A, 400A, 2152C, 1851D). No held-out problem is read.
"""
import string

from algoxray.problem_engine_v3 import canonical_ir, compile_ir, names_constraint
from algoxray.v4_clause_coverage import (_arith, clause_coverage, linear_relation, note_blocks, output_only,
                                         source_clauses, unrepresentable)
from algoxray.v4_contracts import parse_stdin
from algoxray.v4_draft_review import alphabet_supported, review_draft

ABSENT = "The statement does not provide any further input constraints."


def doc(inp, legend="Help Valera."):
    return "A. Task\n%s\nInput\n%s\nOutput\nPrint one integer.\n" % (legend, inp)


def ir(rows, evidence=(), unresolved=(ABSENT,), **extra):
    out = {"rows": rows, "output": {"policy": "tokens"}, "evidence": list(evidence), "unresolved": list(unresolved)}
    out.update(extra)
    return out


def run(statement, model_ir):
    return compile_ir(statement, model_ir)


def blocked(c, text):
    return any(text in b for b in c["compiler"]["blockers"])


def legal(manifest, stdin):
    try:
        parse_stdin(manifest, stdin)
        return True
    except ValueError:
        return False


def i(name, lo, hi):
    return {"name": name, "kind": "int", "min": lo, "max": hi}


# --- Task 1: every clause of a sentence is mapped on its own -------------------------------------

RATIO = doc("The first line of input contains three integers $$$y$$$, $$$k$$$, $$$n$$$ "
            "($$$1 \\le y, k, n \\le 10^9;$$$ $$$\\frac{n}{k}$$$ $$$\\le 10^5$$$).")


def test_ratio_clause_is_not_covered_by_the_other_bounds_of_its_sentence():
    note = "The constraint n/k <= 10^5 is not directly expressible in the constraint grammar."
    c = run(RATIO, ir([[i("y", 1, 10**9), i("k", 1, 10**9), i("n", 1, 10**9)]], unresolved=[note]))
    assert c["compiler"]["status"] == "needs_review"
    # r7/constraints: the compiler reads the clause into its exact constraint (n/k <= 10^5 as a
    # ratio); without it the clause blocks. Never mapped by the other bounds of the sentence.
    assert blocked(c, "Not represented: «(n)/(k) ≤ 10^5»") or \
        c["manifest"].get("constraints") == [{"le": [{"ratio": [{"ref": "n"}, {"ref": "k"}]}, 100000]}]
    # The model's own note names the dropped clause: it blocks, it is not an operator note.
    assert note in c["compiler"]["blockers"] and note not in c["compiler"]["model_notes"]


def test_plain_ratio_and_product_clauses_need_a_constraint():
    s = doc("The only line contains n and k (1 ≤ n, k ≤ 10^9, n/k ≤ 10^5, n·k ≤ 10^12).")
    c = run(s, ir([[i("n", 1, 10**9), i("k", 1, 10**9)]]))
    assert blocked(c, "n/k ≤ 10^5") and blocked(c, "n·k ≤ 10^12")


SUM_NE = doc("The first line contains a single integer $$$t$$$ ($$$1 \\le t \\le 1000$$$) — the number of test cases.\n"
             "For each test case, the only line contains four integers $$$a$$$, $$$b$$$, $$$n$$$, $$$m$$$ "
             "($$$0 \\le a,b,n,m \\le 10^{18}, n+m \\neq 0$$$).")
SUM_NE_ROWS = [[i("a", 0, 10**18), i("b", 0, 10**18), i("n", 0, 10**18), i("m", 0, 10**18)]]
SUM_NE_REPEAT = {"min": 1, "max": 1000, "quote": "1 \\le t \\le 1000"}


def test_sum_not_equal_clause_is_not_mapped_by_field_minimums():
    note = "The statement does not provide any constraints or guarantees between the fields of one input body."
    c = run(SUM_NE, ir(SUM_NE_ROWS, unresolved=[note], repeat=SUM_NE_REPEAT))
    # r7/constraints: either the clause blocks or the compiler read its exact constraint; the field
    # minimums alone never state it.
    exact = [{"ne": [{"add": [{"ref": "n"}, {"ref": "m"}]}, 0]}]
    assert blocked(c, "n+m ≠ 0") or c["manifest"].get("constraints") == exact
    plain = {**c["manifest"]}
    plain.pop("constraints", None)
    checks = review_draft(SUM_NE, plain, c["provenance"]["evidence"], [])["checks"]
    assert "n+m ≠ 0" in clause_coverage(SUM_NE, plain, c["provenance"]["evidence"], checks)["unmapped"]


def test_sum_not_equal_clause_is_mapped_by_a_constraint_naming_both_fields():
    quote = "For each test case, the only line contains four integers $$$a$$$, $$$b$$$, $$$n$$$, $$$m$$$ ($$$0 \\le a,b,n,m \\le 10^{18}, n+m \\neq 0$$$)."
    good = {"predicate": {"ne": [{"add": [{"ref": "n"}, {"ref": "m"}]}, 0]}, "quote": quote}
    c = run(SUM_NE, ir(SUM_NE_ROWS, repeat=SUM_NE_REPEAT, constraints=[good]))
    assert not blocked(c, "n+m ≠ 0"), c["compiler"]["blockers"]
    # A constraint quoting the same sentence about other fields does not state the clause.
    other = {"predicate": {"ne": [{"ref": "a"}, {"ref": "b"}]}, "quote": quote}
    c = run(SUM_NE, ir(SUM_NE_ROWS, repeat=SUM_NE_REPEAT, constraints=[other]))
    assert blocked(c, "n+m ≠ 0")


def test_value_excluded_by_not_equal_maps_only_when_outside_the_range():
    s = doc("The only line contains an integer x (0 ≤ x ≤ 100, x ≠ 0).")
    c = run(s, ir([[i("x", 0, 100)]]))
    # r7/constraints: the clause is read into the exact constraint x != 0, or it blocks.
    assert blocked(c, "x ≠ 0") or c["manifest"].get("constraints") == [{"ne": [{"ref": "x"}, 0]}]
    assert not legal(c["manifest"], "0") and legal(c["manifest"], "5")
    # 1..100 excludes 0, but then "0 <= x" is not the stated minimum: still not validated silently.
    c = run(s, ir([[i("x", 1, 100)]]))
    # r7/constraints: with the exact constraint x != 0 read from the clause the domain is the
    # stated one (0 <= x <= 100, x != 0 is 1..100); otherwise it must not validate silently.
    if c["manifest"].get("constraints") != [{"ne": [{"ref": "x"}, 0]}]:
        assert c["compiler"]["status"] == "needs_review"
    assert not legal(c["manifest"], "0") and legal(c["manifest"], "1") and legal(c["manifest"], "100")


OFF_BY_ONE = doc("The first and only line contains three integers $$$n$$$, $$$m$$$ and $$$k$$$ "
                 "($$$1 \\leq n,m \\leq 2000, 0 \\leq k \\leq n-1$$$) — the number of bricks, the number of colors, and the number of bricks.")


def test_relation_with_offset_maps_only_the_same_relation():
    rows = [[i("n", 1, 2000), i("m", 1, 2000), i("k", 0, 1999)]]
    wrong = run(OFF_BY_ONE, ir(rows, relations=[{"left": "n", "right": "k", "op": "ge"}]))
    # r7/constraints: the source chain's relation replaces the wider model relation n >= k; never kept.
    assert {"left": "n", "right": "k", "op": "ge"} not in wrong["manifest"].get("relations", [])
    assert not legal(wrong["manifest"], "5 3 5")
    from algoxray.v4_clause_coverage import clause_coverage as cc
    m = {**wrong["manifest"], "relations": [{"left": "n", "right": "k", "op": "ge"}]}
    checks = review_draft(OFF_BY_ONE, m, wrong["provenance"]["evidence"], [])["checks"]
    assert "0 ≤ k ≤ n-1" in cc(OFF_BY_ONE, m, wrong["provenance"]["evidence"], checks)["unmapped"]
    right = run(OFF_BY_ONE, ir(rows, relations=[{"left": "n", "right": "k", "op": "gt"}]))
    assert right["compiler"]["status"] == "draft_validated", right["compiler"]["blockers"]
    m = right["manifest"]
    assert legal(m, "5 3 4") and not legal(m, "5 3 5") and not legal(m, "1 1 1")


def test_source_chain_with_offset_adds_the_exact_relation():
    c = run(OFF_BY_ONE, ir([[i("n", 1, 2000), i("m", 1, 2000), i("k", 0, 1999)]]))
    # r7/constraints: one canonical form, the offset form (it generalises to k <= n-2).
    assert any("relation n ge k offset -1 added" in x for x in c["compiler"]["canonicalization"])
    assert c["manifest"]["relations"] == [{"left": "n", "op": "ge", "right": "k", "offset": -1}]
    assert not legal(c["manifest"], "5 3 5")


def test_linear_relation_is_exact():
    assert linear_relation("k", "≤", "n-1") == ("k", "<", "n")
    assert linear_relation("k", "<", "n+1") == ("k", "≤", "n")
    assert linear_relation("a+1", "≤", "b") == ("a", "<", "b")
    assert linear_relation("k", "≤", "n-2") is None
    assert linear_relation("k", "≤", "2n") is None
    assert linear_relation("k", "≤", "n") == ("k", "≤", "n")


PRIZES = doc("The first line contains one integer n (1 ≤ n ≤ 10^(5)) — the number of prizes.\n"
             "The second line contains n integers a1, a2, ..., an (2 ≤ ai ≤ 10^(6) - 1) — the positions of the prizes. "
             "No two prizes are located at the same position. Positions are given in ascending order.")


def test_arithmetic_bound_is_exact():
    assert _arith("10^6 - 1") == 999999 and _arith("2 · 10^5") == 200000 and _arith("2^31 - 1") == 2**31 - 1
    assert _arith("1 000 000") == 10**6 and _arith("-10^9") == -10**9 and _arith("n - 1") is None
    a = {"name": "a", "kind": "ints", "min": 2, "max": 10**6, "length_from": "n", "sorted": True, "unique": True}
    c = run(PRIZES, ir([[i("n", 1, 10**5)], [a]]))
    assert any("a.max 1000000 replaced by 999999" in x for x in c["compiler"]["canonicalization"])
    assert c["manifest"]["fields"][1]["max"] == 999999
    assert not legal(c["manifest"], "1\n1000000") and legal(c["manifest"], "1\n999999")
    assert c["compiler"]["status"] == "draft_validated", c["compiler"]["blockers"]


def test_no_two_items_maps_only_a_unique_list():
    a = {"name": "a", "kind": "ints", "min": 2, "max": 999999, "length_from": "n", "sorted": True}
    c = run(PRIZES, ir([[i("n", 1, 10**5)], [a]]))
    # "No two prizes are located at the same position" is the list's distinctness (cited, then mapped).
    assert any("a.unique set" in x for x in c["compiler"]["canonicalization"])
    assert c["compiler"]["status"] == "draft_validated", c["compiler"]["blockers"]
    assert not legal(c["manifest"], "2\n5 5") and legal(c["manifest"], "2\n5 6")
    s = doc("The first line contains n (1 ≤ n ≤ 100). The second line contains n integers a_i (1 ≤ a_i ≤ 100). "
            "No two adjacent integers are equal.")
    a = {"name": "a", "kind": "ints", "min": 1, "max": 100, "length_from": "n", "unique": True}
    assert blocked(run(s, ir([[i("n", 1, 100)], [a]])), "No two adjacent integers are equal")


BEAUTIFUL = ("C. Maximum width\nYour classmate has two strings: $$$s$$$ of length $$$n$$$ and $$$t$$$ of length $$$m$$$. "
             "Your classmate promised you that for the given strings $$$s$$$ and $$$t$$$ there is at least one beautiful sequence.\n"
             "Input\nThe first input line contains two integers $$$n$$$ and $$$m$$$ ($$$2 \\leq m \\leq n \\leq 2 \\cdot 10^5$$$) — the lengths of the strings $$$s$$$ and $$$t$$$.\n"
             "The following line contains a single string $$$s$$$ of length $$$n$$$, consisting of lowercase letters of the Latin alphabet.\n"
             "The last line contains a single string $$$t$$$ of length $$$m$$$, consisting of lowercase letters of the Latin alphabet.\n"
             "It is guaranteed that there is at least one beautiful sequence for the given strings.\n"
             "Output\nOutput one integer — the maximum width of a beautiful sequence.\n")


def word(name, size):
    return {"name": name, "kind": "word", "min": 2, "max": 200000, "alphabet": string.ascii_lowercase, "length_from": size}


def test_existence_guarantee_blocks_and_alphabet_is_cited():
    c = run(BEAUTIFUL, ir([[i("n", 2, 200000), i("m", 2, 200000)], [word("s", "n")], [word("t", "m")]],
                          relations=[{"left": "n", "right": "m", "op": "ge"}]))
    assert c["compiler"]["status"] == "needs_review"
    assert blocked(c, "there is at least one beautiful sequence")
    assert not blocked(c, "alphabet")  # "consisting of lowercase letters of the Latin alphabet" is cited


def test_subsequence_guarantee_is_an_unmapped_clause():
    s = doc("The first line contains a string s (1 ≤ |s| ≤ 100) of lowercase Latin letters. "
            "The second line contains a string t (1 ≤ |t| ≤ 100) of lowercase Latin letters. "
            "It is guaranteed that t is a subsequence of s.")
    w = lambda n: {"name": n, "kind": "word", "min": 1, "max": 100, "alphabet": string.ascii_lowercase}
    c = run(s, ir([[w("s")], [w("t")]]))
    assert blocked(c, "t is a subsequence of s")


def test_unparsed_comparison_blocks():
    cov = clause_coverage(doc("The only line contains n (1 ≤ n ≤ 100; \\sqrt{n} ≤ 7)."),
                          {"fields": [i("n", 1, 100)], "lines": [["n"]]}, [], [])
    assert any("sqrt" in x or "7" in x for x in cov["unmapped"]), cov["unmapped"]


def test_note_saying_unrepresentable_always_blocks():
    assert unrepresentable("The constraint n/k <= 10^5 is not directly expressible in the constraint grammar.")
    assert unrepresentable("This guarantee cannot be represented by the draft.")
    assert not unrepresentable("The statement does not provide any constraints or guarantees that cannot be expressed using the grammar.")
    cov = {"complete": True, "unmapped": [], "_source": "x", "_spans": []}
    assert note_blocks("n/k <= 10^5 is not representable", cov)
    # A relation that the statement never writes cannot be checked against a mapped clause: block.
    assert note_blocks("The statement gives no further constraint besides n/k <= 10^5.", cov)


def test_canonicalizer_keeps_notes_that_name_a_constraint():
    named = "The statement does not provide any constraints or guarantees between the fields of one input body except n+m != 0."
    plain = "The statement does not provide any constraints or guarantees between the fields of one input body."
    out, notes = canonical_ir({"rows": [], "output": {"policy": "tokens"}, "evidence": [], "unresolved": [named, plain]})
    assert out["unresolved"] == [named]
    assert names_constraint(named) and not names_constraint(plain)
    assert names_constraint("The constraint n/k is not directly expressible in the constraint grammar.")


# --- Task 2: spurious blockers -------------------------------------------------------------------

def test_stated_alphabets_are_supported():
    low = string.ascii_lowercase
    assert alphabet_supported(low, "a single string s of length n, consisting of lowercase letters of the Latin alphabet.")
    assert alphabet_supported(low, "The string consists of lowercase English letters.")
    assert alphabet_supported(string.ascii_uppercase, "The string consists only of uppercase Latin letters.")
    assert not alphabet_supported(low, "The string consists of the first k lowercase Latin letters.")
    assert not alphabet_supported(low, "The string consists of lowercase Latin letters from 'a' to 'e'.")
    assert not alphabet_supported(low, "lowercase letters")  # a bare phrase says nothing about one string


def test_alphabet_of_the_only_string_is_cited_from_its_sentence():
    s = doc("The first line of the input contains integer t (1 ≤ t ≤ 100). This value shows the number of sets of test data in the input. "
            "Next follows the description of each of the t tests on a separate line.\n"
            "The description of each test is a string consisting of 12 characters, each character is either \"X\", or \"O\". "
            "The i-th character of the string shows the character that is written on the i-th card from the start.")
    cards = {"name": "cards", "kind": "word", "min": 12, "max": 12, "alphabet": "XO"}
    size = "The description of each test is a string consisting of 12 characters"
    c = run(s, ir([[cards]], evidence=[{"field": "cards", "attribute": a, "quote": size} for a in ("min", "max")],
                  repeat={"min": 1, "max": 100, "quote": "1 ≤ t ≤ 100"}))
    assert c["compiler"]["status"] == "draft_validated", c["compiler"]["blockers"]
    m = c["manifest"]
    assert legal(m, "1\nOXXXOXOOXOOX") and not legal(m, "1\nOXXXOXOOXOOA") and not legal(m, "1\nOXXXOXOOXOO")


def test_count_of_lines_is_cited_through_markup():
    s = doc("The first line contains two integers $$$n$$$ and $$$q$$$ ($$$1 \\le n, q \\le 1000$$$).\n"
            "Then $$$q$$$ lines follow. The $$$i$$$-th of them contains two integers $$$l_i$$$ and $$$x_i$$$ ($$$1 \\le l_i, x_i \\le 1000$$$).")
    rec = {"name": "queries", "kind": "records", "count_from": "q", "columns": [i("l", 1, 1000), i("x", 1, 1000)]}
    c = run(s, ir([[i("n", 1, 1000), i("q", 1, 1000)], [rec]]))
    assert not blocked(c, "queries.count_from"), c["compiler"]["blockers"]


def test_length_offset_is_cited_from_n_minus_one_numbers():
    s = doc("The first line contains n (2 ≤ n ≤ 100). The second line contains n - 1 integers p_2, p_3, \\ldots, p_n (1 ≤ p_i ≤ 100).")
    p = {"name": "p", "kind": "ints", "min": 1, "max": 100, "length_from": "n", "length_offset": -1}
    c = run(s, ir([[i("n", 2, 100)], [p]]))
    assert not blocked(c, "length_offset"), c["compiler"]["blockers"]
    assert c["compiler"]["status"] == "draft_validated", c["compiler"]["blockers"]
    assert legal(c["manifest"], "3\n1 2") and not legal(c["manifest"], "3\n1 2 3")


HACKS = doc("The first line of the input contains one integer t (1 ≤ t ≤ 100) — the number of test cases in the input. Then the test cases follow.\n"
            "Each test case is described by one line containing five integers $$$a$$$, $$$b$$$, $$$c$$$, $$$d$$$ and $$$k$$$, separated by spaces "
            "($$$1 \\le a, b, c, d, k \\le 100$$$) — the numbers.\n"
            "In hacks it is allowed to use only one test case in the input, so $$$t = 1$$$ should be satisfied.")


def test_hack_only_sentence_is_not_an_input_guarantee():
    rows = [[i(x, 1, 100) for x in "abcdk"]]
    c = run(HACKS, ir(rows, repeat={"min": 1, "max": 100, "quote": "1 ≤ t ≤ 100"}))
    assert c["compiler"]["status"] == "draft_validated", c["compiler"]["blockers"]
    assert any(x.startswith("hack-only sentence") for x in c["compiler"]["canonicalization"])
    assert legal(c["manifest"], "2\n1 1 1 1 1\n2 2 2 2 2")
    # A guarantee that merely mentions hacks later in the sentence is still read.
    _, found = source_clauses(doc("It is guaranteed that n ≤ 5, also in hacks."))
    assert any("n ≤ 5" in text for _, text, _, _ in found)


def test_negations_are_never_requirements():
    s = doc("The first line of the input contains number n (1 ≤ n ≤ 100) — the number of words. Following are n lines, each of them contains one word. "
            "The words are not guaranteed to be distinct, in this case you are allowed to use a word as many times as it appears in the input.")
    cov = clause_coverage(s, {"fields": [i("n", 1, 100)], "lines": [["n"]]}, [], [])
    assert not any("distinct" in x for x in cov["unmapped"]), cov["unmapped"]
    s = doc("The second line contains n integers a_i (1 ≤ a_i ≤ 100), not necessarily sorted; values may be equal.")
    cov = clause_coverage(s, {"fields": [{"name": "a", "kind": "ints", "min": 1, "max": 100, "length": 3}], "lines": [["a"]]}, [], [])
    assert not any("sorted" in x for x in cov["unmapped"]), cov["unmapped"]
    # "can"/"may" do not negate: the distinctness stays a requirement.
    s = doc("The second line contains n integers a_i (1 ≤ a_i ≤ 100); they can be any distinct integers.")
    cov = clause_coverage(s, {"fields": [{"name": "a", "kind": "ints", "min": 1, "max": 100, "length": 3}], "lines": [["a"]]}, [], [])
    assert any("distinct" in x for x in cov["unmapped"]), cov["unmapped"]


def test_negated_distinctness_never_sets_unique():
    s = doc("The first line contains n (1 ≤ n ≤ 100). The second line contains n integers a_i (1 ≤ a_i ≤ 100). "
            "The integers are not guaranteed to be distinct.")
    a = {"name": "a", "kind": "ints", "min": 1, "max": 100, "length_from": "n"}
    c = run(s, ir([[i("n", 1, 100)], [a]]))
    assert not c["manifest"]["fields"][1].get("unique")
    assert legal(c["manifest"], "2\n5 5")


def test_output_format_notes_do_not_block_but_input_notes_do():
    assert output_only("Print the answer without leading zeros.")
    assert not output_only("Any of the valid answers may be printed.")
    assert not output_only("You can print each letter in any case.")
    assert not output_only("The output must be printed for each input n.")
    s = doc("The only line contains n (1 ≤ n ≤ 100).")
    c = run(s, ir([[i("n", 1, 100)]], unresolved=["Print the answer without leading zeros."]))
    assert c["compiler"]["status"] == "draft_validated" and c["compiler"]["model_notes"]
    c = run(s, ir([[i("n", 1, 100)]], unresolved=["If several answers exist, print any of them."]))
    assert c["compiler"]["status"] == "needs_review"
    c = run(s, ir([[i("n", 1, 100)]], unresolved=["n must be even, which is not representable."]))
    assert c["compiler"]["status"] == "needs_review"


# --- details of the clause reader -----------------------------------------------------------------

def test_equalities_map_only_the_exact_value_set():
    s = doc("The first line contains n (1 ≤ n ≤ 100). The next line contains n integers a_1, a_2, \\ldots, a_n (a_i = 0 or a_i = 1).")
    a = lambda hi: {"name": "a", "kind": "ints", "min": 0, "max": hi, "length_from": "n"}
    assert not blocked(run(s, ir([[i("n", 1, 100)], [a(1)]])), "a_i = ")
    s5 = doc("The only line contains an integer x (x = 5).")
    assert blocked(run(s5, ir([[i("x", 5, 10)]], evidence=[{"field": "x", "attribute": "min", "quote": "x = 5"}])), "x = 5")


def test_length_groups_subscripts_and_ellipses_are_read():
    s = doc("The first line contains q (1 ≤ q ≤ 2000). Each test case consists of two lines, containing strings s and t (1 ≤ |s|, |t| ≤ 20). "
            "Each character in each of these strings is either 'a' or 'b'.")
    w = lambda n: {"name": n, "kind": "word", "min": 1, "max": 20, "alphabet": "ab"}
    c = run(s, ir([[w("s")], [w("t")]], repeat={"min": 1, "max": 2000, "quote": "1 ≤ q ≤ 2000"}))
    assert c["compiler"]["status"] == "draft_validated", c["compiler"]["blockers"]
    grid = doc("The first line contains n (1 ≤ n ≤ 100). Then n lines follow, each with n characters a_{i,j} (0 \\leq a_{i,j} \\leq 1).")
    _, found = source_clauses(grid)
    assert not any(text.startswith("j}") for _, text, _, _ in found)
    order = doc("The first line contains n (1 ≤ n ≤ 100). The second line contains n integers x_1, x_2, \\ldots, x_n (1 ≤ x_1 < x_2 < \\ldots < x_n ≤ 10^8).")
    x = {"name": "x", "kind": "ints", "min": 1, "max": 10**8, "length_from": "n", "sorted": True, "unique": True}
    assert run(order, ir([[i("n", 1, 100)], [x]]))["compiler"]["status"] == "draft_validated"


def test_neighbour_order_written_with_previous_index_sets_the_order():
    s = doc("The first line contains n (2 ≤ n ≤ 100). The second line contains n integers a_i (1 ≤ a_i ≤ 10^9), a_{i-1} < a_i.")
    a = {"name": "a", "kind": "ints", "min": 1, "max": 10**9, "length_from": "n"}
    c = run(s, ir([[i("n", 2, 100)], [a]]))
    f = c["manifest"]["fields"][1]
    assert f.get("sorted") and f.get("unique")
    assert not legal(c["manifest"], "2\n5 5") and not legal(c["manifest"], "2\n6 5")


def test_verbal_comparison_needs_its_own_fields():
    s = doc("The first line contains n and m (1 ≤ m ≤ n ≤ 100). "
            "It is guaranteed that there is at least one valid arrangement of the boxes.")
    c = run(s, ir([[i("n", 1, 100), i("m", 1, 100)]], relations=[{"left": "n", "right": "m", "op": "ge"}]))
    assert blocked(c, "at least one valid arrangement")


# --- checker review of a2bd4a8 ------------------------------------------------------------------

LIST = "The first line contains n (1 ≤ n ≤ 100). The second line contains n integers a_i (1 ≤ a_i ≤ 100). "


def a_list(**flags):
    return {"name": "a", "kind": "ints", "min": 1, "max": 100, "length_from": "n", **flags}


def test_r1_no_two_with_other_properties_is_not_distinctness():
    for clause in ("No two numbers have the same remainder modulo 3.", "No two of them share a prime divisor.",
                   "No two elements have equal parity.", "No two numbers are equal modulo 3."):
        c = run(doc(LIST + clause), ir([[i("n", 1, 100)], [a_list()]]))
        assert not c["manifest"]["fields"][1].get("unique"), clause
        assert c["compiler"]["status"] == "needs_review", clause
        assert blocked(c, clause.rstrip(".")[:30]), (clause, c["compiler"]["blockers"])


def test_r1_identical_strings_never_map_to_an_integer_list():
    s = doc(LIST + "Each of the next n lines contains a string of lowercase Latin letters. No two strings are identical.")
    c = run(s, ir([[i("n", 1, 100)], [a_list(unique=True)]]))
    assert blocked(c, "No two strings are identical")


def test_r1_equal_values_of_the_named_list_only():
    s = doc("The first line contains n (1 ≤ n ≤ 100). The second line contains n integers a_i (1 ≤ a_i ≤ 100) "
            "and the third line n integers b_i (1 ≤ b_i ≤ 100). No two b_i are equal.")
    b = {"name": "b", "kind": "ints", "min": 1, "max": 100, "length_from": "n"}
    c = run(s, ir([[i("n", 1, 100)], [a_list()], [b]]))
    assert not c["manifest"]["fields"][1].get("unique")
    assert c["manifest"]["fields"][2].get("unique")


def test_r2_sentence_about_hacks_and_tests_is_read():
    s = doc("The only line contains n (1 ≤ n ≤ 100).\nHacks and tests both satisfy n ≤ 50.")
    c = run(s, ir([[i("n", 1, 100)]]))
    assert c["compiler"]["status"] == "needs_review" and blocked(c, "n ≤ 50")


def test_r3_input_facts_in_output_words_block():
    assert not output_only("The answer is printed for an n that is always even.")
    assert not output_only("Print the answer assuming the array is a permutation.")
    assert not output_only("Print k lines.", ["k"])
    assert output_only("Print the answer without leading zeros.", ["n", "k"])
    s = doc("The only line contains n (1 ≤ n ≤ 100).")
    c = run(s, ir([[i("n", 1, 100)]], unresolved=["The answer is printed for an n that is always even."]))
    assert c["compiler"]["status"] == "needs_review"


def test_r4_negation_stays_in_its_own_clause():
    from algoxray.v4_clause_coverage import WORDS, stated
    distinct = dict(WORDS)["unique"]
    for text in ("The numbers are not zero and are pairwise distinct", "The values are never repeated and always distinct",
                 "The values are not sorted, distinct", "The values are necessarily distinct"):
        assert stated(distinct, text) is not None, text
    for text in ("The values are not guaranteed to be distinct", "The values are not necessarily distinct",
                 "The values are neither sorted nor distinct"):
        assert stated(distinct, text) is None, text
    c = run(doc(LIST + "The numbers are not zero and are pairwise distinct."), ir([[i("n", 1, 100)], [a_list()]]))
    assert c["manifest"]["fields"][1].get("unique")


def test_g1_properties_of_a_field_must_be_stated():
    for inp, said in (("The only line contains n (1 ≤ n ≤ 10^5, n is not divisible by 3).", "n is not divisible by 3"),
                      ("The only line contains an integer n (1 ≤ n ≤ 10^5). n is a power of two.", "n is a power of two"),
                      ("The only line contains an integer n (1 ≤ n ≤ 10^5). It is known that n is prime.", "n is prime")):
        c = run(doc(inp), ir([[i("n", 1, 10**5)]]))
        assert c["compiler"]["status"] == "needs_review" and blocked(c, said), (inp, c["compiler"]["blockers"])
    c = run(doc(LIST.replace("1 ≤ a_i", "2 ≤ a_i") + "All a_i are pairwise coprime."),
            ir([[i("n", 1, 100)], [{"name": "a", "kind": "ints", "min": 2, "max": 100, "length_from": "n"}]]))
    assert blocked(c, "pairwise coprime")
    # A definition is not a property: "n is the number of boxes" needs nothing more.
    c = run(doc("The first line contains n (1 ≤ n ≤ 100), where n is the number of boxes."), ir([[i("n", 1, 100)]]))
    assert c["compiler"]["status"] == "draft_validated", c["compiler"]["blockers"]


XY = "The only line contains x and y (1 ≤ x, y ≤ 100, x ≠ y)."


def test_g2_relation_needs_a_constraint_about_every_field():
    s = doc(XY)
    rows = [[i("x", 1, 100), i("y", 1, 100)]]
    wrong = {"predicate": {"ne": [{"ref": "x"}, 0]}, "quote": XY}
    assert blocked(run(s, ir(rows, constraints=[wrong])), "x ≠ y")
    right = {"predicate": {"ne": [{"ref": "x"}, {"ref": "y"}]}, "quote": XY}
    c = run(s, ir(rows, constraints=[right]))
    assert c["compiler"]["status"] == "draft_validated", c["compiler"]["blockers"]


NMK = "The only line contains n, m and k (1 ≤ n, m, k ≤ 100, n + m ≤ k, n · m ≤ k)."


def test_g2_g3_constraint_must_assert_the_same_comparison():
    s = doc(NMK)
    rows = [[i("n", 1, 100), i("m", 1, 100), i("k", 1, 100)]]
    parity = {"predicate": {"eq": [{"mod": [{"ref": "n"}, 2]}, 0]}, "quote": NMK}
    c = run(s, ir(rows, constraints=[parity]))
    assert blocked(c, "n + m ≤ k") and blocked(c, "n · m ≤ k")
    exact = {"predicate": {"all": [{"le": [{"add": [{"ref": "n"}, {"ref": "m"}]}, {"ref": "k"}]},
                                   {"le": [{"mul": [{"ref": "m"}, {"ref": "n"}]}, {"ref": "k"}]}]}, "quote": NMK}
    c = run(s, ir(rows, constraints=[exact]))
    assert not blocked(c, "n + m ≤ k") and not blocked(c, "n · m ≤ k"), c["compiler"]["blockers"]


NK = "The only line contains n and k (1 ≤ n, k ≤ 100, n·k ≤ 1000)."


def test_g3_operator_and_number_must_match_exactly():
    s = doc(NK)
    rows = [[i("n", 1, 100), i("k", 1, 100)]]
    for predicate in ({"le": [{"add": [{"ref": "n"}, {"ref": "k"}]}, 1000]},   # other operator
                      {"le": [{"mul": [{"ref": "n"}, {"ref": "k"}]}, 1001]},   # off by one, wider
                      {"lt": [{"mul": [{"ref": "n"}, {"ref": "k"}]}, 1000]}):  # off by one, narrower
        assert blocked(run(s, ir(rows, constraints=[{"predicate": predicate, "quote": NK}])), "n·k ≤ 1000"), predicate
    # Exact equivalences are accepted: "< 1001" is "<= 1000" on integers, sides may be swapped.
    for predicate in ({"lt": [{"mul": [{"ref": "n"}, {"ref": "k"}]}, 1001]}, {"ge": [1000, {"mul": [{"ref": "k"}, {"ref": "n"}]}]}):
        assert not blocked(run(s, ir(rows, constraints=[{"predicate": predicate, "quote": NK}])), "n·k ≤ 1000"), predicate


def test_g3_ratio_is_stated_only_by_its_exact_product_form():
    quote = "The first line of input contains three integers $$$y$$$, $$$k$$$, $$$n$$$ ($$$1 \\le y, k, n \\le 10^9;$$$ $$$\\frac{n}{k}$$$ $$$\\le 10^5$$$)."
    rows = [[i("y", 1, 10**9), i("k", 1, 10**9), i("n", 1, 10**9)]]
    product = {"predicate": {"le": [{"ref": "n"}, {"mul": [100000, {"ref": "k"}]}]}, "quote": quote}
    assert not blocked(run(RATIO, ir(rows, constraints=[product])), "(n)/(k)")
    # floor(n / 10^5) <= k allows n = 10^5*k + 1: not the stated ratio.
    floor = {"predicate": {"le": [{"div": [{"ref": "n"}, 100000]}, {"ref": "k"}]}, "quote": quote}
    assert blocked(run(RATIO, ir(rows, constraints=[floor])), "(n)/(k)")


# --- checker re-check of bd2f13c ----------------------------------------------------------------

def test_d1_non_guarantees_are_never_predicates():
    for clause in ("The a_i are not guaranteed to be distinct.", "The a_i are not necessarily distinct."):
        c = run(doc(LIST + clause), ir([[i("n", 1, 100)], [a_list()]]))
        assert c["compiler"]["status"] == "draft_validated", (clause, c["compiler"]["blockers"])
        assert legal(c["manifest"], "2\n5 5")


def test_d1_range_implied_properties_map_by_the_range():
    def ints(name, lo, hi):
        return {"name": name, "kind": "ints", "min": lo, "max": hi, "length_from": "n"}
    base = "The first line contains n (1 ≤ n ≤ 100). The second line contains n integers %s_i. "
    for clause, name, good, bad in (("Each a_i is either 0 or 1.", "a", (0, 1), (0, 5)),
                                    ("Each t_i is 1 or 2.", "t", (1, 2), (1, 3)),
                                    ("All a_i are positive.", "a", (1, 100), (0, 100))):
        s = doc(base % name + clause)
        ok = run(s, ir([[i("n", 1, 100)], [ints(name, *good)]],
                       evidence=[{"field": name, "attribute": a, "quote": clause} for a in ("min", "max")]))
        assert not any("Not represented" in b for b in ok["compiler"]["blockers"]), (clause, ok["compiler"]["blockers"])
        wrong = run(s, ir([[i("n", 1, 100)], [ints(name, *bad)]]))
        assert blocked(wrong, clause.rstrip(".").split(" ", 1)[1][:12]) or wrong["compiler"]["status"] == "needs_review", clause
    s = doc("The only line contains x (x ≤ 100). x is non-negative.")
    assert run(s, ir([[i("x", 0, 100)]], evidence=[{"field": "x", "attribute": "min", "quote": "x is non-negative"}]))["compiler"]["status"] == "draft_validated"
    assert blocked(run(s, ir([[i("x", -5, 100)]])), "x is non-negative")
    s = doc("The only line contains k1 and k2 (k1, k2 ≤ 1000). k1 and k2 are non-negative.")
    c = run(s, ir([[i("k1", 0, 1000), i("k2", 0, 1000)]],
                  evidence=[{"field": f, "attribute": "min", "quote": "k1 and k2 are non-negative"} for f in ("k1", "k2")]))
    assert not any("non-negative" in b for b in c["compiler"]["blockers"]), c["compiler"]["blockers"]


def test_d1_parity_sentence_is_a_real_property():
    s = doc("The only line contains an integer n (2 ≤ n ≤ 100). n is even.")
    # The gate: a parity atom that only the exact parity constraint maps (also when the
    # sentence does not start with a capital and so is read together with the one before).
    m = {"fields": [i("n", 2, 100)], "lines": [["n"]]}
    cov = clause_coverage(s, m, [], [])
    assert any(a["kind"] == "parity" and not a["mapped_by"] for c in cov["clauses"] for a in c["atoms"])
    wrong = clause_coverage(s, m, [], [], [({"ne": [{"mod": [{"ref": "n"}, 3]}, 0]}, "n is even.")])
    assert any(a["kind"] == "parity" and not a["mapped_by"] for c in wrong["clauses"] for a in c["atoms"])
    right = clause_coverage(s, m, [], [], [({"eq": [{"mod": [{"ref": "n"}, 2]}, 0]}, "n is even.")])
    assert all(a["mapped_by"] for c in right["clauses"] if "even" in c["text"] for a in c["atoms"] if a["kind"] == "parity")
    # The compiler derives that exact constraint from the sentence; the draft is then exact.
    c = run(s, ir([[i("n", 2, 100)]]))
    assert not legal(c["manifest"], "3") and legal(c["manifest"], "4")


def test_d2_negation_distributes_over_a_coordinated_list():
    for clause in ("The numbers are not necessarily sorted or distinct.",
                   "It is not guaranteed that the numbers are sorted or distinct.",
                   "The numbers are neither sorted nor distinct."):
        c = run(doc(LIST + clause), ir([[i("n", 1, 100)], [a_list()]]))
        f = c["manifest"]["fields"][1]
        assert not f.get("unique") and not f.get("sorted"), clause
        assert legal(c["manifest"], "2\n5 5") and legal(c["manifest"], "2\n6 5"), clause


def test_d3_properties_next_to_other_atoms_and_other_wordings():
    cases = (("The only line contains n (1 ≤ n ≤ 1024). n is a power of two not exceeding 1024.", "power of two"),
             ("The only line contains n and k (1 ≤ n, k ≤ 100). k divides n.", "k divides n"),
             ("The only line contains n (1 ≤ n ≤ 100). n must be prime.", "must be prime"))
    for inp, said in cases:
        rows = [[i("n", 1, 1024 if "1024" in inp else 100)] + ([i("k", 1, 100)] if "k divides" in inp else [])]
        c = run(doc(inp), ir(rows))
        assert c["compiler"]["status"] == "needs_review" and blocked(c, said), (inp, c["compiler"]["blockers"])
    for clause, said in (("All a_i are integers divisible by 3.", "divisible by 3"), ("All numbers are pairwise coprime.", "coprime")):
        c = run(doc(LIST + clause), ir([[i("n", 1, 100)], [a_list()]]))
        assert blocked(c, said), (clause, c["compiler"]["blockers"])
    s = doc("The only line contains a string s of lowercase Latin letters (1 ≤ |s| ≤ 100). The string is a palindrome.")
    w = {"name": "s", "kind": "word", "min": 1, "max": 100, "alphabet": string.ascii_lowercase}
    assert blocked(run(s, ir([[w]])), "palindrome")


def test_d4_qualified_equality_is_not_distinctness():
    for clause in ("No two numbers are equal, except zeros.", "No two numbers are the same distance apart.",
                   "No two friends are the same age."):
        c = run(doc(LIST + clause), ir([[i("n", 1, 100)], [a_list(min=0)]]))
        assert not c["manifest"]["fields"][1].get("unique"), clause
        assert c["compiler"]["status"] == "needs_review", clause


def test_quoted_characters_of_the_only_string_map_by_its_alphabet():
    s = doc("The only line contains a string s (1 ≤ |s| ≤ 10). The i-th character of the string is either \".\" or \"-\".")
    w = lambda alphabet: [[{"name": "s", "kind": "word", "min": 1, "max": 10, "alphabet": alphabet}]]
    assert not blocked(run(s, ir(w(".-"))), "either")
    assert blocked(run(s, ir(w(".-#"))), "either")


# --- checker round 3 (after the merge into r6/engine-upgrades) ------------------------------------

def gate(statement, fields, constraints=()):
    """Unmapped clause texts of the gate alone (no compiler derivations)."""
    m = {"fields": fields, "lines": [[f["name"] for f in fields]]}
    return clause_coverage(statement, m, [], [], list(constraints))["unmapped"]


def test_e1_a_property_is_mapped_only_by_a_constraint_that_states_it():
    s = doc("The only line contains n (1 ≤ n ≤ 1024). n is a power of two.")
    c = run(s, ir([[i("n", 1, 1024)]], constraints=[{"predicate": {"le": [{"ref": "n"}, 1024]}, "quote": "n is a power of two."}]))
    assert c["compiler"]["status"] == "needs_review" and blocked(c, "power of two")
    s = doc("The only line contains n and k (1 ≤ n, k ≤ 100). k divides n.")
    c = run(s, ir([[i("n", 1, 100), i("k", 1, 100)]], constraints=[{"predicate": {"ge": [{"ref": "k"}, 1]}, "quote": "k divides n."}]))
    assert c["compiler"]["status"] == "needs_review" and blocked(c, "k divides n")
    s = doc("The only line contains n (1 ≤ n ≤ 100). n is divisible by 3.")
    three = {"eq": [{"mod": [{"ref": "n"}, 3]}, 0]}
    assert not any("divisible" in x for x in gate(s, [i("n", 1, 100)], [(three, "n is divisible by 3.")]))
    assert any("divisible" in x for x in gate(s, [i("n", 1, 100)], [({"eq": [{"mod": [{"ref": "n"}, 2]}, 0]}, "n is divisible by 3.")]))
    s = doc("The only line contains n (1 ≤ n ≤ 100). n is not divisible by 3.")
    assert not any("divisible" in x for x in gate(s, [i("n", 1, 100)], [({"ne": [{"mod": [{"ref": "n"}, 3]}, 0]}, "n is not divisible by 3.")]))
    assert any("divisible" in x for x in gate(s, [i("n", 1, 100)], [(three, "n is not divisible by 3.")]))


def test_e1_coordinated_subjects_need_every_field():
    s = doc("The only line contains x and y (1 ≤ x, y ≤ 100). x and y are even.")
    xy = [i("x", 1, 100), i("y", 1, 100)]
    even = lambda f: {"eq": [{"mod": [{"ref": f}, 2]}, 0]}
    assert any("x and y are even" in x for x in gate(s, xy, [(even("y"), "x and y are even.")]))
    assert not any("even" in x for x in gate(s, xy, [({"all": [even("x"), even("y")]}, "x and y are even.")]))
    s = doc("The only line contains a, b and c (b ≤ 100, a ≤ 100, c ≤ 100). Both a and b are positive, and c is non-negative.")
    assert any("positive" in x for x in gate(s, [i("a", 1, 100), i("b", 0, 100), i("c", 0, 100)]))
    assert not any("positive" in x for x in gate(s, [i("a", 1, 100), i("b", 1, 100), i("c", 0, 100)]))
    s = doc("The only line contains a, b and c (1 ≤ a, b, c ≤ 100). a, b and c are odd.")
    odd = lambda f: {"eq": [{"mod": [{"ref": f}, 2]}, 1]}
    abc = [i("a", 1, 100), i("b", 1, 100), i("c", 1, 100)]
    assert any("odd" in x for x in gate(s, abc, [({"all": [odd("a"), odd("b")]}, "a, b and c are odd.")]))
    assert not any("odd" in x for x in gate(s, abc, [({"all": [odd("a"), odd("b"), odd("c")]}, "a, b and c are odd.")]))


def test_distinct_scalars_never_map_to_an_unrelated_unique_list():
    s = doc("The first line contains a and b (1 ≤ a, b ≤ 100). a and b are distinct. "
            "The second line contains 3 integers c_i (1 ≤ c_i ≤ 100), all distinct.")
    fields = [i("a", 1, 100), i("b", 1, 100), {"name": "c", "kind": "ints", "min": 1, "max": 100, "length": 3, "unique": True}]
    assert any("a and b are distinct" in x for x in gate(s, fields))
    assert not any("a and b are distinct" in x for x in gate(s, fields, [({"ne": [{"ref": "a"}, {"ref": "b"}]}, "a and b are distinct.")]))
    # "n - the length of the permutation": the list counted by n (1638C).
    s = doc("The first line contains n (1 ≤ n ≤ 100) — the length of the permutation. The second line contains n integers p_i (1 ≤ p_i ≤ n).")
    p = {"name": "p", "kind": "ints", "min": 1, "max": 100, "length_from": "n", "max_from": "n", "unique": True}
    assert not any("permutation" in x for x in gate(s, [i("n", 1, 100), p]))


def test_e2_wordings_that_state_or_deny_nothing_more():
    for clause, flags, ok in (("The numbers are neither sorted nor distinct.", {}, "2\n5 5"),
                              ("The numbers are not zero.", {}, "2\n5 5"),
                              ("The numbers are necessarily distinct.", {"unique": True}, "2\n5 6"),
                              ("The numbers are never repeated.", {}, "2\n5 6"),
                              ("No two numbers are equal to each other.", {}, "2\n5 6")):
        c = run(doc(LIST + clause), ir([[i("n", 1, 100)], [a_list(**flags)]]))
        assert c["compiler"]["status"] == "draft_validated", (clause, c["compiler"]["blockers"])
        assert legal(c["manifest"], ok), clause
        if "repeated" in clause or "each other" in clause or "necessarily" in clause:
            assert not legal(c["manifest"], "2\n5 5"), clause
    s = doc("The first line contains n (1 ≤ n ≤ 100). The second line contains n integers a_i (-5 ≤ a_i ≤ 100). The numbers are not zero.")
    c = run(s, ir([[i("n", 1, 100)], [a_list(min=-5)]]))
    assert blocked(c, "not zero")


# --- checker round 5 ------------------------------------------------------------------------------

def test_da_shared_predicate_over_every_coordinated_field():
    xy = [i("x", 1, 100), i("y", 1, 100)]
    even = lambda f: {"eq": [{"mod": [{"ref": f}, 2]}, 0]}
    for inp, quote in (("The only line contains x and y (1 ≤ x, y ≤ 100, x, y are even).", "1 ≤ x, y ≤ 100, x, y are even"),
                       ("The only line contains x and y (1 ≤ x, y ≤ 100). x and y both are even.", "x and y both are even."),
                       ("The only line contains x and y (1 ≤ x, y ≤ 100). x is even and so is y.", "x is even and so is y.")):
        s = doc(inp)
        assert any("even" in u or "so is y" in u for u in gate(s, xy, [(even("y"), quote)])), inp
        assert any("even" in u or "so is y" in u for u in gate(s, xy, [(even("x"), quote)])), inp
        assert not any("even" in u or "so is y" in u for u in gate(s, xy, [({"all": [even("x"), even("y")]}, quote)])), inp
        # The compiled draft: only y's parity in the draft never validates.
        c = run(s, ir([xy], constraints=[{"predicate": even("y"), "quote": quote}]))
        assert c["compiler"]["status"] == "needs_review" or not legal(c["manifest"], "3 4"), inp


def test_db_input_wide_distinctness_needs_every_list():
    s = doc("The first line contains n and m (1 ≤ n, m ≤ 100). The second line contains n integers a_i (1 ≤ a_i ≤ 100). "
            "The third line contains m integers b_i (1 ≤ b_i ≤ 100). All numbers in the input are distinct.")
    a = {"name": "a", "kind": "ints", "min": 1, "max": 100, "length_from": "n", "unique": True}
    b = {"name": "b", "kind": "ints", "min": 1, "max": 100, "length_from": "m", "unique": True}
    c = run(s, ir([[i("n", 1, 100), i("m", 1, 100)], [a], [b]]))
    assert c["compiler"]["status"] == "needs_review" and blocked(c, "All numbers in the input are distinct")
    for clause in ("All the given numbers are distinct.", "No two numbers in the input are equal."):
        c = run(s.replace("All numbers in the input are distinct.", clause), ir([[i("n", 1, 100), i("m", 1, 100)], [a], [b]]))
        assert c["compiler"]["status"] == "needs_review", clause
    # One list only: "all the given numbers" is that list.
    s1 = doc(LIST + "All the given numbers are distinct.")
    c = run(s1, ir([[i("n", 1, 100)], [a_list()]]))
    assert c["compiler"]["status"] == "draft_validated", c["compiler"]["blockers"]
    assert not legal(c["manifest"], "2\n5 5")


def test_group_of_fields_without_a_leading_number_is_cited():
    s = doc("The only line contains x and y (x, y ≤ 100, x ≥ 1, y ≥ 1).")
    c = run(s, ir([[i("x", 1, 100), i("y", 1, 100)]]))
    assert not blocked(c, "x.max") and not blocked(c, "y.max"), c["compiler"]["blockers"]
    assert c["compiler"]["status"] == "draft_validated", c["compiler"]["blockers"]


# --- checker notes on 648a309 -------------------------------------------------------------------

TWO_LISTS = ("The first line contains n and m (1 ≤ n, m ≤ 100). The second line contains n integers a_i (1 ≤ a_i ≤ 100). "
             "The third line contains m integers b_i (1 ≤ b_i ≤ 100). ")


def test_dbp_unnamed_distinctness_never_guesses_one_of_several_lists():
    a = {"name": "a", "kind": "ints", "min": 1, "max": 100, "length_from": "n", "unique": True}
    b = {"name": "b", "kind": "ints", "min": 1, "max": 100, "length_from": "m", "unique": True}
    for clause in ("The given numbers are pairwise distinct.", "All of the numbers are distinct.",
                   "These numbers are pairwise distinct.", "The numbers in the two arrays are pairwise distinct."):
        c = run(doc(TWO_LISTS + clause), ir([[i("n", 1, 100), i("m", 1, 100)], [a], [b]]))
        assert c["compiler"]["status"] == "needs_review", (clause, c["compiler"]["blockers"])
    # A clause that names its list still maps by that list's unique.
    c = run(doc(TWO_LISTS + "The numbers b_i are pairwise distinct."), ir([[i("n", 1, 100), i("m", 1, 100)], [a], [b]]))
    assert not any("pairwise distinct" in x for x in c["compiler"]["blockers"]), c["compiler"]["blockers"]


def test_dap_other_ellipsis_wordings_repeat_the_predicate():
    xy = [i("x", 1, 100), i("y", 1, 100)]
    even = lambda f: {"eq": [{"mod": [{"ref": f}, 2]}, 0]}
    for tail in ("x is even, as is y.", "x is even, y too.", "x is even and y as well.", "x is even and also y.",
                 "x is even; the same holds for y."):
        s = doc("The only line contains x and y (1 ≤ x, y ≤ 100). " + tail)
        quote = tail
        rest = lambda constraints: [u for u in gate(s, xy, constraints) if "≤" not in u]  # the bounds have no evidence here
        assert rest([(even("x"), quote)]), tail
        assert not rest([({"all": [even("x"), even("y")]}, quote)]), (tail, rest([({"all": [even("x"), even("y")]}, quote)]))


def test_comparison_before_a_coordinated_subject_is_not_part_of_it():
    s = doc("The first line contains n and x, y (1 ≤ n ≤ 100, x, y ≤ 100, x, y are even).")
    f = [i("n", 1, 100), i("x", 1, 100), i("y", 1, 100)]
    even = lambda v: {"eq": [{"mod": [{"ref": v}, 2]}, 0]}
    quote = "1 ≤ n ≤ 100, x, y ≤ 100, x, y are even"
    assert not any("even" in u for u in gate(s, f, [({"all": [even("x"), even("y")]}, quote)]))


# --- final check of 4d2f119 -----------------------------------------------------------------------

def test_o1_distinctness_of_the_one_list_its_sentence_describes():
    head = "The first line contains n and k (1 ≤ n, k ≤ 100). "
    rows = lambda: [[i("n", 1, 100), i("k", 1, 100)], [a_list(unique=True)]]
    for tail in ("The second line contains n integers a_i (1 ≤ a_i ≤ 100), all distinct.",
                 "The second line contains n integers a_i (1 ≤ a_i ≤ 100). These integers are pairwise distinct."):
        c = run(doc(head + tail), ir(rows()))
        assert c["compiler"]["status"] == "draft_validated", (tail, c["compiler"]["blockers"])
        assert not legal(c["manifest"], "2 1\n5 5")
    # Two lists described before "These numbers": ambiguous, it keeps blocking (D-B').
    a = {"name": "a", "kind": "ints", "min": 1, "max": 100, "length_from": "n", "unique": True}
    b = {"name": "b", "kind": "ints", "min": 1, "max": 100, "length_from": "m", "unique": True}
    c = run(doc(TWO_LISTS + "These numbers are pairwise distinct."), ir([[i("n", 1, 100), i("m", 1, 100)], [a], [b]]))
    assert c["compiler"]["status"] == "needs_review"


def test_a6_likewise_repeats_the_predicate():
    xy = [i("x", 1, 100), i("y", 1, 100)]
    even = lambda f: {"eq": [{"mod": [{"ref": f}, 2]}, 0]}
    for inner in ("1 ≤ x, y ≤ 100, x is even, likewise y", "1 ≤ x, y ≤ 100, x is even, similarly y",
                  "1 ≤ x, y ≤ 100, x is even, the same for y"):
        s = doc("The only line contains x and y (%s)." % inner)
        rest = lambda constraints: [u for u in gate(s, xy, constraints) if "≤ 100" not in u or "even" in u]
        assert rest([(even("x"), inner)]), inner
        assert not rest([({"all": [even("x"), even("y")]}, inner)]), (inner, rest([({"all": [even("x"), even("y")]}, inner)]))
