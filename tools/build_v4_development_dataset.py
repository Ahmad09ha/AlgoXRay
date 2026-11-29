"""Build a private development corpus from verified, original authored tasks.

No student submissions, held-out data, or implicit training authorization.
Reference and alternative reference run in isolated pinned workers.
Known authored witnesses are NOT added to the preparation package.
"""
import argparse
from collections import Counter
from datetime import datetime, timezone
import json
from pathlib import Path
import sys
import time

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"backend/src"))
sys.path.insert(0,str(ROOT/"benchmarks/mvp_research"))
from deep_development_cases import cases
from algoxray.v4_contracts import digest, serialize, validate_package
from algoxray.v4_checker import judge_output
from algoxray.v4_engine import oracle
from algoxray.v4_preparation import Session, PreparationLimits, PreparationStore, prepare, replay, engine_revision
from algoxray.v4_preparation_learning import development_records
from algoxray.v4_provider import OllamaProvider
from algoxray.v4_run_report import sha

STREAMS=("authored_defects","synthetic_defects","knowledge_observations","tool_actions")

def verify(task,image):
    p=validate_package(task["package"])
    m=p["manifest"];identity=m["id"]
    session=Session(PreparationLimits(wall_seconds=180,worker_calls=96),image,None,None)
    from algoxray.v4_isolation import execute_stdio
    session.run=execute_stdio
    correct=next(x for x in task["programs"] if x["label"]=="correct")
    rows=[]
    def run_case(case,expected,defect=None):
        stdin=serialize(m,case)
        for _ in range(2):
            ref=oracle(p,stdin,session.execute,case=case)
            if ref.get("status")!="ok" or judge_output(p,case,ref.get("stdout"),expected)["status"]!="accepted":
                raise ValueError("Reference/witness conflict: "+identity)
        accepted=session.execute(correct["source"],stdin)
        if accepted.get("status")!="ok" or judge_output(p,case,accepted.get("stdout"),expected)["status"]!="accepted":
            raise ValueError("Correct control disagrees: "+identity)
        if defect is None:return
        observations=[session.execute(defect["source"],stdin) for _ in range(2)]
        if any(o.get("status")!="ok" or judge_output(p,case,o.get("stdout"),expected)["status"]!="rejected" for o in observations) or observations[0]["stdout"]!=observations[1]["stdout"]:
            raise ValueError("Authored defect lacks stable wrong-answer witness: "+identity+"/"+defect["id"])
        rows.append({"record_type":"verified_authored_development_defect","source_type":"authored_synthetic_not_human_bug",
                     "problem_group":task["family"],"problem_id":identity,"split":"development_only","training_approved":False,
                     "rights_basis":task["rights_basis"],"package_sha256":digest(p),"worker_image":image,"engine_revision":session.revision,
                     "program_id":defect["id"],"fault_label":defect["fault_label"],"label_scope":"authored defect hypothesis; confirmed wrong output, not unique root cause",
                     "reference_code":p["reference"],"correct_control_code":correct["source"],"defective_code":defect["source"],
                     "case":case,"stdin":stdin,"input_sha256":sha(stdin),"expected":expected,"actual":observations[0]["stdout"],
                     "reproduced":True,"oracle_repetitions":2,"alternative_agreed":True})
    for control in p["controls"]:run_case(control["case"],control["expected"])
    for defect in task["programs"]:
        if defect["label"]=="defective":run_case(defect["witness"],defect["expected"],defect)
    return rows,session.calls

def record_identity(row):
    return digest(row)

