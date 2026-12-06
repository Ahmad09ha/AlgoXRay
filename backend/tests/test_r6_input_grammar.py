"""R6: record blocks (count rows of the same integer columns) and list lengths with an offset.

Every statement here is written for the test.
"""
import random

import pytest

from algoxray.problem_engine_v3 import compile_ir, schema, scale_to_capacity, structural_repair
from algoxray.v4_clause_coverage import clause_coverage
from algoxray.v4_contracts import complexity, generate, parse_stdin, serialize, smaller, validate_case, validate_manifest
from algoxray.v4_draft_review import offset_stated, review_draft
from algoxray.v4_provider import validated_result
from algoxray.v4_test_plan import LEVELS, construct

BASE = {"id": "r6", "title": "R6", "statement": "s", "schema_version": 2, "output": "tokens"}


def ev(field, attribute, quote):
    return {"field": field, "attribute": attribute, "quote": quote}


def lamps(**extra):
    block = {"name": "lamps", "kind": "records", "min": 0, "max": 900, "count_from": "n",
             "columns": [{"name": "p", "kind": "int", "min": 1, "max": 900, "max_from": "h"},
                         {"name": "c", "kind": "int", "min": 0, "max": 70}], **extra}
    return {**BASE, "fields": [{"name": "n", "kind": "int", "min": 1, "max": 50}, {"name": "h", "kind": "int", "min": 1, "max": 900}, block],
            "lines": [["n", "h"], ["lamps"]]}


# ---------------------------------------------------------------- the record kind


def test_records_round_trip_and_reject_illegal_rows():
    m = validate_manifest(lamps())
    case = parse_stdin(m, "2 10\n3 5\n10 0\n")
    assert case == {"n": 2, "h": 10, "lamps": [[3, 5], [10, 0]]}
    assert serialize(m, case) == "2 10\n3 5\n10 0\n"
    for bad, why in (("2 10\n3 5\n", "Missing input line"), ("2 10\n3 5\n11 0\n", "column bounds"),
                     ("2 10\n3 5 1\n10 0\n", "Wrong number of tokens"), ("2 10\n3 5\n10 0\n1 1\n", "extra input lines"),
                     ("2 10\n3 71\n10 0\n", "column bounds")):
        with pytest.raises(ValueError, match=why):
            parse_stdin(m, bad)
    with pytest.raises(ValueError):
        validate_case(m, {"n": 2, "h": 10, "lamps": [[3, 5]]})


def test_record_admission_rules():
    validate_manifest(lamps())
    bad = [
        ({"columns": [{"name": "n", "kind": "int", "min": 0, "max": 1}], "min": 0, "max": 1}, "differ from every field"),
        ({"min": 1}, "smallest column min"),
        ({"count_from": "missing"}, "count_from"),
        ({"count_offset": 5}, "count_offset"),
        ({"columns": [{"name": "p", "kind": "int", "min": 1, "max": 9, "max_from": "later"}], "min": 1, "max": 9}, "earlier integer"),
        ({"columns": [{"name": "p", "kind": "word", "min": 1, "max": 9}], "min": 1, "max": 9}, "kind=int"),
    ]
    for change, why in bad:
        with pytest.raises(ValueError, match=why):
            validate_manifest(lamps(**change))
    for lines in ([["n", "h", "lamps"]], [["n"], ["h", "lamps"]]):
        with pytest.raises(ValueError, match="own line group|Lines must|Invalid lines"):
            validate_manifest({**lamps(), "lines": lines})
    twice = lamps();twice["fields"].append({**twice["fields"][2], "name": "more"});twice["lines"].append(["more"])
    with pytest.raises(ValueError, match="differ from every field"):
        validate_manifest(twice)
    later = lamps();later["fields"].append({"name": "lamps", "kind": "int", "min": 0, "max": 1});later["lines"].append(["lamps"])
    with pytest.raises(ValueError):
        validate_manifest(later)
    # A column bound by an earlier integer must be constructible for every value of it.
    with pytest.raises(ValueError, match="constructible"):
        validate_manifest(lamps(columns=[{"name": "p", "kind": "int", "min": 901, "max": 950, "max_from": "h"}], min=901, max=950))


