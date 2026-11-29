"""Run a private quality-refinement check against a reviewed local package.

No publication or modification of the source package, catalog or knowledge store.
"""
import argparse
import json
import sys
import time
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/"backend/src"),str(ROOT/"results/private-deps")]
from algoxray.v4_preparation import PreparationLimits,prepare,validate_artifact,PreparationStore,replay
from algoxray.v4_provider import OllamaProvider

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--package",type=Path,required=True)
    parser.add_argument("--image",required=True)
    parser.add_argument("--output",type=Path,required=True)
    parser.add_argument("--steps",type=int,default=8)
    args=parser.parse_args()
    package=json.loads(args.package.read_text(encoding="utf-8"))
    args.output.mkdir(parents=True,exist_ok=True)
    started=time.monotonic()
    limits=PreparationLimits(wall_seconds=600,worker_calls=256,cases=40,mutants=6,model_steps=args.steps,matrix_calls=256)
    def progress(artifact):
        q=artifact["quality"]
        if len(artifact["workers"])%12==0:
            print(artifact["phase"],len(artifact["tests"]),len(artifact["workers"]),q["resolved_pairs"],q["possible_pairs"],flush=True)
    artifact=prepare(package,limits=limits,image=args.image,provider=OllamaProvider(),checkpoint=progress)
    validate_artifact(package,artifact,args.image,allow_partial=True)
    key=PreparationStore(args.output/"artifacts").save(artifact)
    report={"artifact":key,"status":artifact["status"],"stop_reason":artifact["stop_reason"],
            "seconds":round(time.monotonic()-started,2),"workers":len(artifact["workers"]),
            "quality":artifact["quality"],"published":False}
    (args.output/"report.json").write_text(json.dumps(report,indent=2),encoding="utf-8")
    print(json.dumps(report),flush=True)
    return 0 if artifact["status"]=="completed" else 1

if __name__=="__main__":raise SystemExit(main())
