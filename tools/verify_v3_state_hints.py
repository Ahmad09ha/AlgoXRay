"""Private Bit++ witness test using the real isolated worker and local model."""
import argparse,json,os,sys,time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/"backend/src"),str(ROOT/"results/private-deps")]
from algoxray.v4_engine import analyze_package
from algoxray.v4_catalog import student_analysis
from algoxray.v4_contracts import parse_stdin
from algoxray.learning_hints import tutor, initialization_candidate
from algoxray.v4_provider import OllamaProvider
SOURCE="""t = int(input())
ans = 1

for _ in range(t):
    s = input().strip()

    if s[1] == '+':
        ans += 1
    else:
        ans -= 1

print(ans)
"""
def main():
    p=argparse.ArgumentParser()
    p.add_argument("--package",type=Path,required=True)
    p.add_argument("--image",required=True)
    p.add_argument("--output",type=Path,required=True)
    args=p.parse_args()
    os.environ["ALGOXRAY_V4_IMAGE"]=args.image
    package=json.loads(args.package.read_text(encoding="utf-8"))
    args.output.mkdir(parents=True,exist_ok=True)
    case=parse_stdin(package["manifest"],"1\n++X\n")
    def analyze(src):
        return student_analysis(package,analyze_package(package,src,case=case,count=1,reduce_calls=0,generator="catalog",capture_example=True,session_seconds=60))
    result=analyze(SOURCE)
    assert result["status"]=="observed_mismatch",result["status"]
    assert result["witness"]["student"]["stdout"].strip()=="2"
    assert result["witness"]["reference"]["stdout"].strip()=="1"
    candidate=initialization_candidate(result,result["witness"]["trace"]["events"])
    assert candidate and candidate["line"]==2 and candidate["proposed"]==0,candidate
    print("Isolated trace confirms initial ans=1, final ans=2; expected 1",flush=True)
    report=tutor(result,OllamaProvider(),analyze)
    (args.output/"report.json").write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf-8")
    print(json.dumps(report,ensure_ascii=True),flush=True)
    assert report["experiments"][0]["status"]=="witness_passed",report
    assert report["learning_hints"][-1]["after"]=="ans = 0"
    assert report["learning_hints"][-1]["line"]==2
    assert report["status"]=="ok" and report["model_review"]["status"]=="source_quote_matched",report
    assert report["model_review"]["source_quote"] in package["manifest"]["statement"]
    print("Verified state correction; original condition unchanged",flush=True)
if __name__=="__main__":main()
