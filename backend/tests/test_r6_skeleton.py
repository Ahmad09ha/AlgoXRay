"""R6: sample skeleton (layout hypotheses from published samples), its use as a model hint and
as a guide for the structural repair, and the checker notes on declared structures and verbal
index bounds. Every statement here is written for the test; the checker phrasings are quoted.
"""
import json

import pytest

from algoxray import problem_engine_v3 as pe
from algoxray.problem_engine_v3 import CompileError, compile_ir, structural_repair, structure_sentences
from algoxray.v4_auto_cite import correct
from algoxray.v4_clause_coverage import clause_coverage
from algoxray.v4_draft_review import review_draft
from algoxray.v4_sample_skeleton import body_shapes, holds, sample_skeleton, skeleton_hint, rows_of

BASE = {"id": "r6s", "title": "R6S", "statement": "s", "schema_version": 2, "output": "tokens"}


def ev(field, attribute, quote):
    return {"field": field, "attribute": attribute, "quote": quote}


def samples(*stdins):
    return [{"stdin": s, "stdout": "0"} for s in stdins]


# ---------------------------------------------------------------- skeleton

def test_skeleton_reads_counts_that_hold_in_every_sample():
    sk = sample_skeleton(samples("3\n4 5 6", "5\n1 2 3 4 5"))
    assert sk["lines"][0] == {"tokens": 1, "types": [{"type": "int", "seen": [3, 5]}]}
    assert sk["lines"][1]["tokens"] == [3, 5] and sk["lines"][1]["items"]["type"] == "int"
    assert holds(sk, [0, 0], "tokens", line=1)
    assert not holds(sk, [0, 0], "tokens", line=1, offset=-1)
    assert "tests" not in sk


def test_skeleton_reports_counts_off_by_one():
    sk = sample_skeleton(samples("4\n1 2 3", "6\n1 2 3 4 5"))
    assert holds(sk, [0, 0], "tokens", line=1, offset=-1)
    assert not holds(sk, [0, 0], "tokens", line=1)


def test_skeleton_word_length_and_types():
    sk = sample_skeleton(samples("5\nabcde\n2.5", "2\nxy\n-1"))
    assert holds(sk, [0, 0], "length", line=1)
    assert sk["lines"][1]["types"][0]["type"] == "word"
    assert sk["lines"][2]["types"][0]["type"] == "decimal"


def test_skeleton_ambiguity_reports_every_candidate():
    # Both header values equal the number of following lines in the only sample.
    sk = sample_skeleton(samples("2 2\n1 2\n3 4"))
    assert holds(sk, [0, 0], "lines_after") and holds(sk, [0, 1], "lines_after")
    assert holds(sk, [0, 0], "tokens_each") and holds(sk, [0, 1], "tokens_each")


def test_skeleton_multitest_with_headed_bodies():
    sk = sample_skeleton(samples("2\n2 3\n..*\n*..\n1 2\n.*", "1\n3 1\n.\n*\n."))
    assert sk["tests"] == [{"head": 1, "count_at": [0, 0]}]
    body = sk["body"]
    assert holds(body, [0, 0], "lines_after") and holds(body, [0, 1], "length_each")
    assert not holds(body, [0, 1], "lines_after")


def test_skeleton_multitest_fixed_bodies_and_rejected_shapes():
    assert body_shapes([rows_of("3\n1 2\n3 4\n5 6")]) == [{"lines": 1}]
    assert body_shapes([rows_of("2\n1\n2\n3")]) == []          # 3 lines cannot be 2 equal bodies
    assert body_shapes([rows_of("1 2\n3")]) == []              # the first line is not a lone count


def test_hint_is_bounded_and_never_copies_seen_values():
    sk = sample_skeleton(samples("3\nqwz\n17 900001 5", "1\nk\n4"))
    hint = skeleton_hint(sk)
    text = json.dumps(hint)
    assert len(text) <= 1500
    assert "qwz" not in text and "900001" not in text and "seen" not in text
    assert any("length of the word on line 2" in c for c in hint["input"]["counts"])
    assert skeleton_hint(None) is None and sample_skeleton([]) is None
    assert skeleton_hint(sk, limit=50) is None


