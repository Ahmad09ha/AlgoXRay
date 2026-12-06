"""DE-12 step 3.1: clause-level coverage instead of blocking on every model note."""
from algoxray.problem_engine_v3 import FALLBACK_NOTE, compile_ir
from algoxray.v4_clause_coverage import clause_coverage, source_clauses
from algoxray.v4_draft_review import resolve_semantic_review, review_draft, validate_provenance

ROUTES = ("Input\nThe first line contains two integers n and m (2 ≤ n ≤ 100, 1 ≤ m ≤ 200).\n"
          "Then m lines follow, i-th contains three integers vi, ui and wi (1 ≤ vi, ui ≤ n, vi ≠ ui, 1 ≤ wi ≤ 10^(12)) denoting i-th route. "
          "There are no multiple routes connecting the same pair of cities.\n"
          "Output\nPrint one integer.\n")
SENTENCE = "(1 ≤ vi, ui ≤ n, vi ≠ ui, 1 ≤ wi ≤ 10^(12))"


def routes_ir(simple, unresolved=()):
    e = {"name": "e", "kind": "edges", "min": 1, "max": 100, "vertices_from": "n", "count_from": "m",
         "weights": {"min": 1, "max": 10 ** 12}}
    evidence = [{"field": "n", "attribute": a, "quote": "2 ≤ n ≤ 100"} for a in ("min", "max")]
    evidence += [{"field": "m", "attribute": a, "quote": "1 ≤ m ≤ 200"} for a in ("min", "max")]
    evidence += [{"field": "e", "attribute": "weights", "quote": SENTENCE},
                 {"field": "e", "attribute": "vertices_from", "quote": "1 ≤ vi, ui ≤ n"},
                 {"field": "e", "attribute": "count_from", "quote": "Then m lines follow"}]
    if simple:
        e["simple"] = True
        evidence.append({"field": "e", "attribute": "simple", "quote": "There are no multiple routes connecting the same pair of cities."})
    return {"rows": [[{"name": "n", "kind": "int", "min": 2, "max": 100}, {"name": "m", "kind": "int", "min": 1, "max": 200}], [e]],
            "output": {"policy": "tokens"}, "evidence": evidence, "unresolved": list(unresolved)}


def test_a_cited_sentence_does_not_cover_its_other_clauses():
    # 938D: the sentence is cited for the weights, but "vi ≠ ui" is represented nowhere.
    raw=routes_ir(False)
    mf={"fields":[f for row in raw["rows"] for f in row],"lines":[[f["name"] for f in row] for row in raw["rows"]]}
    missing=coverage(ROUTES,mf,raw["evidence"])["unmapped"]
    assert any("vi" in x and "ui" in x for x in missing)
    assert any("multiple routes" in x for x in missing)
    repaired=compile_ir(ROUTES,raw)
    assert repaired["manifest"]["fields"][-1]["simple"] is True
    assert not [x for x in repaired["compiler"]["blockers"] if x.startswith("Not represented")]
    fixed = compile_ir(ROUTES, routes_ir(True))["compiler"]
    assert not [x for x in fixed["blockers"] if x.startswith("Not represented")]
    clauses = {c["text"]: c for c in fixed["clause_coverage"]["clauses"]}
    assert clauses["vi ≠ ui"]["atoms"][0]["mapped_by"] == "e.simple"
    assert clauses["1 ≤ vi, ui ≤ n"]["atoms"][0]["mapped_by"] == "e.endpoints"
    assert clauses["1 ≤ wi ≤ 10^12"]["status"] == "mapped"


NOTE = "The statement does not give constraints for the city names."


def test_a_note_stating_no_constraint_becomes_an_operator_note_when_every_clause_is_mapped():
    result = compile_ir(ROUTES, routes_ir(True, [NOTE]))
    c = result["compiler"]
    assert c["status"] == "draft_validated" and c["blockers"] == [] and c["model_notes"] == [NOTE]
    assert NOTE not in result["provenance"]["unresolved"]
    assert any("model note(s) recorded for the operator" in x for x in c["canonicalization"])
    approved = resolve_semantic_review({"manifest": result["manifest"], "provenance": result["provenance"]})
    validate_provenance(approved)


