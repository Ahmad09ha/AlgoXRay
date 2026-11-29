"""Exact evidence projection, with no semantic approval from model text."""
import copy
import pytest
from algoxray.v4_composed_review import review_draft,claims_for,review_package,propose_evidence,source_excerpts
from algoxray.v4_domain_grammar import GrammarPlan
from algoxray.v4_provider import MockProvider,ProviderError

SPEC={"steps":[{"line":[{"name":"n","ranges":[[1,4]]}]},
 {"line":[{"name":"a","ranges":[[-1,-1],[1,3]],"length":{"ref":"n"}}]},
 {"repeat":{"name":"rows","count":{"ref":"n"},"body":[{"line":[{"name":"x","ranges":[[-4,4]]}]}]}}]}
SOURCE="Task\nInput\nThe first line contains n (1 <= n <= 4).\nThe second line contains n integers, each -1 or from 1 to 3.\nThen n rows follow, with one integer x (-4 <= x <= 4).\nOutput\nPrint one integer.\nExamples\nInput\n1\n-1\n4\nOutput\n4\n"
def test_exact_source_claim_projection_and_binding():
    claims=claims_for(GrammarPlan.compile(SPEC),"tokens")
    assert len({c["path"] for c in claims})==len(claims)
    assert any(c["kind"]=="interval_union" for c in claims)
    assert any(c["kind"]=="repeat_count" for c in claims)
    quote={"0":"The first line contains n (1 <= n <= 4).","1":"The second line contains n integers, each -1 or from 1 to 3.",
           "2":"Then n rows follow, with one integer x (-4 <= x <= 4)."}
    evidence=[{"path":c["path"],"quote":"Print one integer." if c["section"]=="output" else quote[c["path"].split("/")[2]]} for c in claims]
    report=review_draft(SOURCE,SPEC,"tokens",evidence,samples=[{"stdin":"1\n-1\n4\n","stdout":"4\n"}])
    assert not report["missing_evidence"] and report["requires_semantic_review"]
    assert not report["public_admission"] and report["samples"][0]["status"]=="input_roundtrip_only"
    assert all(x["status"]=="pending_semantic_review" for x in report["claims"])
    for row in report["claims"]:
        q=row["quotations"][0];assert SOURCE[q["start"]:q["end"]]==q["quote"]
    altered=copy.deepcopy(SPEC);altered["steps"][0]["line"][0]["ranges"][0][1]=5
    stale=review_draft(SOURCE,altered,"tokens",evidence)
    assert stale["grammar_sha256"]!=report["grammar_sha256"]
    assert "/steps/0/line/0/ranges/0/1" in stale["missing_evidence"]

def test_fabrication_wrong_section_and_ambiguous_quote_are_not_evidence():
    path="/steps/0/line/0/ranges/0/1"
    report=review_draft(SOURCE,SPEC,"tokens",[{"path":path,"quote":"The first line contains n (1 <= n <= 5)."},
        {"path":path,"quote":"4\nOutput\n4"},{"path":path,"quote":"4"}])
    assert path in report["missing_evidence"]
    row=next(c for c in report["claims"] if c["path"]==path)
    assert [q["status"] for q in row["quotations"]]==["quote_not_in_section","quote_not_in_section","ambiguous_quote"]
    assert all(q["start"] is None and q["end"] is None for q in row["quotations"])
    assert review_draft(SOURCE,SPEC,"tokens",samples=[{"stdin":"1\n0\n4\n","stdout":"4"}])["samples"][0]["status"]=="rejected"

@pytest.mark.parametrize("evidence",[
    [{"path":"/unknown","quote":"1"}],
    [{"path":"/output","quote":"Print one integer.","approved":True}],
    [{"path":"/output","quote":"Print one integer."}]*2,
    [{"path":"/output","quote":""}],
])
def test_reject_invalid_evidence(evidence):
    with pytest.raises(ValueError):review_draft(SOURCE,SPEC,"tokens",evidence)