def test_layout_hint_respects_the_request_limit():
    shape = pe.schema(core=True)
    request = {"statement": "s", "samples": [], "instruction": "x", "repair_feedback": []}
    out = pe.layout_request(request, {"input": {"lines": ["line 1: int"]}}, shape)
    assert list(out)[:3] == ["statement", "samples", "sample_layout"]
    big = {**request, "statement": "x" * 48000}
    assert "sample_layout" not in pe.layout_request(big, {"input": {}}, shape)
    assert pe.layout_request(request, None, shape) is request


class Recorder:
    def __init__(self, response):
        self.response, self.requests = response, []

    def propose(self, task, data, schema):
        self.requests.append(json.loads(json.dumps(data)))
        return json.loads(json.dumps(self.response))


COUNTS = ("Counts\nInput\nThe first line contains an integer n (1 ≤ n ≤ 10).\n"
          "The second line contains n integers a_1, ..., a_n (1 ≤ a_i ≤ 9).\nOutput\nPrint one integer.\n")


def counts_ir():
    return {"rows": [[{"name": "n", "kind": "int", "min": 1, "max": 10}],
                     [{"name": "a", "kind": "ints", "min": 1, "max": 9, "length_from": "n"}]],
            "output": {"policy": "tokens"}, "unresolved": [],
            "evidence": [ev("n", "min", "1 ≤ n ≤ 10"), ev("n", "max", "1 ≤ n ≤ 10"), ev("a", "min", "1 ≤ a_i ≤ 9"),
                         ev("a", "max", "1 ≤ a_i ≤ 9"), ev("a", "length_from", "n integers")]}


def test_understanding_request_carries_the_sample_layout():
    provider = Recorder(counts_ir())
    intake = {"samples": samples("2\n1 2", "3\n4 5 6")}
    from algoxray.v4_intake import prepare_problem
    prepared = prepare_problem("text", text=COUNTS)["intake"]
    prepared["samples"] = intake["samples"]
    result = pe.understand(COUNTS, prepared, provider, attempts=1)
    assert result["compiler"]["status"] == "draft_validated", result["compiler"]["blockers"]
    layout = provider.requests[0]["sample_layout"]
    assert "line 1 value 1 = number of values on line 2" in layout["input"]["counts"]
    assert "every bound" in layout["read"]


# ---------------------------------------------------------------- skeleton-guided repair

# The grid is described over two sentences, which the source grid rule does not read.
GRID = ("Grid\nInput\nThe first line contains two integers n and m (1 ≤ n, m ≤ 10).\n"
        "The next n lines describe the picture. Each of them has exactly m characters; every cell is '.' or '#'.\n"
        "Output\nPrint one integer.\n")
UNSTATED = GRID.replace("The next n lines describe the picture. Each of them has exactly m characters; every cell is '.' or '#'.",
                        "Then the picture follows; every cell is '.' or '#'.")


def grid_ir():
    return {"rows": [[{"name": "n", "kind": "int", "min": 1, "max": 10}, {"name": "m", "kind": "int", "min": 1, "max": 10}],
                     [{"name": "g", "kind": "matrix", "min": 0, "max": 1, "rows": 1, "cols": 1, "alphabet": ".#"}]],
            "output": {"policy": "tokens"}, "unresolved": [],
            "evidence": [ev("n", "min", "1 ≤ n, m ≤ 10"), ev("n", "max", "1 ≤ n, m ≤ 10"), ev("m", "min", "1 ≤ n, m ≤ 10"),
                         ev("m", "max", "1 ≤ n, m ≤ 10"), ev("g", "alphabet", "every cell is '.' or '#'")]}


def test_skeleton_chooses_grid_sizes_the_source_names():
    draft = compile_ir(GRID, grid_ir(), {"samples": samples("2 3\n..#\n#..", "1 2\n.#")})
    g = draft["manifest"]["fields"][2]
    assert (g.get("rows_from"), g.get("cols_from")) == ("n", "m") and "rows" not in g and "cols" not in g
    assert any("sample skeleton" in n for n in draft["compiler"]["canonicalization"])
    cited = {(e["attribute"], e["quote"]) for e in draft["provenance"]["evidence"] if e["field"] == "g"}
    assert ("rows_from", "The next n lines describe the picture.") in cited
    assert draft["compiler"]["status"] == "draft_validated", draft["compiler"]["blockers"]