def test_records_generation_is_legal_at_every_level():
    m = validate_manifest(lamps())
    seen = set()
    for case in generate(m, 7, 8):
        stdin = serialize(m, case)
        assert parse_stdin(m, stdin) == case and len(case["lamps"]) == case["n"]
        assert all(1 <= p <= case["h"] and 0 <= c <= 70 for p, c in case["lamps"])
        seen.add(case["n"])
    assert {1, 50} <= seen
    for i, level in enumerate(LEVELS[1:]):
        case = construct(m, 100 + i, level)
        assert parse_stdin(m, serialize(m, case)) == case
    assert construct(m, 1, "minimum")["lamps"] == [[1, 0]]
    assert construct(m, 1, "maximum")["lamps"] == [[900, 70]] * 50


def test_records_inside_repeated_cases():
    m = validate_manifest({**BASE, "repeat": {"min": 1, "max": 20},
                           "fields": [{"name": "q", "kind": "int", "min": 0, "max": 30},
                                      {"name": "ops", "kind": "records", "min": 0, "max": 9, "count_from": "q",
                                       "columns": [{"name": "i", "kind": "int", "min": 1, "max": 9}, {"name": "v", "kind": "int", "min": 0, "max": 1}]}],
                           "lines": [["q"], ["ops"]]})
    assert parse_stdin(m, "2\n1\n3 1\n0\n") == {"t": 2, "cases": [{"q": 1, "ops": [[3, 1]]}, {"q": 0, "ops": []}]}
    for case in generate(m, 3, 6):
        assert parse_stdin(m, serialize(m, case)) == case


def test_record_budget_and_capacity_scaling():
    wide = {**BASE, "fields": [{"name": "n", "kind": "int", "min": 1, "max": 150000},
                               {"name": "big", "kind": "records", "min": 0, "max": 10**18, "count_from": "n",
                                "columns": [{"name": "c%d" % j, "kind": "int", "min": 0, "max": 10**18} for j in range(4)]}],
            "lines": [["n"], ["big"]]}
    with pytest.raises(ValueError, match="budget"):
        validate_manifest(wide)
    capped, note = scale_to_capacity(wide)
    validate_manifest(capped)
    n = capped["fields"][0]
    assert n["declared_max"] == 150000 and n["max"] < 150000 and "n 150000 ->" in note


def test_record_shrinking_is_strictly_smaller_and_removes_rows():
    m = validate_manifest(lamps())
    case = construct(m, 5, "maximum")
    options = list(smaller(m, case))
    assert options and all(complexity(m, x) < complexity(m, case) for x in options)
    for x in options:
        validate_case(m, x)
    assert any(len(x["lamps"]) < len(case["lamps"]) for x in options)


# ---------------------------------------------------------------- lengths with an offset


def chain(**extra):
    return {**BASE, "fields": [{"name": "n", "kind": "int", "min": 2, "max": 1000},
                               {"name": "b", "kind": "ints", "min": 1, "max": 1000, "length_from": "n", "length_offset": -1, **extra}],
            "lines": [["n"], ["b"]]}


def test_offset_lengths_parse_generate_and_count_in_the_budget():
    m = validate_manifest(chain())
    assert parse_stdin(m, "4\n5 6 7\n") == {"n": 4, "b": [5, 6, 7]}
    for bad in ("4\n5 6 7 8\n", "4\n5 6\n"):
        with pytest.raises(ValueError):
            parse_stdin(m, bad)
    for case in generate(m, 11, 6):
        assert len(case["b"]) == case["n"] - 1 and parse_stdin(m, serialize(m, case)) == case
    assert all(len(x["b"]) == x["n"] - 1 for x in smaller(m, construct(m, 2, "varied")))
    for off in (0, 4, "1"):
        with pytest.raises(ValueError, match="offset"):
            validate_manifest(chain(length_offset=off))
    low = chain();low["fields"][0]["min"] = 0
    with pytest.raises(ValueError, match="dependent length"):
        validate_manifest(low)
    # A positive offset counts in the byte budget.
    assert validate_manifest({**chain(length_offset=2)})
    legacy = {k: v for k, v in chain().items() if k != "schema_version"}
    with pytest.raises(ValueError):
        validate_manifest(legacy)


def test_offset_is_read_from_the_size_or_from_an_enumeration():
    assert offset_stated("The second line contains n - 1 integers.", "n", -1)
    assert offset_stated("then n-1 numbers follow", "n", -1)
    assert offset_stated("the values $$$b_2, b_3, \\dots, b_n$$$", "n", -1)
    assert offset_stated("weights w_0, ..., w_k", "k", 1)
    assert offset_stated("values c_1, …, c_{m-1}", "m", -1)
    assert not offset_stated("The second line contains n integers b_1, ..., b_n.", "n", -1)
    assert not offset_stated("n - 1 integers", "m", -1)
    assert not offset_stated("n - 2 integers", "n", -1)