def test_notes_keep_blocking_while_a_clause_is_unmapped_or_when_they_concern_the_output():
    unresolved=ROUTES.replace("Output\n", "It is guaranteed that every route has exactly one special color.\nOutput\n")
    assert NOTE in compile_ir(unresolved, routes_ir(False, [NOTE]))["compiler"]["blockers"]
    output = "If several answers exist, any of them may be printed."
    c = compile_ir(ROUTES, routes_ir(True, [output]))["compiler"]
    assert output in c["blockers"] and c["model_notes"] == []


def test_a_note_naming_a_constraint_in_its_own_words_keeps_blocking():
    # A guarantee worded without relation or guarantee words is not a clause
    # the gate can check, so a note that names one must still stop the draft.
    for note in ("Every route must be part of a cycle.", "Additional constraint needs review"):
        c = compile_ir(ROUTES, routes_ir(True, [note]))["compiler"]
        assert c["blockers"] == [note] and c["model_notes"] == []


def test_a_note_quoting_uncovered_source_text_keeps_blocking():
    statement = ROUTES.replace("Input\n", "Each route takes k ≤ 5 hours.\nInput\n")
    note = "The legend says k ≤ 5, which is not an input field."
    c = compile_ir(statement, routes_ir(True, [note]))["compiler"]
    assert note in c["blockers"]


def test_the_compiler_fallback_note_always_blocks():
    c = compile_ir(ROUTES, routes_ir(True, [FALLBACK_NOTE]))["compiler"]
    assert FALLBACK_NOTE in c["blockers"] and c["model_notes"] == []


def test_a_model_note_disguised_as_a_review_reminder_still_cannot_unblock_an_unmapped_clause():
    c = compile_ir(ROUTES, routes_ir(False, ["Manual semantic review: routes are fine."]))["compiler"]
    assert "Model note: routes are fine." in c["blockers"]


LIST = ("Input\nThe first line contains two integers n and k (1 ≤ k ≤ n ≤ 50).\n"
        "The second line contains n integers ai (0 ≤ ai ≤ 100). The given sequence is non-increasing (that is, ai ≥ ai + 1).\n"
        "Output\nPrint one integer.\n")


def list_ir(relation=True, descending=True):
    a = {"name": "a", "kind": "ints", "min": 0, "max": 100, "length_from": "n"}
    if descending:
        a["descending"] = True
    out = {"rows": [[{"name": "n", "kind": "int", "min": 1, "max": 50}, {"name": "k", "kind": "int", "min": 1, "max": 50}], [a]],
           "output": {"policy": "tokens"}, "unresolved": [],
           "evidence": [{"field": f, "attribute": x, "quote": "1 ≤ k ≤ n ≤ 50"} for f in ("n", "k") for x in ("min", "max")] +
                       [{"field": "a", "attribute": x, "quote": "0 ≤ ai ≤ 100"} for x in ("min", "max")] +
                       [{"field": "a", "attribute": "length_from", "quote": "n integers"}]}
    if relation:
        out["relations"] = [{"left": "n", "right": "k", "op": "ge"}]
    return out