def test_skeleton_never_makes_a_size_the_source_does_not_name():
    # Samples alone (n rows of m characters in every sample) never state a size.
    with pytest.raises(CompileError, match="(?i)sample"):
        compile_ir(UNSTATED, grid_ir(), {"samples": samples("2 3\n..#\n#..", "1 2\n.#")})


def test_one_sentence_grid_is_read_from_the_source():
    statement = UNSTATED.replace("Then the picture follows; every cell is '.' or '#'.",
                                 "Then n lines follow, each containing m characters; every cell is '.' or '#'.")
    draft = compile_ir(statement, grid_ir(), {"samples": samples("2 3\n..#\n#..", "1 2\n.#")})
    g = draft["manifest"]["fields"][2]
    assert (g.get("rows_from"), g.get("cols_from")) == ("n", "m")
    assert draft["compiler"]["status"] == "draft_validated", draft["compiler"]["blockers"]


def test_ambiguous_skeleton_proposes_nothing():
    # n == m in every sample: either could be the number of rows; nothing is guessed.
    with pytest.raises(CompileError, match="(?i)sample"):
        compile_ir(GRID, grid_ir(), {"samples": samples("2 2\n..\n.#", "3 3\n...\n.#.\n...")})


def test_skeleton_sizes_inside_a_repeated_test():
    statement = ("Tests\nInput\nThe first line contains t (1 ≤ t ≤ 5) — the number of test cases.\n"
                 "Each test starts with two integers n and m (1 ≤ n, m ≤ 10); n lines with a picture of '.' and '#' follow. "
                 "Every picture line has length m.\nOutput\nPrint t lines.\n")
    ir = grid_ir()
    ir["rows"].insert(0, [{"name": "t", "kind": "int", "min": 1, "max": 5}])
    ir["evidence"] += [ev("t", "min", "1 ≤ t ≤ 5"), ev("t", "max", "1 ≤ t ≤ 5")]
    ir["evidence"][-3] = ev("g", "alphabet", "a picture of '.' and '#'")
    draft = compile_ir(statement, ir, {"samples": samples("2\n2 3\n..#\n#..\n1 2\n.#", "1\n3 1\n.\n#\n.")})
    m = draft["manifest"]
    assert "repeat" in m and m["lines"] == [["n", "m"], ["g"]]
    g = next(f for f in m["fields"] if f["name"] == "g")
    assert (g.get("rows_from"), g.get("cols_from")) == ("n", "m")
    assert any("of one test" in n for n in draft["compiler"]["canonicalization"])


def test_identical_repairs_are_one_reading():
    # The cited text names n (length_from edit) and the skeleton gives n too: one result, not a tie.
    m = {**BASE, "fields": [{"name": "n", "kind": "int", "min": 1, "max": 10},
                            {"name": "a", "kind": "ints", "min": 1, "max": 9, "length": 3}], "lines": [["n"], ["a"]]}
    evidence = [ev("a", "length", "n integers a_1, ..., a_n")]
    out = structural_repair(m, {"samples": samples("2\n1 2", "4\n1 2 3 4")}, evidence, COUNTS)
    assert out is not None and out[0]["fields"][1]["length_from"] == "n"


def test_agreement_verdicts():
    sk = sample_skeleton(samples("2\n1 2\n3 4", "1\n5 6"))
    rec = {"name": "r", "kind": "records", "min": 1, "max": 9, "count_from": "n",
           "columns": [{"name": "x", "kind": "int", "min": 1, "max": 9}, {"name": "y", "kind": "int", "min": 1, "max": 9}]}
    m = {**BASE, "fields": [{"name": "n", "kind": "int", "min": 1, "max": 5}, rec], "lines": [["n"], ["r"]]}
    assert pe._agrees(sk, m) is True
    off = {**m, "fields": [m["fields"][0], {**rec, "count_offset": 1}]}
    assert pe._agrees(sk, off) is False
    assert pe._agrees(None, m) is None
    assert pe._agrees(sk, {**m, "repeat": {"min": 1, "max": 5}}) is False or "tests" in sk


# ---------------------------------------------------------------- source fixes found while measuring

def test_a_sign_set_apart_keeps_its_number_negative():
    statement = "Sign\nInput\nThe only line of input contains an integer a ( - 10^(9) ≤ a ≤ 10^(9)).\nOutput\nPrint a.\n"
    m = {**BASE, "fields": [{"name": "a", "kind": "int", "min": -10**9, "max": 10**9}], "lines": [["a"]]}
    correct(statement, m)
    assert m["fields"][0]["min"] == -10**9


