"""Isolated live graph-development retest after competing-route warm-up."""
import argparse,json,sys,time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"backend/src"))
sys.path.insert(0,str(ROOT/"benchmarks/mvp_research"))
from deep_development_cases import cases
from algoxray.v4_preparation import PreparationLimits,PreparationStore,prepare,replay
from algoxray.v4_provider import OllamaProvider

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--image",required=True)
    parser.add_argument("--output",type=Path,required=True)
    args=parser.parse_args()
    task=next(t for t in cases() if t["package"]["manifest"]["id"]=="dev_directed_distance")
    p=task["package"]
    out=args.output.resolve();out.mkdir(parents=True,exist_ok=False)
    started=time.monotonic()
    artifact=prepare(p,limits=PreparationLimits(wall_seconds=180,worker_calls=150,cases=30,mutants=4,model_steps=1),image=args.image,provider=OllamaProvider())
    key=PreparationStore(out/"artifacts").save(artifact)
    report={"scope":"Development retest after observing a missed authored bug; not holdout evidence","artifact_sha256":key,
            "status":artifact["status"],"stop_reason":artifact["stop_reason"],"tests":len(artifact["tests"]),
            "warmup":sum(r["strategy"]=="competing_graph_routes" for r in artifact["tests"]),
            "workers":len(artifact["workers"]),"model_successes":artifact["quality"]["model_successes"],
            "seconds":round(time.monotonic()-started,2),"replays":[]}
    def save():
        (out/"report.json").write_text(json.dumps(report,indent=2,ensure_ascii=True),encoding="utf-8")
    save();print(json.dumps(report),flush=True)
    if artifact["status"]!="completed" or report["warmup"]==0:return 1
    for row in task["programs"]:
        result=replay(p,artifact,row["source"],suite="extended",image=args.image,
                      limits=PreparationLimits(wall_seconds=120,worker_calls=100))
        item={"program":row["id"],"label":row["label"],"status":result["status"],"executed":result["executed"],"planned":result["planned"]}
        report["replays"].append(item);save();print(json.dumps(item),flush=True)
    return 0 if all(x["status"]==("passed_selected_suite" if x["label"]=="correct" else "observed_mismatch") for x in report["replays"]) else 1

if __name__=="__main__":raise SystemExit(main())