# ---------------------------------------------------------------- review, citation, coverage

LAMPS = ("Lamps\nInput\nThe first line contains two integers n and h (1 ≤ n ≤ 50, 1 ≤ h ≤ 900) — the number of lamps and the height of the hall.\n"
         "Each of the next n lines contains two integers p_i and c_i (1 ≤ p_i ≤ h, 0 ≤ c_i ≤ 70) — the position and the colour of a lamp.\n"
         "Output\nPrint one integer.\n")
FIRST, ROW = "1 ≤ n ≤ 50, 1 ≤ h ≤ 900", "1 ≤ p_i ≤ h, 0 ≤ c_i ≤ 70"
LAMP_SAMPLES = {"samples": [{"stdin": "2 10\n3 5\n10 0", "stdout": "7"}, {"stdin": "1 4\n4 70", "stdout": "1"}]}


def lamp_evidence():
    return [ev("n", "min", FIRST), ev("n", "max", FIRST), ev("h", "min", FIRST), ev("h", "max", FIRST),
            ev("p", "min", ROW), ev("p", "max", ROW), ev("c", "min", ROW), ev("c", "max", ROW)]


def test_review_cites_columns_by_name_and_the_count_by_its_sentence():
    m = {**lamps(), "statement": LAMPS}
    evidence = lamp_evidence() + [ev("lamps", "count_from", "Each of the next n lines contains two integers p_i and c_i")]
    review = review_draft(LAMPS, m, evidence, [])
    assert review["uncited_attributes"] == []
    assert all(c["status"] == "literal_present_requires_semantic_review" for c in review["checks"])
    pending = review["provenance"]["unresolved"]
    assert "Manual semantic review: record rows, their count and column order." in pending
    assert "Manual semantic review: element bounds that refer to earlier fields." in pending
    # A column bound written as another field is checked against that field, not a literal.
    wrong = lamps(columns=[{"name": "p", "kind": "int", "min": 1, "max": 900}, {"name": "c", "kind": "int", "min": 0, "max": 70}])
    assert "p.max" in review_draft(LAMPS, wrong, lamp_evidence(), [])["uncited_attributes"]
    assert "lamps.count_from" in review_draft(LAMPS, m, lamp_evidence(), [])["uncited_attributes"]
    checks = review_draft(LAMPS, m, evidence, [])["checks"]
    coverage = clause_coverage(LAMPS, m, evidence, checks)
    assert coverage["unmapped"] == []
    mapped = {a["text"]: a["mapped_by"] for c in coverage["clauses"] for a in c["atoms"]}
    assert mapped["p_i ≤ h"] == "p.max_from"


def flat_lamps():
    return {"rows": [[{"name": "n", "kind": "int", "min": 1, "max": 50}, {"name": "h", "kind": "int", "min": 1, "max": 900}],
                     [{"name": "p", "kind": "int", "min": 1, "max": 900}, {"name": "c", "kind": "int", "min": 0, "max": 70}]],
            "output": {"policy": "tokens"}, "evidence": lamp_evidence(), "unresolved": []}


def test_flat_rows_after_a_header_are_repaired_into_a_record_block():
    draft = compile_ir(LAMPS, flat_lamps(), LAMP_SAMPLES)
    m = draft["manifest"]
    assert draft["compiler"]["status"] == "draft_validated", draft["compiler"]["blockers"]
    block = m["fields"][2]
    assert block["kind"] == "records" and block["count_from"] == "n" and m["lines"] == [["n", "h"], [block["name"]]]
    assert block["columns"][0] == {"name": "p", "kind": "int", "min": 1, "max": 900, "max_from": "h"}
    assert any("record block" in note for note in draft["compiler"]["canonicalization"])
    assert parse_stdin(m, "2 10\n3 5\n10 0\n")[block["name"]] == [[3, 5], [10, 0]]
    assert any(e["field"] == block["name"] and e["attribute"] == "count_from" for e in draft["provenance"]["evidence"])


def test_a_model_may_propose_a_record_block_directly():
    ir = flat_lamps()
    ir["rows"] = [ir["rows"][0], [{"name": "lamps", "kind": "records", "count_from": "n",
                                   "columns": [{"name": "p", "kind": "int", "min": 1, "max": 900, "max_from": "h"},
                                               {"name": "c", "kind": "int", "min": 0, "max": 70}]}]]
    ir["evidence"] = ir["evidence"] + [ev("lamps", "count_from", "Each of the next n lines")]
    validated_result(ir, schema(core=True))
    draft = compile_ir(LAMPS, ir, LAMP_SAMPLES)
    assert draft["compiler"]["status"] == "draft_validated", draft["compiler"]["blockers"]
    assert (draft["manifest"]["fields"][2]["min"], draft["manifest"]["fields"][2]["max"]) == (0, 900)