def corrected(input_text, fields):
    m = {**BASE, "fields": [dict(f) for f in fields], "lines": [[f["name"] for f in fields]]}
    correct("Bounds\nInput\n" + input_text + "\nOutput\nPrint one integer.\n", m)
    return {f["name"]: (f["min"], f["max"]) for f in m["fields"]}


@pytest.mark.parametrize("text", [
    "- 1 ≤ n ≤ 100",
    "The first line contains n.\n- 1 ≤ n ≤ 100",
    "Constraints: - 1 ≤ n ≤ 100",
    "The first line contains n (1 ≤ n ≤ 100) - the number of boxes.",
])
def test_a_bullet_dash_is_not_a_sign(text):
    assert corrected(text, [{"name": "n", "kind": "int", "min": 1, "max": 100}])["n"] == (1, 100)


def test_signs_after_brackets_separators_and_comparisons_still_count():
    got = corrected("Two integers a and b ( - 10^(9) ≤ a ≤ 10^(9); - 5 ≤ b ≤ 5).",
                    [{"name": "a", "kind": "int", "min": -10**9, "max": 10**9}, {"name": "b", "kind": "int", "min": -5, "max": 5}])
    assert got == {"a": (-10**9, 10**9), "b": (-5, 5)}
    got = corrected("Integers n and k (2 ≤ n ≤ 100, 1 ≤ k ≤ n - 1).",
                    [{"name": "n", "kind": "int", "min": 2, "max": 100}, {"name": "k", "kind": "int", "min": 1, "max": 99}])
    assert got["n"] == (2, 100) and got["k"][0] == 1


def test_a_bulleted_statement_still_validates():
    statement = ("Bullets\nInput\nThe only line contains an integer n.\n- 1 ≤ n ≤ 100\nOutput\nPrint n.\n")
    ir = {"rows": [[{"name": "n", "kind": "int", "min": 1, "max": 100}]], "output": {"policy": "tokens"}, "unresolved": [],
          "evidence": [ev("n", "min", "1 ≤ n ≤ 100"), ev("n", "max", "1 ≤ n ≤ 100")]}
    draft = compile_ir(statement, ir, {"samples": samples("5")})
    assert draft["manifest"]["fields"][0]["min"] == 1
    assert draft["compiler"]["status"] == "draft_validated", draft["compiler"]["blockers"]


def test_a_bullet_after_a_line_ending_in_a_separator_is_not_a_sign():
    from algoxray.v4_auto_cite import _chains
    chains = [[t for _, t in terms] for terms, _ in _chains("- 1 ≤ n ≤ 100;\n- 1 ≤ k ≤ 100.")]
    assert chains and all(c[0] == "1" for c in chains), chains
    assert [[t for _, t in terms] for terms, _ in _chains("(- 5 ≤ b ≤ 5)")][0][0] == "-5"
    statement = ("Bullets\nInput\nThe only line contains two integers n and k.\n- 1 ≤ n ≤ 100;\n- 1 ≤ k ≤ 100.\n"
                 "Output\nPrint n + k.\n")
    ir = {"rows": [[{"name": "n", "kind": "int", "min": 1, "max": 100}, {"name": "k", "kind": "int", "min": 1, "max": 100}]],
          "output": {"policy": "tokens"}, "unresolved": [],
          "evidence": [ev("n", "min", "1 ≤ n ≤ 100"), ev("n", "max", "1 ≤ n ≤ 100"), ev("k", "min", "1 ≤ k ≤ 100"), ev("k", "max", "1 ≤ k ≤ 100")]}
    draft = compile_ir(statement, ir, {"samples": samples("5 7")})
    assert [f["min"] for f in draft["manifest"]["fields"]] == [1, 1]
    assert draft["compiler"]["status"] == "draft_validated", draft["compiler"]["blockers"]


# ---------------------------------------------------------------- checker: declared structures (Task B)

ROWS = "Each of the next n-1 lines contains two integers u_i and v_i (1 ≤ u_i, v_i ≤ n)."


