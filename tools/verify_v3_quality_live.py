"""Private, bounded real-worker V3 quality check for a previously reviewed package."""
import argparse,json,time,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/"backend/src"),str(ROOT/"results/private-deps")]
from algoxray.v4_preparation import PreparationLimits,prepare,validate_artifact
from algoxray.v4_provider import OllamaProvider

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--package",type=Path,required=True)
    parser.add_argument("--image",required=True)
    parser.add_argument("--output",type=Path,required=True)
    args=parser.parse_args()
    p=json.loads(args.package.read_text(encoding="utf-8"))
    args.output.mkdir(parents=True,exist_ok=True)
    limits=PreparationLimits(wall_seconds=150,worker_calls=96,cases=16,mutants=4,model_steps=2,matrix_calls=80)
    start=time.monotonic()
    def progress(artifact):
        n=len(artifact["workers"])
        if n%16==0:
            print(artifact["phase"],n,len(artifact["tests"]),flush=True)
    a=prepare(p,limits=limits,image=args.image,provider=OllamaProvider(),checkpoint=progress)
    validate_artifact(p,a,args.image,allow_partial=True)
    report={"status":a["status"],"stop_reason":a["stop_reason"],"seconds":round(time.monotonic()-start,2),
            "workers":len(a["workers"]),"quality":a["quality"],"relations":a["relations"],"published":False}
    (args.output/"report.json").write_text(json.dumps(report,indent=2),encoding="utf-8")
    print(json.dumps(report),flush=True)
    assert a["quality"]["coverage_levels"]["minimum"]>=1
    assert a["quality"]["finite_body_coverage"]["covered"]==4
    assert a["quality"]["finite_body_coverage"]["isolated"]==4
    assert all(r["student_verdict_allowed"] is False for r in a["relations"])
    assert len(a["workers"])<=limits.worker_calls
if __name__=="__main__":main()
