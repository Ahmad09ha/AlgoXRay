import copy
from algoxray.learning_hints import evidence,tutor,candidate_pool
SOURCE='t=int(input())\nfor _ in range(t):\n    s=input()\n    if len(s)<10:\n        print(s)\n    else:\n        print(s[0]+str(len(s)-2)+s[-1])\n'
def data():
    return {"status":"observed_mismatch","student_source":SOURCE,"problem":{"statement":"Abbreviate words only if longer than 10."},"witness":{"stdin":"1\nabcdefghij\n","student":{"status":"ok","stdout":"a8j"},"reference":{"stdout":"abcdefghij"},"judgment":{"status":"rejected"},"trace":{"events":[{"event_id":"e1","kind":"line","frame_id":"f","line":4,"locals":{"s":"abcdefghij"}},{"event_id":"e2","kind":"line","frame_id":"f","line":7,"locals":{"s":"abcdefghij"}}]}}}
class Planner:
    model="test-double"
    def __init__(self,contradict=False):self.calls=0;self.contradict=contradict
    def propose(self,task,context,schema):
        self.calls+=1
        candidate=next(x["id"] for x in context["candidate_edits"] if x["line"]==4 and x["edit"]=="Lt_to_LtE")
        return {"category":"boundary","hypotheses":[{"text":"راجع حالة المساواة","line":4,"event_ids":["e1"]}],
                "facts":[{"event_id":"e1","variable":"s","value":"wrong" if self.contradict and self.calls==1 else "abcdefghij"}],
                "candidate_id":candidate}
def test_tutor_corrects_conflict_then_verifies_candidate():
    d=data();provider=Planner(True);calls=[]
    def probe(source):
        calls.append(source)
        assert "<= 10" in source
        return {"status":"no_witness_found","witness":{"stdin":d["witness"]["stdin"],"judgment":{"status":"accepted"}}}
    r=tutor(d,provider,probe)
    assert provider.calls==2 and len(calls)==1
    assert [x["level"] for x in r["learning_hints"]]==[1,2,3,4,5]
    assert r["learning_hints"][-1]["authority"]=="witness_verified"
    assert r["learning_hints"][-1]["after"]=="if len(s) <= 10:"
def test_tutor_never_claims_success_from_absent_witness():
    r=tutor(data(),Planner(),lambda source:{"status":"no_witness_found"})
    assert r["experiments"][0]["status"]=="inconclusive"
    assert all(h["authority"]!="witness_verified" for h in r["learning_hints"])
def test_tutor_rejects_unknown_anchor():
    class Bad(Planner):
        def propose(self,*args):
            p=super().propose(*args);p["hypotheses"][0]["event_ids"]=["invented"];return p
    r=tutor(data(),Bad(),lambda source:1/0)
    assert r["status"]=="unavailable_or_invalid" and r["attempts"]==2
    assert not r["experiments"]
def test_evidence_for_loop_omissions_and_no_verdict_on_success():
    d=data();d["student_source"]="for i in range(n-1):\n    print(a[i])"
    d["witness"]["trace"]["events"][0].update(line=1,locals={"i":0,"n":2,"a":[1,2]})
    d["localization"]={"loop_bounds":[{"event_ids":["e1"],"observed_read_indices":[0],"omitted_indices":[1],"range_source":"range(n-1)"}]}
    hints,_=evidence(d)
    assert len(hints)==3 and hints[-1]["authority"]=="candidate"
    d["status"]="no_witness_found";assert not evidence(d)[0]

def test_router_uses_existing_analysis_and_explicit_consent(monkeypatch):
    from fastapi import APIRouter,FastAPI,Request
    from fastapi.testclient import TestClient
    from algoxray.v4_api import CatalogAnalysis
    from algoxray import learning_hints
    from algoxray.v4_provider import ProviderError
    base=APIRouter(prefix="/api/v4")
    requests=[]
    @base.post("/catalog/analyze")
    def analyze(body:CatalogAnalysis,request:Request):
        requests.append(body)
        return data()
    def denied(model,consent):
        assert not consent
        raise ProviderError("cloud_consent_required")
    monkeypatch.setattr(learning_hints,"provider_for",denied)
    app=FastAPI();app.include_router(learning_hints.router_for_learning(base,lambda request:None))
    client=TestClient(app)
    body={"problem_id":"words","package_key":"a"*64,"source":SOURCE,"analysis_id":"b"*32,
          "mode":"trace","stdin":"1\\nabcdefghij\\n","model":"cloud-test","cloud_consent":False}
    url="/api/v4/catalog/learning"
    report=client.post(url+"/analyze",json=body)
    assert report.status_code==200,report.text
    r=report.json()
    assert r["ai"]["status"]=="pending" and r["learning_hints"]
    assert not requests[0].use_ai
    reply=client.post(url+"/explain",json={"key":r["explanation_key"]})
    assert reply.status_code==200 and reply.json()["status"]=="consent_required"
    assert len(requests)==1
    assert client.post(url+"/explain",json={"key":r["explanation_key"]}).status_code==404