def company(legend, note=""):
    text = ("Company\n" + legend + "\nInput\nThe first line contains an integer n (2 ≤ n ≤ 100) — the number of employees.\n"
            + ROWS + "\nOutput\nPrint one integer.\nExamples\nInput\n3\n1 2\n2 3\nOutput\n1\n")
    return text + ("Note\n" + note + "\n" if note else "")


NAMES = ["u", "v", "n"]


@pytest.mark.parametrize("legend", [
    "Each employee except the director has exactly one boss.",
    "Every employee but one has a manager, and nobody is his own manager's subordinate.",
    "For every two employees one is an ancestor of the other or they share an ancestor.",
    "It is possible to get from any employee to any other one through these acquaintances.",
    "Any employee is reachable from employee 1.",
    "One can go from any office to any other office.",
    "The offices are linked by n-1 cables.",
    "The offices are connected by cables.",
])
def test_structure_without_graph_words_is_declared(legend):
    legend = legend.replace("office", "employee")
    assert structure_sentences(company(legend), NAMES), legend


@pytest.mark.parametrize("legend", [
    "Alice walks along the garden path every morning.",
    "Her laptop is connected to the internet.",
    "The town has many bridges, each painted red.",
    "Bob is a manager at a bakery.",
])
def test_story_words_without_the_input_items_are_not_structure(legend):
    assert structure_sentences(company(legend), NAMES) == [], legend


def test_note_section_is_read_for_structure():
    plain = company("A survey of the company.")
    assert structure_sentences(plain, NAMES) == []
    assert structure_sentences(company("A survey of the company.", "In the first example employee 1 is the boss of employee 2."), NAMES)
    assert structure_sentences(company("A survey of the company.", "The tree of the first example is drawn below."), NAMES)


def company_ir():
    ends = "1 ≤ u_i, v_i ≤ n"
    return {"rows": [[{"name": "n", "kind": "int", "min": 2, "max": 100}],
                     [{"name": "u", "kind": "int", "min": 1, "max": 100}, {"name": "v", "kind": "int", "min": 1, "max": 100}]],
            "output": {"policy": "tokens"}, "unresolved": [],
            "evidence": [ev("n", "min", "2 ≤ n ≤ 100"), ev("n", "max", "2 ≤ n ≤ 100"), ev("u", "min", ends), ev("u", "max", ends),
                         ev("v", "min", ends), ev("v", "max", ends)]}


@pytest.mark.parametrize("legend,note", [
    ("Each employee except the director has exactly one boss.", ""),
    ("It is possible to get from any employee to any other one.", ""),
    ("A survey of the company.", "In the first example employee 2 is a subordinate of employee 1."),
])
def test_rows_of_a_declared_hierarchy_never_validate_as_records(legend, note):
    statement = company(legend, note)
    intake = {"samples": samples("3\n1 2\n2 3", "2\n2 1")}
    with pytest.raises(CompileError, match="(?i)sample"):
        compile_ir(statement, company_ir(), intake)
    ir = company_ir()
    ir["rows"] = [ir["rows"][0], [{"name": "pairs", "kind": "records", "min": 1, "max": 100, "count_from": "n", "count_offset": -1,
                                   "columns": [{"name": "u", "kind": "int", "min": 1, "max": 100, "max_from": "n"},
                                               {"name": "v", "kind": "int", "min": 1, "max": 100, "max_from": "n"}]}]]
    draft = compile_ir(statement, ir, intake)
    assert draft["compiler"]["status"] == "needs_review"
    assert any("may be edges" in b for b in draft["compiler"]["blockers"]), draft["compiler"]["blockers"]


def test_plain_pairs_still_become_records():
    draft = compile_ir(company("Alice walks along the garden path every morning."), company_ir(),
                       {"samples": samples("3\n1 2\n2 3", "2\n2 1")})
    assert draft["manifest"]["fields"][1]["kind"] == "records"


GARDEN = ("Garden\n{}\nInput\nThe first line contains two integers n and k (1 ≤ n ≤ 50, 1 ≤ k ≤ 50).\n"
          "Each of the next k lines contains two integers x_i and y_i (1 ≤ x_i, y_i ≤ 50).\nOutput\nPrint one integer.\n")