def test_provider_is_advisory_and_schema_validated():
    excerpts=source_excerpts(SOURCE);assert len(excerpts)==4
    for excerpt in excerpts:assert SOURCE[excerpt["start"]:excerpt["end"]]==excerpt["quote"]
    response={"mappings":[{"path":"/output","excerpt":"e3"},
                          {"path":"/steps/0/line/0/ranges/0/1","excerpt":"e3"}]}
    report=propose_evidence(MockProvider(response),SOURCE,SPEC,"tokens")
    assert "/steps/0/line/0/ranges/0/1" in report["missing_evidence"]
    assert report["public_admission"] is False
    with pytest.raises(ProviderError):propose_evidence(MockProvider({"mappings":[],"approved":True}),SOURCE,SPEC,"tokens")
    with pytest.raises(ProviderError):propose_evidence(MockProvider({"mappings":[{"path":"/output","excerpt":"fake"}]}),SOURCE,SPEC,"tokens")
    with pytest.raises(ValueError):review_draft("No section headings",SPEC,"tokens")

def test_dependent_sum_and_derived_bounds_are_explicit():
    spec={"steps":[{"line":[{"name":"n","ranges":[[1,4]]}]},
        {"line":[{"name":"a","ranges":[[1,3]],"length":{"ref":"n"},"sum_max":5}]},
        {"line":[{"name":"q","ranges":[[1,5]],"upper":{"sum":"a"}}]}]}
    statement="Task\nInput\nn is from 1 to 4. Then n numbers 1 to 3 whose sum is at most 5.\nq is positive and at most the sum of a.\nOutput\nPrint the answer."
    report=review_draft(statement,spec,"tokens",[
        {"path":"/steps/1/line/0/sum_max","quote":"whose sum is at most 5"},
        {"path":"/steps/2/line/0/upper","quote":"q is positive and at most the sum of a."},
        {"path":"/steps/2/line/0/ranges/0/1","quote":"q is positive and at most the sum of a."}])
    rows={x["path"]:x for x in report["claims"]}
    assert rows["/steps/1/line/0/sum_max"]["status"]=="pending_semantic_review"
    assert rows["/steps/2/line/0/upper"]["status"]=="pending_semantic_review"
    assert rows["/steps/2/line/0/ranges/0/1"]["status"]=="missing_or_unmatched_evidence"


@pytest.mark.parametrize("source",[
    "Task\nExamples\nInput\n1\nOutput\n2",
    "Task\nInput\nOutput\nPrint one integer.",
    "Task\nInput\nn\nOutput\nExamples\nInput\n1\nOutput\n2",
    "Task\nInput\nn\nInput\nm\nOutput\nanswer",
])
def test_reject_sample_only_or_ambiguous_sections(source):
    with pytest.raises(ValueError):review_draft(source,SPEC,"tokens")

def test_package_review_report_is_recomputed_after_reload():
    import json
    from test_v4_composed_lifecycle import fixture
    from algoxray.v4_composed_review import validate_review_report
    package=fixture()
    package["manifest"]["statement"]="Sum the values.\nInput\nn is from 1 to 4. Values are -1 or 1 to 3.\nOutput\nPrint the sum."
    evidence=[{"path":"/output","quote":"Print the sum."}]
    report=review_package(package,evidence)
    loaded=json.loads(json.dumps(report))
    assert validate_review_report(package,loaded)==report
    for key,value in (("public_admission",True),("requires_semantic_review",False),("package_sha256","0"*64)):
        with pytest.raises(ValueError):validate_review_report(package,{**loaded,key:value})
    altered=copy.deepcopy(loaded);altered["claims"][-1]["quotations"][0]["start"]=0
    with pytest.raises(ValueError):validate_review_report(package,altered)
    changed=copy.deepcopy(package);changed["reference"]+="\n# changed"
    with pytest.raises(ValueError):validate_review_report(changed,loaded)
