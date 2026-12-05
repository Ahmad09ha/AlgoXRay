"""R5: general rules found on the 70 development problems (R5_SELECTION.json).

Every statement here is written for the test; none is a Codeforces sentence.
"""
from algoxray.v4_auto_cite import correct, cite
from algoxray.v4_draft_review import review_draft
from algoxray.problem_engine_v3 import compile_ir, unequal_constraints


def statement(*input_lines):
    return "\n".join(["Toy problem", "Some story.", "Input", *input_lines, "Output", "Print the answer."])


def ints(*names, low=1, high=100):
    return [{"name": n, "kind": "int", "min": low, "max": high} for n in names]


def test_a_inside_an_inequality_chain_is_a_variable():
    s = statement("The only line contains four integers w, a, q, z (1 ≤ w, a, q, z ≤ 500).")
    m = {"schema_version": 2, "output": "tokens", "lines": [["w", "a", "q", "z"]], "fields": ints("w", "a", "q", "z", high=7)}
    correct(s, m)
    assert all(f["max"] == 500 for f in m["fields"])


def test_a_in_prose_is_still_an_article():
    s = statement("The only line contains an integer a (1 ≤ a ≤ 9). It is a positive number.")
    m = {"schema_version": 2, "output": "tokens", "lines": [["a"]], "fields": ints("a", high=9)}
    added, _ = cite(s, m, [])
    assert all("It is a positive number" not in e["quote"] for e in added)


def test_a_group_on_one_side_relates_each_member():
    s = statement("The only line contains three integers u, v and m (1 ≤ u, v ≤ m ≤ 1000).")
    m = {"schema_version": 2, "output": "tokens", "lines": [["u", "v", "m"]], "fields": ints("u", "v", "m", high=1000)}
    notes = correct(s, m)
    assert {(r["left"], r["op"], r["right"]) for r in m["relations"]} == {("u", "le", "m"), ("v", "le", "m")}
    assert sum("relation" in n for n in notes) == 2


def test_not_equal_between_two_integers_becomes_a_constraint():
    s = statement("The only line contains two integers u and v (1 ≤ u, v ≤ 9). It is guaranteed that u ≠ v.")
    m = {"fields": ints("u", "v", high=9)}
    ir, notes = unequal_constraints(s, {"rows": [], "constraints": []}, m)
    assert ir["constraints"] == [{"predicate": {"ne": [{"ref": "u"}, {"ref": "v"}]}, "quote": "u ≠ v"}] and notes
    tex = statement("The only line contains two integers $$$u$$$ and $$$v$$$. It is guaranteed that $$$u \\ne v$$$.")
    ir, _ = unequal_constraints(tex, {"rows": []}, m)
    assert ir["constraints"][0]["predicate"] == {"ne": [{"ref": "u"}, {"ref": "v"}]}


def test_not_equal_of_indexed_elements_is_not_a_scalar_constraint():
    s = statement("The second line contains n integers b_1, ..., b_n. It is guaranteed that b_i ≠ b_j.")
    ir, notes = unequal_constraints(s, {"rows": []}, {"fields": ints("n") + [{"name": "b", "kind": "ints", "min": 1, "max": 9, "length_from": "n"}]})
    assert notes == [] and "constraints" not in ir


def test_enumeration_last_index_cites_the_length():
    s = statement("The first line contains an integer m (1 ≤ m ≤ 40).", "The next line contains a row w_1, w_2, …, w_m (1 ≤ w_i ≤ 70).")
    m = {"schema_version": 2, "output": "tokens", "lines": [["m"], ["vals"]],
         "fields": ints("m", high=40) + [{"name": "vals", "kind": "ints", "min": 1, "max": 70, "length_from": "m"}]}
    added, _ = cite(s, m, [])
    assert any(e["field"] == "vals" and e["attribute"] == "length_from" for e in added)


def test_permutation_of_one_list_with_a_length_field():
    s = statement("The first line contains an integer m (1 ≤ m ≤ 40).", "The next line contains q_1, q_2, …, q_m. It is guaranteed that q is a permutation.")
    m = {"schema_version": 2, "output": "tokens", "lines": [["m"], ["q"]],
         "fields": ints("m", high=40) + [{"name": "q", "kind": "ints", "min": 0, "max": 99, "length_from": "m"}]}
    notes = correct(s, m)
    q = m["fields"][1]
    assert q["unique"] is True and q["min"] == 1 and q["max_from"] == "m" and q["max"] == 40 and notes


def test_not_a_permutation_changes_nothing():
    s = statement("The first line contains an integer m (1 ≤ m ≤ 40).", "The next line contains q_1, q_2, …, q_m. The list q is not necessarily a permutation.")
    m = {"schema_version": 2, "output": "tokens", "lines": [["m"], ["q"]],
         "fields": ints("m", high=40) + [{"name": "q", "kind": "ints", "min": 1, "max": 40, "length_from": "m"}]}
    correct(s, m)
    assert not m["fields"][1].get("unique")


def test_end_to_end_unequal_pair_is_validated():
    s = statement("The only line contains two integers u and v (1 ≤ u, v ≤ 9). It is guaranteed that u ≠ v.")
    ev = [{"field": f, "attribute": a, "quote": "1 ≤ u, v ≤ 9"} for f in ("u", "v") for a in ("min", "max")]
    x = compile_ir(s, {"rows": [ints("u", "v", high=9)], "output": {"policy": "tokens"}, "evidence": ev, "unresolved": []},
                   {"samples": [{"stdin": "1 2\n", "stdout": "3"}]})
    assert x["compiler"]["status"] == "draft_validated", x["compiler"]["blockers"]