def test_a_single_column_list_line_becomes_one_column_and_a_falsified_bound_is_dropped():
    statement = ("Marks\nInput\nThe first line contains two integers k and m (2 ≤ k, m ≤ 300). Then m lines follow; each holds one integer x_i (0 ≤ x_i ≤ 10^6).\n"
                 "Output\nPrint one integer.\n")
    ir = {"rows": [[{"name": "k", "kind": "int", "min": 2, "max": 300}, {"name": "m", "kind": "int", "min": 2, "max": 300}],
                   [{"name": "x", "kind": "ints", "min": 0, "max": 1000000, "length": 1, "min_from": "m"}]],
          "output": {"policy": "tokens"}, "unresolved": [],
          "evidence": [ev("k", "min", "2 ≤ k, m ≤ 300"), ev("k", "max", "2 ≤ k, m ≤ 300"), ev("m", "min", "2 ≤ k, m ≤ 300"),
                       ev("m", "max", "2 ≤ k, m ≤ 300"), ev("x", "min", "0 ≤ x_i ≤ 10^6"), ev("x", "max", "0 ≤ x_i ≤ 10^6")]}
    draft = compile_ir(statement, ir, {"samples": [{"stdin": "7 3\n0\n12\n5", "stdout": "1"}, {"stdin": "3 2\n1\n1", "stdout": "0"}]})
    block = draft["manifest"]["fields"][2]
    assert block["count_from"] == "m" and block["columns"] == [{"name": "x", "kind": "int", "min": 0, "max": 1000000}]
    assert draft["compiler"]["status"] == "draft_validated", draft["compiler"]["blockers"]


def plain(names, lines):
    return validate_manifest({**BASE, "fields": [{"name": x, "kind": "int", "min": 0 if x in "nm" else 1, "max": 9} for x in names], "lines": lines})


def test_record_repair_refuses_ambiguous_counts_and_unstatable_relations():
    m = plain("nmxy", [["n", "m"], ["x", "y"]])
    same = {"samples": [{"stdin": "2 2\n1 1\n2 2", "stdout": "0"}]}
    assert structural_repair(m, same, [], "Input\nThe first line holds n and m. Then the rows follow.\nOutput\nx\n") is None
    # The source names the number of lines: that count alone is proposed.
    fixed, _, note = structural_repair(m, same, [], "Input\nThe first line holds n and m. The next m lines hold x and y.\nOutput\nx\n")
    assert fixed["fields"][2]["count_from"] == "m" and "record block" in note
    # Samples decide between counts.
    fixed, _, _ = structural_repair(m, {"samples": [{"stdin": "1 2\n1 1\n2 2", "stdout": "0"}]}, [], "")
    assert fixed["fields"][2]["count_from"] == "m"
    # R7: a relation between two columns is stated by the block as a row relation.
    related = validate_manifest({**m, "relations": [{"left": "x", "right": "y", "op": "le"}]})
    fixed, _, _ = structural_repair(related, {"samples": [{"stdin": "1 2\n1 1\n2 2", "stdout": "0"}]}, [], "")
    assert fixed["fields"][2]["relations"] == [{"left": "x", "right": "y", "op": "le"}] and "relations" not in fixed
    # A relation from an earlier integer with an offset is not a column bound: refused.
    shifted = validate_manifest({**m, "relations": [{"left": "n", "right": "y", "op": "ge", "offset": 1}]})
    assert structural_repair(shifted, {"samples": [{"stdin": "1 2\n1 1\n2 2", "stdout": "0"}]}, [], "") is None
    # Rows of different widths are not a record block.
    assert structural_repair(m, {"samples": [{"stdin": "1 2\n1 1\n2", "stdout": "0"}]}, [], "") is None
    # A lone first count followed by one line stays a repeat.
    lone = plain("nxy", [["n"], ["x", "y"]])
    lone["fields"][0]["min"] = 1
    fixed, _, note = structural_repair(lone, {"samples": [{"stdin": "2\n1 1\n2 2", "stdout": "0"}]}, [], "")
    assert fixed["repeat"]["max"] == 9 and "records" not in str(fixed["fields"])