def test_loop_and_arithmetic_candidate_selection():
    for source,line,edit,value,category in [
        ("n=int(input())\nfor i in range(n-1):\n    print(i)\n",2,"range_stop_plus_one",3,"loop"),
        ("x=int(input())\nprint(x-1)\n",2,"Sub_to_Add",4,"calculation")]:
        d=data();d["student_source"]=source
        d["witness"]["trace"]["events"]=[{"event_id":"e1","kind":"line","frame_id":"f","line":line,"locals":{"n":value,"x":value}}]
        class Select:
            def propose(self,task,context,schema):
                choice=next(x["id"] for x in context["candidate_edits"] if x["line"]==line and x["edit"]==edit)
                return {"category":category,"hypotheses":[{"text":"راجع العملية","line":line,"event_ids":["e1"]}],
                        "facts":[{"event_id":"e1","variable":"x","value":value}],"candidate_id":choice}
        observed=[]
        def probe(src):
            observed.append(src)
            return {"status":"no_witness_found","witness":{"stdin":d["witness"]["stdin"],"judgment":{"status":"accepted"}}}
        r=tutor(d,Select(),probe)
        assert r["category"]==category and len(observed)==1
        assert r["learning_hints"][-1]["authority"]=="witness_verified"


def accumulator_data():
    source="t = int(input())\nans = 1\nfor _ in range(t):\n    s = input().strip()\n    if s[1] == '+':\n        ans += 1\n    else:\n        ans -= 1\nprint(ans)\n"
    def event(i,line,**values):return {"event_id":"E"+str(i),"kind":"line","frame_id":"F","line":line,"locals":values}
    d=data();d["student_source"]=source;d["problem"]["statement"]="Initially x is 0. Apply each increment or decrement."
    d["witness"].update(stdin="1\n++X\n",student={"status":"ok","stdout":"2"},reference={"stdout":"1"},
        trace={"events":[event(1,2,t=1),event(2,3,t=1,ans=1),event(3,4,t=1,ans=1,_=0),
                        event(4,5,t=1,ans=1,s="++X"),event(5,6,t=1,ans=1,s="++X"),event(6,3,t=1,ans=2,s="++X"),event(7,9,t=1,ans=2,s="++X")]})
    return d

def test_accumulator_initialization_probe_precedes_ai_and_rejects_invented_quote():
    d=accumulator_data()
    probes=[]
    class AI:
        calls=0
        def propose(self,task,context,schema):
            self.calls+=1
            assert context["stage"]=="review_verified_initial_state"
            assert context["observed"]["tested_initial"]==0
            return {"focus":"initialization","source_quote":"Invented initial value 0" if self.calls==1 else "Initially x is 0."}
    def probe(source):
        probes.append(source)
        assert "ans = 0" in source and "if s[1] == '+':" in source
        return {"status":"no_witness_found","witness":{"stdin":d["witness"]["stdin"],"judgment":{"status":"accepted"}}}
    ai=AI();r=tutor(d,ai,probe)
    assert len(probes)==1 and ai.calls==2
    assert r["category"]=="state" and r["status"]=="ok"
    assert r["model_review"]["status"]=="source_quote_matched"
    assert [h["level"] for h in r["learning_hints"]]==[1,2,3,4,5]
    assert r["learning_hints"][-1]["line"]==2
    assert r["learning_hints"][-1]["before"]=="ans = 1"
    assert r["learning_hints"][-1]["after"]=="ans = 0"

def test_state_probe_not_proof_when_model_unavailable_or_replay_inconclusive():
    from algoxray.v4_provider import ProviderError
    class Offline:
        def propose(self,*args):raise ProviderError("local_model_unavailable")
    d=accumulator_data()
    rejected=tutor(d,Offline(),lambda source:{"status":"no_witness_found"})
    assert rejected["experiments"][0]["status"]=="inconclusive"
    assert not any(h["authority"]=="witness_verified" for h in rejected["learning_hints"])
    accepted=tutor(d,Offline(),lambda source:{"status":"no_witness_found","witness":{"stdin":d["witness"]["stdin"],"judgment":{"status":"accepted"}}})
    assert accepted["status"]!="ok"
    assert accepted["learning_hints"][-1]["authority"]=="witness_verified"

def test_state_requires_real_snapshot_and_rejects_unrelated_output_or_assignment():
    from algoxray.learning_hints import initialization_candidate
    d=accumulator_data()
    ev=d["witness"]["trace"]["events"]
    assert initialization_candidate(d,ev)["proposed"]==0
    ev[-1]["locals"]["ans"]=4
    assert initialization_candidate(d,ev) is None
    d=accumulator_data();d["student_source"]=d["student_source"].replace("    ans -= 1","    ans = 1")
    assert initialization_candidate(d,d["witness"]["trace"]["events"]) is None