def garden_ir():
    ends = "1 ≤ x_i, y_i ≤ 50"
    return {"rows": [[{"name": "n", "kind": "int", "min": 1, "max": 50}, {"name": "k", "kind": "int", "min": 1, "max": 50}],
                     [{"name": "x", "kind": "int", "min": 1, "max": 50}, {"name": "y", "kind": "int", "min": 1, "max": 50}]],
            "output": {"policy": "tokens"}, "unresolved": [],
            "evidence": [ev("n", "min", "1 ≤ n ≤ 50"), ev("n", "max", "1 ≤ n ≤ 50"), ev("k", "min", "1 ≤ k ≤ 50"),
                         ev("k", "max", "1 ≤ k ≤ 50"), ev("x", "min", ends), ev("x", "max", ends), ev("y", "min", ends), ev("y", "max", ends)]}


@pytest.mark.parametrize("legend", [
    "Alice walks along the garden path of an n by n grid.",
    "Each of the n cards is connected to the internet.",
])
def test_a_story_sentence_about_another_scalar_does_not_refuse_records(legend):
    statement = GARDEN.format(legend)
    assert structure_sentences(statement, pe._row_names({}, [{"name": "x"}, {"name": "y"}], "k")) == []
    draft = compile_ir(statement, garden_ir(), {"samples": samples("3 2\n1 2\n3 3", "5 1\n4 4")})
    assert draft["manifest"]["fields"][2]["kind"] == "records", draft["manifest"]["lines"]


def test_a_story_sentence_about_the_rows_still_blocks():
    statement = GARDEN.format("Each of the k lines connects two flower beds x_i and y_i by a garden path.")
    assert structure_sentences(statement, pe._row_names({}, [{"name": "x"}, {"name": "y"}], "k"))


# ---------------------------------------------------------------- checker: verbal index bounds (Task B)

def parents_ir():
    p = {"name": "p", "kind": "ints", "min": 1, "max": 1000, "length_from": "n", "length_offset": -1, "max_from": "n"}
    return {"rows": [[{"name": "n", "kind": "int", "min": 2, "max": 1000}], [p]], "output": {"policy": "tokens"}, "unresolved": [],
            "evidence": [ev("n", "min", "2 ≤ n ≤ 1000"), ev("n", "max", "2 ≤ n ≤ 1000"), ev("p", "min", "1 ≤ p_i ≤ n"),
                         ev("p", "max", "1 ≤ p_i ≤ n"), ev("p", "length_from", "n-1 integers")]}


PARENTS = ("Parents\nInput\nThe first line contains an integer n (2 ≤ n ≤ 1000).\n"
           "The second line contains n-1 integers p_2, ..., p_n (1 ≤ p_i ≤ n). {}\nOutput\nPrint one integer.\n")


@pytest.mark.parametrize("sentence", [
    "p_i is less than i.",
    "Every vertex's parent has a smaller number than the vertex itself.",
    "Each p_i is smaller than i.",
    "The parent of every vertex has a lower index than the vertex itself.",
    "It is guaranteed that p_i is less than its own number.",
])
def test_verbal_bounds_by_the_own_index_block(sentence):
    draft = compile_ir(PARENTS.format(sentence), parents_ir(), {"samples": samples("3\n1 1", "4\n1 2 3")})
    assert draft["compiler"]["status"] == "needs_review", sentence
    assert any("Not represented" in b for b in draft["compiler"]["blockers"]), draft["compiler"]["blockers"]


def test_a_verbal_bound_by_another_field_still_maps():
    statement = PARENTS.format("")
    draft = compile_ir(statement, parents_ir(), {"samples": samples("3\n1 1", "4\n1 2 3")})
    assert draft["compiler"]["status"] == "draft_validated", draft["compiler"]["blockers"]
    m = draft["manifest"]
    checks = review_draft(statement, m, draft["provenance"]["evidence"], [])["checks"]
    said = statement.replace("(1 ≤ p_i ≤ n).", "(1 ≤ p_i ≤ n); every p_i is less than n.")
    cov = clause_coverage(said, m, draft["provenance"]["evidence"], checks)
    assert not any("less than n" in c for c in cov["unmapped"]), cov["unmapped"]


# ---------------------------------------------------------------- owner decision "separate limits" (Task C)

from algoxray.v4_contracts import parse_stdin, serialize, validate_case  # noqa: E402
from algoxray.v4_domain_runtime import declared_view  # noqa: E402
from algoxray.v4_isolation import MAX_INPUT  # noqa: E402
from algoxray.v4_test_plan import LEVELS, construct  # noqa: E402