def add_rows(directory,name,rows,seen):
    with (directory/(name+".jsonl")).open("a",encoding="utf-8",newline="\n") as f:
        for row in rows:
            if row.get("split")!="development_only" or row.get("training_approved") is not False:
                raise ValueError("Invalid corpus eligibility")
            key=record_identity(row)
            if key in seen[name]:continue
            seen[name].add(key)
            f.write(json.dumps({"record_id":key,**row},ensure_ascii=True,allow_nan=False)+"\n")

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--image",required=True)
    parser.add_argument("--output",type=Path,required=True)
    parser.add_argument("--prepare",nargs="*",default=[],help="Problem IDs to prepare using actual local model after corpus verification")
    parser.add_argument("--model-steps",type=int,default=3)
    parser.add_argument("--worker-calls",type=int,default=180)
    parser.add_argument("--seconds",type=int,default=240)
    args=parser.parse_args()
    all_tasks=cases()
    ids={x["package"]["manifest"]["id"] for x in all_tasks}
    if not set(args.prepare)<=ids:raise ValueError("Unknown preparation task")
    out=args.output.resolve()
    out.mkdir(parents=True,exist_ok=False)
    for name in STREAMS:(out/(name+".jsonl")).touch()
    seen={name:set() for name in STREAMS}
    revision=engine_revision()
    report={"scope":"Disclosed original development corpus; no training approval, no student/held-out data",
            "split":"development_only","training_approved":False,"started_utc":datetime.now(timezone.utc).isoformat(),
            "engine_revision":revision,"worker_image":args.image,"families":{},"records":{}}
    def save():
        report["records"]={k:len(v) for k,v in seen.items()}
        (out/"manifest.json").write_text(json.dumps(report,indent=2,ensure_ascii=True,allow_nan=False)+"\n",encoding="utf-8")
    save()
    failed=False
    for task in all_tasks:
        p=task["package"];identity=p["manifest"]["id"]
        row={"family":task["family"],"package_sha256":digest(p),"status":"verification_pending"}
        report["families"][identity]=row
        try:
            started=time.monotonic()
            verified,workers=verify(task,args.image)
            add_rows(out,"authored_defects",verified,seen)
            row.update(status="verified",verified_authored_defects=len(verified),verification_workers=len(workers),
                       verification_seconds=round(time.monotonic()-started,2))
            (out/(identity+"-verification.json")).write_text(json.dumps({"workers":workers,"records":verified},ensure_ascii=True),encoding="utf-8")
        except Exception as exc:
            failed=True
            row.update(status="verification_failed",reason=type(exc).__name__+": "+str(exc)[:180])
        save()
        print(json.dumps({"problem":identity,**row},ensure_ascii=True),flush=True)
    for task in all_tasks:
        p=task["package"];identity=p["manifest"]["id"]
        row=report["families"][identity]
        if identity not in args.prepare or row["status"]!="verified":continue
        try:
            started=time.monotonic()
            limits=PreparationLimits(wall_seconds=args.seconds,worker_calls=args.worker_calls,cases=36,mutants=6,model_steps=args.model_steps,matrix_calls=24)
            artifact=prepare(p,limits=limits,image=args.image,provider=OllamaProvider())
            key=PreparationStore(out/"artifacts").save(artifact)
            row["preparation"]={"status":artifact["status"],"stop_reason":artifact["stop_reason"],"artifact_sha256":key,
                                "tests":len(artifact["tests"]),"core":len(artifact["core"]),"workers":len(artifact["workers"]),
                                "quality":artifact["quality"],"actions":[d.get("decision",{}).get("tool") for d in artifact["decisions"]],
                                "seconds":round(time.monotonic()-started,2)}
            save()
            print(json.dumps({"problem":identity,"preparation":row["preparation"]},ensure_ascii=True),flush=True)
            if artifact["status"]!="completed":
                failed=True
                continue
            exported=development_records(p,artifact,image=args.image,rights_basis=task["rights_basis"],eligible_development=True)
            for dst,src in (("synthetic_defects","logic_bugs"),("knowledge_observations","knowledge_observations"),("tool_actions","tool_actions")):
                # Canonical family is explicit; preserve original problem ID.
                add_rows(out,dst,[{**record,"problem_id":record["problem_group"],"problem_group":task["family"]} for record in exported[src]],seen)
            row["replay"]=[]
            for candidate in task["programs"]:
                result=replay(p,artifact,candidate["source"],suite="extended",image=args.image,
                              limits=PreparationLimits(wall_seconds=120,worker_calls=100))
                observed={"program":candidate["id"],"label":candidate["label"],"status":result["status"],
                          "executed":result["executed"],"planned":result["planned"],"worker_calls":len(result["workers"])}
                row["replay"].append(observed)
                save()
                print(json.dumps({"problem":identity,"replay":observed},ensure_ascii=True),flush=True)
        except Exception as exc:
            failed=True
            row["preparation_error"]=type(exc).__name__+": "+str(exc)[:180]
            save()
            print(json.dumps({"problem":identity,"error":row["preparation_error"]}),flush=True)
    report["completed_utc"]=datetime.now(timezone.utc).isoformat()
    report["status"]="partial" if failed else "completed"
    save()
    print(json.dumps({"status":report["status"],"records":report["records"]},ensure_ascii=True),flush=True)
    return int(failed)

if __name__=="__main__":
    raise SystemExit(main())
