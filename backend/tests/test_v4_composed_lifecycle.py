"""Private composed full-lifecycle tests; no execution of arbitrary code on host."""
import copy,json
import pytest
from algoxray.v4_contracts import digest,validate_package,PackageStore
from algoxray.v4_composed_package import SCOPE,validate_composed_package,ComposedPackageStore
from algoxray.v4_preparation import (PreparationLimits,PreparationStore,prepare,prepare_composed,
    validate_artifact,validate_composed_artifact,replay,replay_composed)
from algoxray.v4_run_report import sha

IMAGE="sha256:"+"a"*64

def fixture():
    return {"scope":SCOPE,"manifest":{"schema_version":3,"id":"composed_lifecycle","title":"Sum","statement":"Sum n values.",
        "output":"tokens","grammar":{"steps":[{"line":[{"name":"n","ranges":[[1,4]]}]},
            {"line":[{"name":"a","ranges":[[-1,-1],[1,3]],"length":{"ref":"n"}}]}]}},
        "reference":"n=int(input())\na=list(map(int,input().split()))\nprint(sum(a))\n",
        "reference_alt":"input()\nprint(sum(int(v) for v in input().split()))\n",
        "controls":[{"case":{"n":1,"a":[-1]},"expected":"-1\n","origin":"independent_calculation"},
                    {"case":{"n":2,"a":[1,3]},"expected":"4\n","origin":"independent_calculation"}],
        "test_plan":{"version":1,"patterns":{}}}

def worker(package):
    calls=[]
    def run(source,stdin,**kwargs):
        calls.append((source,stdin))
        tokens=list(map(int,stdin.split()));total=sum(tokens[1:])
        result=total if source in (package["reference"],package["reference_alt"],"correct") else total+1
        return {"status":"ok","stdout":str(result)+"\n","source_sha256":sha(source),
                "input_sha256":sha(stdin),"image_id":kwargs["image"],"cleanup_confirmed":True}
    return run,calls

def limits(**kwargs):
    return PreparationLimits(**{"wall_seconds":60,"worker_calls":160,"cases":14,"mutants":2,"model_steps":2,"matrix_calls":30,**kwargs})

class Planner:
    model="test-double"
    def __init__(self):self.calls=[]
    def propose(self,task,data,schema):
        assert task=="preparation_plan"
        self.calls.append(data)
        assert data["manifest"]["schema_version"]==3
        json.dumps(data)
        assert "symbolic_predicate" not in data["allowed_tools"]
        assert "metamorphic_probe" not in data["allowed_tools"]
        assert "pattern" not in data["allowed_tools"]
        return {"tool":"targeted_case","target":"general","reason":"mixed union values","case":{"n":3,"a":[1,-1,2]}}

def test_private_composed_full_prepare_persist_and_replay(tmp_path):
    p=fixture();original=copy.deepcopy(p);run,calls=worker(p);provider=Planner()
    store=ComposedPackageStore(tmp_path/"packages")
    key=store.save(p);assert key==digest(p) and store.load(key)==p
    checkpoints=[]
    a=prepare_composed(store.load(key),run=run,image=IMAGE,limits=limits(),provider=provider,checkpoint=lambda x:checkpoints.append(copy.deepcopy(x)))
    assert a["status"]=="completed" and a["development_only"] is True
    assert a["quality"]["mandatory_complete"] and provider.calls
    assert a["quality"]["model_successes"]>0
    assert a["quality"]["confirmed_wrong_answer_mutants"]>0
    assert not a["relations"] and a["knowledge_context"]["reviewed_observations"]==[]
    assert len(a["tests"])>=5 and len({r["id"] for r in a["tests"]})==len(a["tests"])
    for row in a["tests"]:
        assert int(row["expected"])==sum(row["case"]["a"])
        assert row["reference_repetitions"]==2
        assert sum(1 for source,stdin in calls if stdin==row["stdin"] and source==p["reference"])==2
    artifact_store=PreparationStore(tmp_path/"artifacts")
    ak=artifact_store.save(a);a=artifact_store.load(ak)
    validate_composed_artifact(p,a,IMAGE)
    before=len(calls)
    good=replay_composed(p,a,"correct",suite="extended",run=run,image=IMAGE,limits=limits())
    bad=replay_composed(p,a,"wrong",suite="extended",run=run,image=IMAGE,limits=limits())
    assert good["status"]=="passed_selected_suite" and bad["status"]=="observed_mismatch"
    assert good["development_only"] and bad["development_only"]
    assert all(src in ("correct","wrong") for src,_ in calls[before:])
    assert p==original and checkpoints
    for operation in (lambda:validate_package(p),lambda:PackageStore(tmp_path/"public").save(p),
                      lambda:prepare(p,run=run,image=IMAGE),lambda:validate_artifact(p,a,IMAGE),
                      lambda:replay(p,a,"correct",run=run,image=IMAGE)):
        with pytest.raises(ValueError):operation()
    for field,value in (("engine_revision","0"*64),("package_sha256","0"*64),("development_only",False)):
        with pytest.raises(ValueError):validate_composed_artifact(p,{**a,field:value},IMAGE)
    changed=copy.deepcopy(a);changed["tests"][0]["case"]["a"]=[0]
    with pytest.raises(ValueError):validate_composed_artifact(p,changed,IMAGE)

def test_private_composed_resume_and_oracle_conflict():
    p=fixture();run,calls=worker(p)
    partial=prepare_composed(p,run=run,image=IMAGE,limits=limits(worker_calls=9,matrix_calls=0),policy="fixed")
    assert partial["status"]=="partial" and partial["tests"]
    validate_composed_artifact(p,partial,IMAGE,allow_partial=True)
    with pytest.raises(ValueError):replay_composed(p,partial,"correct",run=run,image=IMAGE)
    result=prepare_composed(p,run=run,image=IMAGE,limits=limits(),resume=partial,policy="fixed")
    assert result["status"]=="completed"
    assert result["tests"][:len(partial["tests"])]==partial["tests"]
    validate_composed_artifact(p,result,IMAGE)
    def conflicting(source,stdin,**kwargs):
        r=run(source,stdin,**kwargs)
        if source==p["reference_alt"]:r["stdout"]="9999\n"
        return r
    rejected=prepare_composed(p,run=conflicting,image=IMAGE,limits=limits(),policy="fixed")
    assert rejected["status"]=="partial" and rejected["stop_reason"]=="oracle_unavailable" and not rejected["tests"]

@pytest.mark.parametrize("change",[
    lambda p:p.update(scope="public"),
    lambda p:p.update(catalog={}),
    lambda p:p.update(checker={}),
    lambda p:p.update(provenance={"approved":True}),
    lambda p:p["manifest"].update(output="float_tokens"),
    lambda p:p["controls"][0].update(origin="published"),
    lambda p:p["controls"][0].update(case={"n":1,"a":[0]}),
    lambda p:p["controls"].append(copy.deepcopy(p["controls"][0])),
    lambda p:p["test_plan"]["patterns"].update(a=["ascending"]),
])
def test_private_composed_admission_rejects_unsupported_authority(change):
    p=fixture();change(p)
    with pytest.raises(ValueError):validate_composed_package(p)