def test_relations_and_order_flags_map_their_clauses():
    c = compile_ir(LIST, list_ir())["compiler"]
    assert c["clause_coverage"]["unmapped"] == []
    # DE-15: the explicit chain itself states the relation; the compiler adds it and says so.
    k = compile_ir(LIST, list_ir(relation=False))["compiler"]
    assert "relation n ge k added: the source chain compares them" in k["canonicalization"]
    assert k["clause_coverage"]["unmapped"] == []
    # A relation stated only in words is not derived; the clause still blocks.
    worded = LIST.replace("(1 ≤ k ≤ n ≤ 50)", "(1 ≤ n ≤ 50, 1 ≤ k ≤ 50); k is not greater than n")
    no_rel = list_ir(relation=False)
    no_rel["evidence"] = [e for e in no_rel["evidence"] if e["field"] == "a"] + [
        {"field": f, "attribute": x, "quote": "1 ≤ %s ≤ 50" % f} for f in ("n", "k") for x in ("min", "max")]
    w = compile_ir(worded, no_rel)["compiler"]
    assert w["status"] == "needs_review" and not any("added" in x for x in w["canonicalization"])
    assert any("k is not greater than n" in b for b in w["blockers"])
    d = compile_ir(LIST, list_ir(descending=False))["compiler"]
    # R4: the stated order is read from the source sentence; the list becomes descending and the clause maps.
    assert any("a.descending set" in x for x in d["canonicalization"])
    assert d["clause_coverage"]["unmapped"] == []


def coverage(statement, manifest, evidence=(), constraints=(), repeat_quote=""):
    evidence = list(evidence)
    return clause_coverage(statement, manifest, evidence, review_draft(statement, manifest, evidence, [])["checks"], constraints, repeat_quote)


def test_negated_or_permissive_wording_states_no_guarantee():
    s = "Input\nThe first line contains n (1 ≤ n ≤ 10). The graph may contain multiple edges and loops. The numbers are not necessarily distinct.\nOutput\nx\n"
    m = {"fields": [{"name": "n", "kind": "int", "min": 1, "max": 10}], "lines": [["n"]]}
    r = coverage(s, m, [{"field": "n", "attribute": a, "quote": "1 ≤ n ≤ 10"} for a in ("min", "max")])
    assert r["unmapped"] == [] and [c["text"] for c in r["clauses"]] == ["1 ≤ n ≤ 10"]


def test_index_ranges_and_answer_existence_do_not_block():
    s = "Input\nThe first line contains n (1 ≤ n ≤ 10). The i-th line (1 ≤ i ≤ n) contains a word.\nOutput\nPrint it. It is guaranteed that the answer exists.\n"
    m = {"fields": [{"name": "n", "kind": "int", "min": 1, "max": 10}], "lines": [["n"]]}
    r = coverage(s, m, [{"field": "n", "attribute": a, "quote": "1 ≤ n ≤ 10"} for a in ("min", "max")])
    assert r["unmapped"] == [] and r["oracle_guarantees"] == ["It is guaranteed that the answer exists"]


def test_a_total_over_all_test_cases_cannot_be_covered_by_a_field_bound():
    s = ("Input\nThe first line contains t (1 ≤ t ≤ 10^4). Each test case contains n (1 ≤ n ≤ 2·10^5). "
         "It is guaranteed that the sum of n over all test cases does not exceed 2·10^5.\nOutput\nx\n")
    m = {"fields": [{"name": "n", "kind": "int", "min": 1, "max": 200000}], "lines": [["n"]], "repeat": {"min": 1, "max": 10000}}
    quote = "It is guaranteed that the sum of n over all test cases does not exceed 2·10^5."
    ev = [{"field": "n", "attribute": "min", "quote": "1 ≤ n ≤ 2·10^5"}, {"field": "n", "attribute": "max", "quote": "1 ≤ n ≤ 2·10^5"},
          {"field": "n", "attribute": "max", "quote": quote}]
    r = coverage(s, m, ev, repeat_quote="1 ≤ t ≤ 10^4")
    assert r["unmapped"] == ["It is guaranteed that the sum of n over all test cases does not exceed 2·10^5"]


