"""Recheck fixed 20-problem diagnosis gaps with explicit legal witnesses."""
import json,os,sys,time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/"backend/src"),str(ROOT/"results/private-deps")]
from verify_v3_corpus20 import DATA,oracle
from algoxray.problem_engine_v3 import source_candidate,compile_ir
from algoxray.v4_contracts import parse_stdin,validate_package
from algoxray.v4_draft_review import resolve_semantic_review
from algoxray.v4_catalog import student_analysis
from algoxray.v4_engine import analyze_package
from algoxray.learning_hints import tutor
from algoxray.v4_provider import OllamaProvider
os.environ["ALGOXRAY_V4_IMAGE"]="sha256:92a069b7123eb1a8878e5942cc20a6b0500aef3fde03bc20f6b45e8ff33ea107"
out=ROOT/"results/tutor-recovery-live";out.mkdir(exist_ok=True)
ids=("71A","231A","1A","617A","546A","791A","282A")
for id in ids:
    start=time.monotonic();row={"id":id}
    try:
        d=json.loads((ROOT/"results/intake-regression"/(id+".json")).read_text(encoding="utf-8"))
        draft=compile_ir(d["statement"],source_candidate(d["statement"]),d["intake"]);m=draft["manifest"]
        raw,expected,reference,old,new,_=DATA[id]
        assert oracle(id,raw)==expected
        case=parse_stdin(m,raw)
        controls=[{"case":case,"expected":expected,"origin":"independent_calculation"}]
        pkg=resolve_semantic_review({"manifest":m,"reference":reference,"controls":controls,"intake":d["intake"],"provenance":draft["provenance"],
            "catalog":{"version":1,"url":d["source_url"],"reference_language":"python","reference_origin":"Private regression reference","trust_basis":"development_reference","visualization":"execution"},
            "test_plan":{"version":1,"patterns":{}}})
        validate_package(pkg)
        wrong=reference.replace(old,new,1)
        line=next(i+1 for i,(a,b) in enumerate(zip(reference.splitlines(),wrong.splitlines())) if a!=b)
        def check(src):
            return student_analysis(pkg,analyze_package(pkg,src,case=case,count=1,reduce_calls=0,generator="catalog",capture_example=True,session_seconds=60))
        first=check(wrong);assert first["status"]=="observed_mismatch",first["status"]
        result=tutor(first,OllamaProvider(),check)
        row.update(status=result["status"],fault_line=line,located=any(h.get("line")==line for h in result["learning_hints"]),
            verified=any(h.get("line")==line and h.get("authority")=="witness_verified" for h in result["learning_hints"]),
            experiments=result["experiments"],recovery=result.get("recovery"),hints=result["learning_hints"])
    except Exception as exc:row.update(status="failed",error=type(exc).__name__+": "+str(exc)[:300])
    row["seconds"]=round(time.monotonic()-start,2)
    (out/(id+".json")).write_text(json.dumps(row,ensure_ascii=False,indent=2),encoding="utf-8")
    print(id,row["status"],row.get("located"),row.get("verified"),row.get("error",""),flush=True)
