"""Step 3.3: formula images on Codeforces pages (445B pattern)."""
import pytest

from algoxray.problem_engine_v3 import CompileError, understand
from algoxray.v4_authoring import FORMULA_MARK, parse_problem
from algoxray.v4_clause_coverage import clause_coverage, formula_gap
from algoxray.v4_intake import prepare_problem, transcribe_formulas, untranscribed_formulas, validate_intake

URL = "https://codeforces.com/problemset/problem/445/B"


def page(input_html, legend="DZY has n chemicals."):
    return ('<div class="problem-statement"><div class="header"><div class="title">B. Chemistry</div></div>'
            '<div><p>%s</p></div>'
            '<div class="input-specification"><div class="section-title">Input</div><p>%s</p>'
            '<p>Each of the next m lines contains two integers x and y.</p></div>'
            '<div class="output-specification"><div class="section-title">Output</div><p>Print one integer.</p></div>'
            '<div class="sample-tests"><div class="sample-test"><div class="input"><div class="title">Input</div><pre>1 0</pre></div>'
            '<div class="output"><div class="title">Output</div><pre>1</pre></div></div></div></div>') % (legend, input_html)


NO_ALT = 'The first line contains two integers n and m <img class="tex-formula" src="/x.png"/>.'
WITH_ALT = 'The first line contains two integers n and m <img class="tex-formula" alt="$$$1 \\le n \\le 50$$$" src="/x.png"/>.'


def prepared(html):
    return prepare_problem("codeforces", url=URL, importer=lambda url: parse_problem(html, url))


class NoCalls:
    def propose(self, *args, **kwargs):
        raise AssertionError("no model call may be spent on an untranscribed formula")


def test_importer_marks_a_formula_image_without_text():
    d = parse_problem(page(NO_ALT), URL)
    assert FORMULA_MARK in d["statement"] and untranscribed_formulas(d["statement"]) == 1
    assert any("operator must type" in x for x in d["limitations"])


def test_importer_keeps_alt_text_when_present():
    d = parse_problem(page(WITH_ALT), URL)
    assert FORMULA_MARK not in d["statement"]
    assert "1 \\le n \\le 50" in d["statement"]
    assert not any("formula" in x for x in d["limitations"])


def test_gate_blocks_the_clause_and_understanding_spends_no_model_call():
    d = prepared(page(NO_ALT))
    assert formula_gap(d["statement"])
    cov = clause_coverage(d["statement"], {"fields": [], "lines": []}, [], [])
    blocked = [c for c in cov["clauses"] if c["status"] == "unmapped" and FORMULA_MARK in c["text"]]
    assert blocked and "operator must type" in cov["hints"][blocked[0]["text"]]
    with pytest.raises(CompileError) as info:
        understand(d["statement"], d["intake"], NoCalls())
    assert info.value.code == "formula_not_transcribed" and "operator must type" in str(info.value)


def test_operator_transcription_replaces_the_mark_with_provenance():
    d = prepared(page(NO_ALT))
    with pytest.raises(ValueError, match="exactly 1"):
        transcribe_formulas(d, ["a", "b"])
    with pytest.raises(ValueError, match="1..200"):
        transcribe_formulas(d, [FORMULA_MARK])
    t = transcribe_formulas(d, ["(1 ≤ n ≤ 50, 0 ≤ m ≤ n(n-1)/2)"])
    assert FORMULA_MARK not in t["statement"] and "0 ≤ m ≤ n(n-1)/2" in t["statement"]
    validate_intake(t["intake"], t["statement"])
    assert "Operator transcribed formula image 1: (1 ≤ n ≤ 50, 0 ≤ m ≤ n(n-1)/2)" in t["intake"]["clarifications"]
    assert not any(FORMULA_MARK in x for x in t["intake"]["clarifications"])
    assert formula_gap(t["statement"]) == ""
    with pytest.raises(ValueError, match="hash mismatch"):
        validate_intake(t["intake"], d["statement"])


def test_a_formula_image_in_the_legend_does_not_block():
    d = prepared(page("The first line contains two integers n and m.", legend='DZY has <img class="tex-formula" src="/y.png"/> chemicals.'))
    assert untranscribed_formulas(d["statement"]) == 1 and formula_gap(d["statement"]) == ""


def test_operator_can_transcribe_with_the_bound_intake_and_session_token():
    from fastapi.testclient import TestClient
    from algoxray.api import app

    intake = prepared(page(NO_ALT))
    assert intake["formula_count"] == 1
    body = {"statement": intake["statement"], "intake": intake["intake"],
            "formulas": ["(1 ≤ n ≤ 50, 0 ≤ m ≤ n(n-1)/2)"]}
    with TestClient(app) as client:
        path = "/api/v4/packages/intake/transcribe"
        assert client.post(path, json=body).status_code == 403
        token = client.get("/api/session").json()["custom_code_token"]
        headers = {"x-algoxray-token": token}
        assert client.post(path, json={**body, "statement": body["statement"] + " "}, headers=headers).status_code == 422
        response = client.post(path, json=body, headers=headers)
        assert response.status_code == 200
        updated = response.json()
    assert updated["formula_count"] == 0 and FORMULA_MARK not in updated["statement"]
    assert updated["intake"]["samples"] == intake["samples"]
    assert updated["intake"]["source_url"] == URL
    validate_intake(updated["intake"], updated["statement"])