def test_endpoint_order_and_pair_counts_need_their_own_representation():
    s = ("Input\nThe first line contains n and m (2 ≤ n ≤ 50, 0 ≤ m ≤ n(n - 1) / 2). "
         "Each of the next m lines contains xi and yi (1 ≤ xi < yi ≤ n).\nOutput\nx\n")
    e = {"name": "e", "kind": "edges", "min": 1, "max": 50, "vertices_from": "n", "count_from": "m"}
    m = {"fields": [{"name": "n", "kind": "int", "min": 2, "max": 50}, {"name": "m", "kind": "int", "min": 0, "max": 1225}, e],
         "lines": [["n", "m"], ["e"]]}
    ev = [{"field": "n", "attribute": a, "quote": "2 ≤ n ≤ 50"} for a in ("min", "max")]
    ev += [{"field": "m", "attribute": a, "quote": "0 ≤ m ≤ n(n - 1) / 2"} for a in ("min", "max")]
    r = coverage(s, m, ev)
    assert set(r["unmapped"]) == {"0 ≤ m ≤ n(n - 1) / 2", "1 ≤ xi < yi ≤ n"}
    pair = {"le": [{"ref": "m"}, {"div": [{"mul": [{"ref": "n"}, {"sub": [{"ref": "n"}, 1]}]}, 2]}]}
    r = coverage(s, {**m, "constraints": [pair]}, ev)
    assert r["unmapped"] == ["1 ≤ xi < yi ≤ n"]


def test_endpoint_range_maps_to_the_edge_list_only_with_its_own_numbering():
    s = "Input\nThe first line contains n and m (2 ≤ n ≤ 50, 1 ≤ m ≤ 50). Then m lines contain u and v (0 ≤ u, v ≤ n).\nOutput\nx\n"
    e = {"name": "e", "kind": "edges", "min": 1, "max": 50, "vertices_from": "n", "count_from": "m"}
    m = {"fields": [{"name": "n", "kind": "int", "min": 2, "max": 50}, {"name": "m", "kind": "int", "min": 1, "max": 50}, e],
         "lines": [["n", "m"], ["e"]]}
    ev = [{"field": f, "attribute": a, "quote": q} for f, q in (("n", "2 ≤ n ≤ 50"), ("m", "1 ≤ m ≤ 50")) for a in ("min", "max")]
    assert coverage(s, m, ev)["unmapped"] == ["0 ≤ u, v ≤ n"]
    zero = {**e, "base": 0, "min": 0, "max": 49}
    s0 = s.replace("(0 ≤ u, v ≤ n)", "(0 ≤ u, v < n)")
    assert coverage(s0, {**m, "fields": m["fields"][:2] + [zero]}, ev)["unmapped"] == []


def test_a_guarantee_in_words_maps_only_to_a_constraint_or_exact_legacy_quotation():
    s = "Input\nThe line contains n (1 ≤ n ≤ 10). It is guaranteed that exactly one of the numbers is odd.\nOutput\nx\n"
    m = {"fields": [{"name": "n", "kind": "int", "min": 1, "max": 10}], "lines": [["n"]]}
    ev = [{"field": "n", "attribute": a, "quote": "1 ≤ n ≤ 10"} for a in ("min", "max")]
    assert coverage(s, m, ev)["unmapped"] == ["It is guaranteed that exactly one of the numbers is odd"]
    odd = {"eq": [{"mod": [{"ref": "n"}, 2]}, 1]}
    assert coverage(s, {**m, "constraints": [odd]}, ev, [(odd, "It is guaranteed that exactly one of the numbers is odd.")])["unmapped"] == []