def test_an_offset_length_is_repaired_only_when_the_source_states_it():
    statement = ("Chain\nInput\nThe first line contains an integer n (2 ≤ n ≤ 1000).\n"
                 "The second line contains n - 1 integers b_2, b_3, …, b_n (1 ≤ b_i ≤ 1000).\nOutput\nPrint one integer.\n")
    ir = {"rows": [[{"name": "n", "kind": "int", "min": 2, "max": 1000}], [{"name": "b", "kind": "ints", "min": 1, "max": 1000, "length_from": "n"}]],
          "output": {"policy": "tokens"}, "unresolved": [],
          "evidence": [ev("n", "min", "2 ≤ n ≤ 1000"), ev("n", "max", "2 ≤ n ≤ 1000"), ev("b", "min", "1 ≤ b_i ≤ 1000"),
                       ev("b", "max", "1 ≤ b_i ≤ 1000"), ev("b", "length_from", "n - 1 integers")]}
    intake = {"samples": [{"stdin": "4\n5 6 7", "stdout": "1"}, {"stdin": "2\n9", "stdout": "0"}]}
    draft = compile_ir(statement, ir, intake)
    b = draft["manifest"]["fields"][1]
    assert b["length_offset"] == -1 and draft["compiler"]["status"] == "draft_validated", draft["compiler"]["blockers"]
    assert any(e["field"] == "b" and e["attribute"] == "length_offset" for e in draft["provenance"]["evidence"])
    # Without the stated size nothing is guessed.
    plain_statement = statement.replace("n - 1 integers b_2, b_3, …, b_n", "some integers b_i")
    with pytest.raises(Exception, match="(?i)sample"):
        compile_ir(plain_statement, ir, intake)


def test_existing_manifests_keep_their_behaviour():
    m = validate_manifest({**BASE, "fields": [{"name": "n", "kind": "int", "min": 1, "max": 5},
                                              {"name": "a", "kind": "ints", "min": 0, "max": 9, "length_from": "n"}], "lines": [["n"], ["a"]]})
    rng = random.Random(4)
    for case in generate(m, rng.getrandbits(32), 5):
        assert len(case["a"]) == case["n"]


def test_a_row_count_with_an_offset():
    statement = ("Steps\nInput\nThe first line contains an integer n (2 ≤ n ≤ 20).\n"
                 "Each of the next n - 1 lines contains two integers d_i and e_i (1 ≤ d_i ≤ 100, 1 ≤ e_i ≤ 100).\nOutput\nPrint one integer.\n")
    row = "1 ≤ d_i ≤ 100, 1 ≤ e_i ≤ 100"
    ir = {"rows": [[{"name": "n", "kind": "int", "min": 2, "max": 20}],
                   [{"name": "d", "kind": "int", "min": 1, "max": 100}, {"name": "e", "kind": "int", "min": 1, "max": 100}]],
          "output": {"policy": "tokens"}, "unresolved": [],
          "evidence": [ev("n", "min", "2 ≤ n ≤ 20"), ev("n", "max", "2 ≤ n ≤ 20"), ev("d", "min", row), ev("d", "max", row),
                       ev("e", "min", row), ev("e", "max", row)]}
    draft = compile_ir(statement, ir, {"samples": [{"stdin": "3\n1 2\n3 4", "stdout": "1"}, {"stdin": "2\n5 5", "stdout": "0"}]})
    m = draft["manifest"];block = m["fields"][1]
    assert block["kind"] == "records" and block["count_offset"] == -1, m
    assert draft["compiler"]["status"] == "draft_validated", draft["compiler"]["blockers"]
    assert parse_stdin(m, "3\n1 2\n3 4\n")[block["name"]] == [[1, 2], [3, 4]]
    for case in generate(m, 9, 6):
        assert len(case[block["name"]]) == case["n"] - 1 and parse_stdin(m, serialize(m, case)) == case


# ---------------------------------------------------------------- checker findings (I1, I2)

def parents_ir(offset=True, max_from=True, quote="1 ≤ p_i < i"):
    p = {"name": "p", "kind": "ints", "min": 1, "max": 1000, "length_from": "n"}
    if offset:
        p["length_offset"] = -1
    if max_from:
        p["max_from"] = "n"
    return {"rows": [[{"name": "n", "kind": "int", "min": 2, "max": 1000}], [p]], "output": {"policy": "tokens"}, "unresolved": [],
            "evidence": [ev("n", "min", "2 ≤ n ≤ 1000"), ev("n", "max", "2 ≤ n ≤ 1000"), ev("p", "min", quote),
                         ev("p", "max", "n-1 integers p_2, ..., p_n"), ev("p", "length_from", "n-1 integers")]}


