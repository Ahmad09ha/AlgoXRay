import copy
import pytest
from algoxray.problem_engine_v3 import (compile_ir,understand,extract_samples,quoted_samples,
    CompileError,source_candidate,to_ir,REVISION)
from algoxray.v4_intake import prepare_problem
from algoxray.v4_contracts import parse_stdin,serialize
from algoxray.v4_provider import ProviderError

def integer(name="n",lo=1,hi=9):return {"name":name,"kind":"int","min":lo,"max":hi}
def word(name="s",lo=1,hi=8):return {"name":name,"kind":"word","min":lo,"max":hi,"alphabet":"abc"}
def ints(name="a",**kwargs):return {"name":name,"kind":"ints","min":0,"max":9,**kwargs}
def matrix(**kwargs):return {"name":"a","kind":"matrix","min":0,"max":9,**kwargs}
def make_ir(rows,repeat=None,relations=None,output=None,unresolved=None):
    ir={"rows":rows,"output":output or {"policy":"tokens"},"evidence":[],"unresolved":unresolved or []}
    if repeat is not None:ir["repeat"]=repeat
    if relations is not None:ir["relations"]=relations
    return ir
def rep(lo=1,hi=10):return {"min":lo,"max":hi,"quote":f"{lo} <= t <= {hi}"}
# Synthetic development matrix. Separate from any future independently held-out set.
VALID=[
 ("scalar",make_ir([[integer()]]),"4"),
 ("negative_scalar",make_ir([[integer(lo=-9,hi=-1)]]),"-4"),
 ("zero_scalar",make_ir([[integer(lo=0,hi=0)]]),"0"),
 ("two_scalars",make_ir([[integer("n"),integer("m")]]),"1 2"),
 ("separate_scalars",make_ir([[integer("n")],[integer("m")]]),"1\n2"),
 ("word",make_ir([[word()]]),"abc"),
 ("punctuation",make_ir([[{**word(lo=3,hi=3),"alphabet":"+-X"}]]),"++X"),
 ("choices",make_ir([[{"name":"s","kind":"word","min":2,"max":4,"choices":["GO","STOP","WAIT"]}]]),"STOP"),
 ("fixed_list",make_ir([[ints(length=3)]]),"0 1 2"),
 ("dependent_list",make_ir([[integer()],[ints(length_from="n")]]),"3\n0 1 2"),
 ("unique_list",make_ir([[ints(length=3,unique=True)]]),"0 1 2"),
 ("sorted_list",make_ir([[ints(length=3,sorted=True)]]),"0 1 1"),
 ("fixed_matrix",make_ir([[matrix(rows=2,cols=3)]]),"1 2 3\n0 1 2"),
 ("dependent_matrix",make_ir([[integer("n",1,4),integer("m",1,4)],[matrix(rows_from="n",cols_from="m")]]),"2 2\n0 1\n2 3"),
 ("repeat_scalar",make_ir([[integer()]],rep()),"2\n1\n2"),
 ("repeat_binary",make_ir([[integer("a",0,1),integer("b",0,1),integer("c",0,1)]],rep(1,1000)),"2\n1 1 1\n0 0 0"),
 ("repeat_words",make_ir([[word()]],rep()),"2\nabc\nb"),
 ("repeat_list",make_ir([[integer()],[ints(length_from="n")]],rep(1,4)),"2\n2\n1 2\n1\n9"),
 ("float_output",make_ir([[integer()]],output={"policy":"float_tokens","tolerance":{"abs":0.001,"rel":0.001}}),"1"),
 ("relation",make_ir([[integer("a",1,3),integer("b",4,9)]],relations=[{"left":"a","right":"b","op":"lt"}]),"2 4"),
]
@pytest.mark.parametrize("name,ir,stdin",VALID,ids=[x[0] for x in VALID])
def test_supported_development_families(name,ir,stdin):
    # No evidence invented: the draft can compile but remains unapproved.
    statement="Synthetic fixture "+name+"\n"+ir.get("repeat",{}).get("quote","")
    intake=prepare_problem("text",text=statement,samples=[{"stdin":stdin,"stdout":"0"}])["intake"]
    d=compile_ir(statement,ir,intake)
    assert d["compiler"]["lowered_to"]==2
    assert d["compiler"]["approval_required"]
    assert not d["compiler"]["semantic_completeness_verified"]
    assert len(d["compiler"]["roundtrip_checks"])==5
    m=d["manifest"]
    assert parse_stdin(m,serialize(m,parse_stdin(m,stdin)))==parse_stdin(m,stdin)

INVALID=[
 ("nested", {**make_ir([[integer()]]),"nested_repeat":{"max":2}}, "unsupported_structure"),
 ("decimal", make_ir([[{"name":"x","kind":"decimal","min":0,"max":1}]]),"unsupported_structure"),
 ("graph", make_ir([[{"name":"g","kind":"graph","min":1,"max":20}]]),"unsupported_structure"),
 ("unknown_predicate", {**make_ir([[integer()]]),"predicate":"exec('print(1)')"},"unsupported_structure"),
 ("repeat_over_budget",make_ir([[integer()]],rep(1,1001)),"execution_capacity_or_domain"),
 ("byte_over_budget",make_ir([[word(lo=1,hi=100)]],rep(1,1000)),"execution_capacity_or_domain"),
 ("impossible_unique",make_ir([[{"name":"v","kind":"ints","min":0,"max":1,"length":3,"unique":True}]]),"invalid_contract"),
]
@pytest.mark.parametrize("name,ir,code",INVALID,ids=[x[0] for x in INVALID])
def test_unsupported_is_not_silently_approximated(name,ir,code):
    before=copy.deepcopy(ir)
    with pytest.raises(CompileError) as error:compile_ir("Synthetic "+name,ir)
    assert error.value.code==code
    assert ir==before