def test_a_guarantee_naming_the_declared_value_of_a_legacy_attribute_is_stated_by_it():
    s = ('Input\nA single non-empty string, its length does not exceed 200. It is guaranteed that before the remix, no word contained substring "WUB" in it. '
         "It is also guaranteed that initially the song had at least one word.\nOutput\nx\n")
    f = {"name": "s", "kind": "word", "min": 1, "max": 200, "alphabet": "ABCDEFGHIJKLMNOPQRSTUVWXYZ", "exclude_repeated_token": "WUB"}
    ev = [{"field": "s", "attribute": "max", "quote": "its length does not exceed 200"},
          {"field": "s", "attribute": "exclude_repeated_token", "quote": "It is also guaranteed that initially the song had at least one word."}]
    m = {"fields": [f], "lines": [["s"]]}
    # R6: the exact-sentence exception for this attribute is removed; a quote no longer proves it,
    # so both guarantees stay unmapped (they go to review).
    assert coverage(s, m, ev)["unmapped"] == ["It is guaranteed that before the remix",
                                              "It is also guaranteed that initially the song had at least one word"]
    other = s.replace('"WUB"', '"ABC"')  # the attribute fails its literal check: neither guarantee is stated
    assert coverage(other, m, ev)["unmapped"] == ["It is guaranteed that before the remix",
                                                  "It is also guaranteed that initially the song had at least one word"]
    # Naming the value without quotation marks is not stating it.
    extra = s.replace("\nOutput", " It is guaranteed that WUB never ends the song.\nOutput")
    assert "It is guaranteed that WUB never ends the song" in coverage(extra, m, ev)["unmapped"]


def test_statements_without_an_input_section_never_unblock_notes():
    s, found = source_clauses("A problem without sections (1 ≤ n ≤ 10).")
    assert found is None
    r = coverage("A problem without sections (1 ≤ n ≤ 10).", {"fields": [{"name": "n", "kind": "int", "min": 1, "max": 10}], "lines": [["n"]]})
    assert r["complete"] is False


def graph_manifest(**flags):
    e = {"name": "e", "kind": "edges", "min": 1, "max": 50, "vertices_from": "n", "count_from": "m", **flags}
    return {"fields": [{"name": "n", "kind": "int", "min": 2, "max": 50}, {"name": "m", "kind": "int", "min": 1, "max": 50}, e],
            "lines": [["n", "m"], ["e"]]}


GRAPH_EV = [{"field": f, "attribute": a, "quote": q} for f, q in (("n", "2 ≤ n ≤ 50"), ("m", "1 ≤ m ≤ 50")) for a in ("min", "max")]


def test_the_legend_sentence_describing_the_given_graph_is_a_guarantee():
    # 825E: acyclicity is stated only by "You are given a directed acyclic graph".
    s = ("You are given a directed acyclic graph with n vertices and m edges. A tree is a connected graph without cycles.\n"
         "Input\nThe first line contains n and m (2 ≤ n ≤ 50, 1 ≤ m ≤ 50). Then m lines contain u and v (1 ≤ u, v ≤ n).\nOutput\nx\n")
    assert coverage(s, graph_manifest(directed=True), GRAPH_EV)["unmapped"] == ["You are given a directed acyclic graph with n vertices"]
    assert coverage(s, graph_manifest(directed=True, acyclic=True), GRAPH_EV)["unmapped"] == []
    plain = s.replace("a directed acyclic graph", "an undirected graph")
    assert coverage(plain, graph_manifest(), GRAPH_EV)["unmapped"] == []


def test_a_tree_has_distinct_endpoints_and_no_repeated_edges():
    s = ("Input\nThe first line contains n and m (2 ≤ n ≤ 50, 1 ≤ m ≤ 50). Then m lines contain u and v (1 ≤ u, v ≤ n, u ≠ v). "
         "There are no multiple edges. It's guaranteed that the given graph is a tree.\nOutput\nx\n")
    assert set(coverage(s, graph_manifest(), GRAPH_EV)["unmapped"]) == {"u ≠ v", "There are no multiple edges",
                                                                        "It's guaranteed that the given graph is a tree"}
    assert coverage(s, graph_manifest(tree=True), GRAPH_EV)["unmapped"] == []


def test_a_restatement_covers_the_rest_of_its_sentence():
    s = ("Input\nThe first line contains n and m (2 ≤ n ≤ 50, 1 ≤ m ≤ 50). Then m lines contain u and v (1 ≤ u, v ≤ n). "
         "There is no multiple edges, i.e. for each pair (u, v) there no other pairs (u, v) and (v, u) in the list.\nOutput\nx\n")
    assert coverage(s, graph_manifest(), GRAPH_EV)["unmapped"] == ["There is no multiple edges"]
    assert coverage(s, graph_manifest(simple=True), GRAPH_EV)["unmapped"] == []