WHEEL = ("Wheel\nInput\nThe first line contains a single integer t (1 ≤ t ≤ 10^4) — the number of test cases.\n"
         "Each of the next t lines contains two integers n and p (3 ≤ n ≤ 10^5, 1 ≤ p ≤ 10^9).\n"
         "It is guaranteed that the sum of n over all test cases does not exceed 2 · 10^5.\nOutput\nPrint t lines.\n")


def wheel_ir():
    return {"rows": [[{"name": "t", "kind": "int", "min": 1, "max": 10000}],
                     [{"name": "n", "kind": "int", "min": 3, "max": 100000}, {"name": "p", "kind": "int", "min": 1, "max": 10**9}]],
            "output": {"policy": "tokens"}, "unresolved": [],
            "evidence": [ev("t", "min", "1 ≤ t ≤ 10^4"), ev("t", "max", "1 ≤ t ≤ 10^4"), ev("n", "min", "3 ≤ n ≤ 10^5"),
                         ev("n", "max", "3 ≤ n ≤ 10^5"), ev("p", "min", "1 ≤ p ≤ 10^9"), ev("p", "max", "1 ≤ p ≤ 10^9")]}


WHEEL_SAMPLES = samples("7\n5 1\n5 2\n10 100\n11 100\n3 1000\n31 10\n100 7", "4\n3 1\n4 1\n5 1\n6 1")


def test_published_cases_above_the_generation_cap_are_legal_inputs():
    draft = compile_ir(WHEEL, wheel_ir(), {"samples": WHEEL_SAMPLES})
    m = draft["manifest"]
    r = m["repeat"]
    assert r["declared_max"] == 10000 and r["max"] < 7 and r["total"] == {"of": "n", "max": 200000}
    assert draft["compiler"]["status"] == "draft_validated", draft["compiler"]["blockers"]
    assert parse_stdin(m, WHEEL_SAMPLES[0]["stdin"])["t"] == 7
    # The declared limits, including the sum over test cases, still bound every input.
    assert parse_stdin(m, "10000\n" + "3 1\n" * 10000)["t"] == 10000
    with pytest.raises(ValueError, match="repeated case count"):
        parse_stdin(m, "10001\n" + "3 1\n" * 10001)
    with pytest.raises(ValueError, match="total"):
        parse_stdin(m, "3\n100000 1\n100000 1\n3 1\n")
    with pytest.raises(ValueError, match="Illegal n"):
        parse_stdin(m, "1\n100001 1\n")
    big = parse_stdin(m, "7\n" + "3 1\n" * 7)
    assert parse_stdin(m, serialize(m, big)) == validate_case(m, big)
    # Only the generator stays within the caps and the worker budget.
    for level in LEVELS[1:]:
        case = construct(m, 11, level)
        assert case["t"] <= r["max"] and len(serialize(m, case).encode()) <= MAX_INPUT


def test_declared_view_restores_only_recorded_declared_bounds():
    plain = {**BASE, "fields": [{"name": "n", "kind": "int", "min": 1, "max": 9}], "lines": [["n"]]}
    assert declared_view(plain) is plain
    capped = {**BASE, "fields": [{"name": "n", "kind": "int", "min": 2, "max": 50, "declared_max": 1000},
                                 {"name": "e", "kind": "edges", "min": 1, "max": 50, "vertices_from": "n", "tree": True},
                                 {"name": "a", "kind": "ints", "min": 1, "max": 50, "length_from": "n", "max_from": "n"}],
              "lines": [["n"], ["e"], ["a"]], "repeat": {"min": 1, "max": 2, "declared_max": 9, "total": {"of": "n", "max": 1000}}}
    view = declared_view(capped)
    by = {f["name"]: f for f in view["fields"]}
    assert by["n"]["max"] == 1000 and "declared_max" not in by["n"] and by["e"]["max"] == 1000
    assert view["repeat"] == {"min": 1, "max": 9, "total": {"of": "n", "max": 1000}}
    # An element bound lowered to follow the cap has no record of its source value: it stays narrow.
    assert by["a"]["max"] == 50
    assert capped["fields"][0]["max"] == 50 and capped["repeat"]["max"] == 2  # the argument is untouched


# ---------------------------------------------------------------- checker C1: capacity is not illegality