def test_exact_sample_extraction_and_quote_only_fallback():
    s="Title\nInput\nA number.\nOutput\nPrint a number.\nExamples\nInput\n1\nOutput\n2\nInput\n3\nOutput\n4\nNote\nExplanation."
    assert extract_samples(s)==[{"stdin":"1","stdout":"2"},{"stdin":"3","stdout":"4"}]
    assert quoted_samples(s,["Input\n1\nOutput\n2"])==[{"stdin":"1","stdout":"2"}]
    with pytest.raises(CompileError):quoted_samples(s,["Input\n1\nOutput\n9"])
    with pytest.raises(CompileError):quoted_samples(s,["Input\n1\nOutput\n"])
    assert not extract_samples("Title\nInput\nA number.\nOutput\nPrint a number.")

def test_repeat_quote_and_semantic_gaps_block_approval():
    s="Input\nThe number t is given.\nOutput\nPrint the result."
    ir=make_ir([[integer()]],rep(),unresolved=["Sum of n across all cases"])
    out=compile_ir(s,ir)
    assert out["compiler"]["status"]=="needs_review"
    assert any("Unverified repeat" in x for x in out["provenance"]["unresolved"])
    assert "Sum of n across all cases" in out["provenance"]["unresolved"]

class Sequence:
    def __init__(self,items):self.items=list(items);self.calls=[]
    def propose(self,task,context,schema):
        self.calls.append((task,context))
        return self.items.pop(0)

def test_retry_uses_sample_feedback_and_no_fabricated_values():
    s="Input\nAn integer n (1 <= n <= 9).\nOutput\nPrint n.\nExamples\nInput\n3\nOutput\n3"
    good=make_ir([[integer()]])
    good["evidence"]=[{"field":"n","attribute":a,"quote":"1 <= n <= 9"} for a in ("min","max")]
    bad=make_ir([[integer(hi=2)]])
    provider=Sequence([bad,good])
    out=understand(s,None,provider,attempts=2)
    assert out["compiler"]["sample_origin"]=="source_labels"
    assert out["compiler"]["status"]=="draft_validated"
    assert len(out["compiler"]["history"])==2
    assert "sample_mismatch" in provider.calls[-1][1]["repair_feedback"][0]
    assert out["intake"]["samples"]==[{"stdin":"3","stdout":"3"}]

def test_recognized_grammar_is_not_auto_approved_without_model():
    s=("Input\nThe first line contains an integer n (1 <= n <= 100). "
       "Each of the following n lines contains one word. "
       "All the words consist of lowercase Latin letters and possess the lengths of from 1 to 100 characters. Output\nPrint n lines.")
    assert source_candidate(s)
    class Offline:
        def propose(self,*args):raise ProviderError("local_model_unavailable")
    d=understand(s,None,Offline())
    assert d["compiler"]["status"]=="needs_review"
    assert any("model review did not complete" in x for x in d["provenance"]["unresolved"])

def test_api_preserves_author_guard_and_legacy_engine(monkeypatch):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from algoxray import problem_engine_api
    from algoxray.v4_preparation import engine_revision
    revision=engine_revision()
    app=FastAPI();app.include_router(problem_engine_api.router_for_problem_engine(lambda request:None,"author"))
    c=TestClient(app)
    url="/api/v4/problem-engine"
    assert c.get(url+"/capabilities").json()["revision"]==REVISION
    assert c.post(url+"/draft",json={"statement":"Input","schema_version":2}).status_code==403
    assert c.post(url+"/draft",headers={"X-AlgoXRay-Token":"author"},json={"statement":"Input","schema_version":1}).status_code==422
    monkeypatch.setattr(problem_engine_api,"provider_for",lambda *a,**k:Sequence([make_ir([[integer()]])]*4))
    r=c.post(url+"/draft",headers={"X-AlgoXRay-Token":"author"},json={"statement":"Read n.","schema_version":2})
    assert r.status_code==200,r.text
    assert r.json()["status"]=="draft_unreviewed"
    assert engine_revision()==revision


def test_model_quote_fallback_only_uses_complete_source_pair():
    statement=("A problem\nInput\nAn integer n (1 <= n <= 9).\nOutput\nPrint n.\n"
               "Examples\nThe following is a sample:\nInput\n3\nOutput\n3\nNote\nThis is an illustration.")
    good=make_ir([[integer()]])
    good["evidence"]=[{"field":"n","attribute":a,"quote":"1 <= n <= 9"} for a in ("min","max")]
    p=Sequence([{"quotes":["Input\n3\nOutput\n3"]},good])
    d=understand(statement,None,p,attempts=2)
    assert d["compiler"]["sample_origin"]=="model_located_source_quotes"
    assert d["intake"]["samples"]==[{"stdin":"3","stdout":"3"}]
    assert len(p.calls)==2
    assert all(task=="contract_draft" for task,_ in p.calls)
    assert [ctx["stage"] for _,ctx in p.calls]==["sample_quote_extraction","problem_understanding_v3"]
    p=Sequence([{"quotes":["Input\n3\nOutput\n5"]},good])
    d=understand(statement,None,p,attempts=2)
    assert d["compiler"]["sample_origin"]=="missing"
    assert not d["intake"]["samples"]
    assert d["compiler"]["history"][0]["status"]=="rejected"

def test_declared_large_list_is_not_clipped_to_worker_limit():
    ir=make_ir([[ints(length=10000)]])
    with pytest.raises(CompileError) as e:compile_ir("Read 10000 integers.",ir)
    assert e.value.code=="execution_capacity_or_domain"
    assert ir["rows"][0][0]["length"]==10000