PARENT_SAMPLES = {"samples": [{"stdin": "3\n1 1", "stdout": "2"}, {"stdin": "4\n1 2 3", "stdout": "1"}]}


@pytest.mark.parametrize("bound", ["(1 ≤ p_i < i)", "($$$1 \\le p_i \\lt i$$$)", "(1 ≤ p_{i} < i)", "(1 ≤ pi < i)",
                                   "(p_i ≤ i - 1)", "; each p_i is positive and less than its index"])
def test_a_bound_by_the_elements_own_index_is_never_validated(bound):
    statement = ("Parents\nInput\nThe first line contains an integer n (2 ≤ n ≤ 1000).\n"
                 "The second line contains n-1 integers p_2, ..., p_n " + bound + ".\nOutput\nPrint one integer.\n")
    for ir in (parents_ir(), parents_ir(offset=False)):
        draft = compile_ir(statement, ir, PARENT_SAMPLES)
        assert draft["manifest"]["fields"][1]["length_offset"] == -1
        assert draft["compiler"]["status"] == "needs_review", bound
        assert any("Not represented" in b and ("i" in b or "index" in b) for b in draft["compiler"]["blockers"]), draft["compiler"]["blockers"]


def test_an_index_range_still_maps_and_plain_offset_bounds_still_validate():
    statement = ("Values\nInput\nThe first line contains an integer n (2 ≤ n ≤ 1000).\n"
                 "The second line contains n-1 integers p_2, ..., p_n (1 ≤ p_i ≤ n), where 2 ≤ i ≤ n.\nOutput\nPrint one integer.\n")
    draft = compile_ir(statement, parents_ir(quote="1 ≤ p_i ≤ n"), PARENT_SAMPLES)
    assert draft["compiler"]["status"] == "draft_validated", draft["compiler"]["blockers"]


KINGDOM = ("Kingdom\nThe kingdom has n cities connected by n-1 roads so that the road network is a tree.\n"
           "Input\nThe first line contains an integer n (2 ≤ n ≤ 100).\n"
           "Each of the next n-1 lines contains two integers u_i and v_i (1 ≤ u_i, v_i ≤ n).\nOutput\nPrint one integer.\n")
ENDS = "1 ≤ u_i, v_i ≤ n"


def kingdom_ir():
    return {"rows": [[{"name": "n", "kind": "int", "min": 2, "max": 100}],
                     [{"name": "u", "kind": "int", "min": 1, "max": 100}, {"name": "v", "kind": "int", "min": 1, "max": 100}]],
            "output": {"policy": "tokens"}, "unresolved": [],
            "evidence": [ev("n", "min", "2 ≤ n ≤ 100"), ev("n", "max", "2 ≤ n ≤ 100"), ev("u", "min", ENDS), ev("u", "max", ENDS),
                         ev("v", "min", ENDS), ev("v", "max", ENDS)]}


def test_rows_of_a_declared_structure_are_not_repaired_into_plain_records():
    from algoxray.problem_engine_v3 import CompileError
    samples = {"samples": [{"stdin": "3\n1 2\n2 3", "stdout": "1"}, {"stdin": "2\n2 1", "stdout": "0"}]}
    with pytest.raises(CompileError, match="(?i)sample"):
        compile_ir(KINGDOM, kingdom_ir(), samples)
    # A model that proposes the record block itself is held for review with the structural sentence.
    ir = kingdom_ir()
    ir["rows"] = [ir["rows"][0], [{"name": "roads", "kind": "records", "count_from": "n", "count_offset": -1,
                                   "columns": [{"name": "u", "kind": "int", "min": 1, "max": 100, "max_from": "n"},
                                               {"name": "v", "kind": "int", "min": 1, "max": 100, "max_from": "n"}]}]]
    draft = compile_ir(KINGDOM, ir, samples)
    assert draft["compiler"]["status"] == "needs_review"
    assert any("road network is a tree" in b for b in draft["compiler"]["blockers"]), draft["compiler"]["blockers"]
    # Without any structure in the statement the same rows are ordinary records.
    plain_statement = KINGDOM.replace("The kingdom has n cities connected by n-1 roads so that the road network is a tree.", "A survey of n towns.")
    fixed = compile_ir(plain_statement, kingdom_ir(), samples)
    assert fixed["manifest"]["fields"][1]["kind"] == "records"
