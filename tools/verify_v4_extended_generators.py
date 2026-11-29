"""Verify new proposal tools on original disclosed cases in pinned workers.

This is a development qualification, not independent detection accuracy.
No known witness is fed into the generator; only reviewed controls are excluded.
"""
import argparse
import json
from pathlib import Path
import sys
import time

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"backend/src"))
sys.path.insert(0,str(ROOT/"benchmarks/mvp_research"))
from deep_development_cases import cases
from algoxray.v4_contracts import serialize
from algoxray.v4_checker import judge_output
from algoxray.v4_engine import oracle
from algoxray.v4_isolation import execute_stdio
from algoxray.v4_preparation import Session,PreparationLimits
from algoxray.v4_preparation_symbolic import proposals as symbolic
from algoxray.v4_preparation_structured import proposals as structured
from algoxray.v4_run_report import sha

def qualify(task,tool,image,defect_id):
    package=task["package"]
    manifest=package["manifest"]
    mutant=next(r for r in task["programs"] if r["id"]==defect_id)
    seen=[row["case"] for row in package["controls"]]
    generated=(symbolic(package,seen,target_source=mutant["source"]) if tool=="symbolic_predicate" else structured(package,2026,max_cases=8))
    session=Session(PreparationLimits(wall_seconds=120,worker_calls=80),image,execute_stdio,None)
    result={"tool":tool,"problem":manifest["id"],"target":defect_id,"proposed":len(generated),"observations":[]}
    for proposal in generated:
        case=proposal["case"]
        stdin=serialize(manifest,case)
        if case in seen:continue
        seen.append(case)
        reference=oracle(package,stdin,session.execute,case=case)
        if reference.get("status")!="ok":
            raise RuntimeError("Oracle failed during generator qualification")
        actual=session.execute(mutant["source"],stdin)
        expected=reference["stdout"]
        state=actual.get("status")
        if state=="ok":state=judge_output(package,case,actual["stdout"],expected)["status"]
        row={"kind":proposal["kind"],"case_sha256":sha(stdin),"status":state}
        if state=="rejected":
            again=session.execute(mutant["source"],stdin)
            repeated_ref=oracle(package,stdin,session.execute,case=case)
            reproduced=(again.get("status")=="ok" and again["stdout"]==actual["stdout"] and
                        repeated_ref.get("status")=="ok" and judge_output(package,case,repeated_ref["stdout"],expected)["status"]=="accepted")
            if reproduced:
                row.update(reproduced=True,stdin=stdin,expected=expected,actual=actual["stdout"])
                result["observations"].append(row)
                break
        result["observations"].append(row)
    result["confirmed"]=any(row.get("reproduced") for row in result["observations"])
    result["worker_calls"]=len(session.calls)
    result["workers"]=session.calls
    return result

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--image",required=True)
    p.add_argument("--out",required=True,type=Path)
    args=p.parse_args()
    tasks={t["package"]["manifest"]["id"]:t for t in cases()}
    report={"scope":"Original disclosed development tool qualification only; no student or training data",
            "worker_image":args.image,"results":[]}
    with args.out.open("x",encoding="utf-8") as stream:
        for task,tool,target in (("dev_interval_overlap","symbolic_predicate","strict_touch"),
                                 ("dev_directed_distance","structured_cases","reverse_edges")):
            started=time.monotonic()
            result=qualify(tasks[task],tool,args.image,target)
            result["seconds"]=round(time.monotonic()-started,2)
            report["results"].append(result)
            print(json.dumps({k:v for k,v in result.items() if k not in ("observations","workers")}),flush=True)
        json.dump(report,stream,indent=2,ensure_ascii=True,allow_nan=False)
        stream.write("\n")
    return 0 if all(r["confirmed"] for r in report["results"]) else 1

if __name__=="__main__":raise SystemExit(main())