def test_a_comma_after_guaranteed_does_not_split_the_guarantee():
    s = "Input\nThe line contains n (3 ≤ n ≤ 10). It is guaranteed, that exactly one of these numbers differs from the others in evenness.\nOutput\nx\n"
    m = {"fields": [{"name": "n", "kind": "int", "min": 3, "max": 10}], "lines": [["n"]]}
    r = coverage(s, m, [{"field": "n", "attribute": a, "quote": "3 ≤ n ≤ 10"} for a in ("min", "max")])
    assert r["unmapped"] == ["It is guaranteed, that exactly one of these numbers differs from the others in evenness"]


def test_a_repaired_repeat_count_is_anchored_by_its_exact_bounds():
    s = "Input\nThe first line contains t ($$$1 \\le t \\le 10^4$$$). Each test case contains n ($$$1 \\le n \\le 10^9$$$).\nOutput\nx\n"
    m = {"fields": [{"name": "n", "kind": "int", "min": 1, "max": 10 ** 9}], "lines": [["n"]], "repeat": {"min": 1, "max": 10000}}
    ev = [{"field": "n", "attribute": a, "quote": "1 \\le n \\le 10^9"} for a in ("min", "max")]
    assert coverage(s, m, ev)["unmapped"] == []
    assert coverage(s, {**m, "repeat": {"min": 1, "max": 1000}}, ev)["unmapped"] == ["1 ≤ t ≤ 10^4"]


def test_a_set_graph_flag_is_cited_from_the_sentence_that_states_it():
    # 977E: the draft sets simple after the feedback but cites nothing.
    uncited = routes_ir(True)
    uncited["evidence"] = [e for e in uncited["evidence"] if e["attribute"] != "simple"]
    c = compile_ir(ROUTES, uncited)["compiler"]
    assert c["status"] == "draft_validated"
    assert any("graph flag cited" in x and "There are no multiple routes" in x for x in c["canonicalization"])
    # 825E: a wrong citation is not repaired by deleting it; the stating sentence is added.
    wrong = routes_ir(True)
    wrong["evidence"] = [e if e["attribute"] != "simple" else {**e, "quote": "Then m lines follow"} for e in wrong["evidence"]]
    assert compile_ir(ROUTES, wrong)["compiler"]["status"] == "draft_validated"


def test_a_permissive_sentence_is_never_cited_for_a_flag():
    permissive = ROUTES.replace("There are no multiple routes connecting the same pair of cities.", "The graph may contain multiple edges and self-loops.")
    uncited = routes_ir(True)
    uncited["evidence"] = [e for e in uncited["evidence"] if e["attribute"] != "simple"]
    c = compile_ir(permissive, uncited)["compiler"]
    assert "Review uncited or unmatched attribute: e.simple" in c["blockers"]
    assert not any("graph flag cited" in x for x in c["canonicalization"])


def test_at_most_one_connection_between_two_vertices_states_simple():
    # 601A: "at most one railway connecting any two towns".
    s = ("Input\nThe first line contains n and m (2 ≤ n ≤ 50, 1 ≤ m ≤ 50). Then m lines contain u and v (1 ≤ u, v ≤ n). "
         "You may assume that there is at most one railway connecting any two towns.\nOutput\nx\n")
    m = graph_manifest(simple=True)
    ev = GRAPH_EV + [{"field": "e", "attribute": "simple", "quote": "You may assume that there is at most one railway connecting any two towns."}]
    checks = review_draft(s, m, ev, [])["checks"]
    assert any(c["attribute"] == "simple" and c["status"] == "literal_present_requires_semantic_review" for c in checks)
    assert coverage(s, m, ev)["unmapped"] == []