from algoxray.v4_contracts import CapacityError  # noqa: E402
from algoxray.v4_draft_review import capacity_issue, sample_issues  # noqa: E402

PAIRS = ("Pairs\nInput\nThe first line contains an integer n (1 ≤ n ≤ {top}).\n"
         "The second line contains n integers a_1, ..., a_n (1 ≤ a_i ≤ n).\n"
         "The third line contains n integers b_1, ..., b_n (1 ≤ b_i ≤ 10^18).\nOutput\nPrint one integer.\n")


def pairs_ir(top):
    return {"rows": [[{"name": "n", "kind": "int", "min": 1, "max": top}],
                     [{"name": "a", "kind": "ints", "min": 1, "max": top, "length_from": "n", "max_from": "n"}],
                     [{"name": "b", "kind": "ints", "min": 1, "max": 10**18, "length_from": "n"}]],
            "output": {"policy": "tokens"}, "unresolved": [],
            "evidence": [ev("n", "min", "1 ≤ n ≤ %d" % top), ev("n", "max", "1 ≤ n ≤ %d" % top), ev("a", "min", "1 ≤ a_i ≤ n"),
                         ev("a", "max", "1 ≤ a_i ≤ n"), ev("b", "min", "1 ≤ b_i ≤ 10^18"), ev("b", "max", "1 ≤ b_i ≤ 10^18")]}


def test_a_value_above_a_cap_lowered_bound_is_capacity_not_illegal():
    draft = compile_ir(PAIRS.format(top=200000), pairs_ir(200000), {"samples": samples("2\n1 2\n5 6")})
    m = draft["manifest"]
    n, a = m["fields"][0], m["fields"][1]
    assert n["declared_max"] == 200000 and a["max"] == n["max"] < 200000 and a["source_max"] == 200000
    size = n["max"] + 1000
    legal = "%d\n%s\n%s\n" % (size, " ".join([str(size)] * size), " ".join(["1"] * size))
    with pytest.raises(CapacityError, match="a is within the problem's bounds but above the worker capacity of %d" % n["max"]):
        parse_stdin(m, legal)
    # A value the statement forbids stays illegal (a_i > n), and capacity is never admission.
    illegal = "3\n1 2 4\n1 1 1\n"
    with pytest.raises(ValueError) as caught:
        parse_stdin(m, illegal)
    assert not isinstance(caught.value, CapacityError)
    assert parse_stdin(m, "3\n1 2 3\n1 1 1\n")["a"] == [1, 2, 3]
    # Generation is unchanged by the recorded source value.
    for level in LEVELS[1:]:
        assert max(construct(m, 3, level)["a"], default=1) <= a["max"]


def test_a_size_above_the_list_limit_is_capacity_and_is_held_for_review():
    top = 10**6
    m = compile_ir(PAIRS.format(top=top), pairs_ir(top), {"samples": samples("2\n1 2\n5 6")})["manifest"]
    with pytest.raises(CapacityError, match="a has 150005 elements, which is within the problem's bounds"):
        parse_stdin(m, "150005\n1 2\n1 2\n")
    issues = sample_issues(m, {"samples": samples("150005\n1 2\n1 2")})
    assert issues and all(capacity_issue(x) for x in issues)
    # A published sample above the capacity is held for review, not reported as a mismatch.
    draft = compile_ir(PAIRS.format(top=top), pairs_ir(top), {"samples": samples("2\n1 2\n5 6", "150005\n1 2\n1 2")})
    assert draft["compiler"]["status"] == "needs_review"
    assert any(b.startswith("Not checked: Sample 2") for b in draft["compiler"]["blockers"]), draft["compiler"]["blockers"]


def test_source_max_is_validated_and_restored_by_uncapped():
    m = compile_ir(PAIRS.format(top=200000), pairs_ir(200000), {"samples": samples("2\n1 2\n5 6")})["manifest"]
    assert pe.uncapped(m)["fields"][1]["max"] == 200000 and "source_max" not in pe.uncapped(m)["fields"][1]
    from algoxray.v4_contracts import validate_manifest
    bad = json.loads(json.dumps(m))
    bad["fields"][2]["source_max"] = 10**18 + 1  # b follows no capped integer
    with pytest.raises(ValueError, match="source_max"):
        validate_manifest(bad)
