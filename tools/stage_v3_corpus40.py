"""Stage reviewed development-corpus candidates; never publish or approve."""
import argparse,json,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/"backend/src"),str(ROOT/"results/private-deps")]
from verify_v3_corpus40 import ADDED,INVALID,domain,oracle
from algoxray.codeforces_tags import source_tags
from algoxray.problem_engine_v3 import source_candidate,compile_ir
from algoxray.v4_contracts import parse_stdin,serialize,generate,smaller,validate_package
from algoxray.v4_test_plan import construct

def main():
 p=argparse.ArgumentParser();p.add_argument("--sources",type=Path,required=True);p.add_argument("--destination",type=Path,required=True);p.add_argument("--reports",type=Path,nargs="+",required=True);p.add_argument("--corpus",choices=("first","second"),default="second");a=p.parse_args()
 global ADDED,INVALID,domain,oracle
 if a.corpus=="first":
  from verify_v3_corpus20 import DATA as ADDED, INVALID, domain, oracle
 a.destination.mkdir(parents=True,exist_ok=True)
 rows={}
 for report in a.reports:
  if report.is_file():
   for row in json.loads(report.read_text(encoding="utf-8"))["rows"]:rows[row["id"]]=row
 results=[]
 for id,info in sorted(rows.items()):
  if info["status"]!="smoke_passed":
   results.append({"id":id,"status":"blocked","reason":info.get("error",info["status"])});continue
  try:
   d=json.loads((a.sources/(id+".json")).read_text(encoding="utf-8"))
   ir=source_candidate(d["statement"]);assert ir
   draft=compile_ir(d["statement"],ir,d["intake"]);assert draft["compiler"]["status"]=="draft_validated"
   assert not draft["constraint_review"]["uncited_attributes"]
   m=draft["manifest"];m["id"]="cf"+id.lower();m["title"]=id+" - "+d["statement"].splitlines()[0].removeprefix("A. ").strip()
   raw,expected,ref,old,new,shape=ADDED[id]
   assert [(f["min"],f["max"]) if f["kind"]=="int" else (f["kind"],f["min"],f["max"]) for f in m["fields"]]==shape
   assert m["output"]=="tokens"
   for c in [*generate(m,2026,35),*[construct(m,17,l) for l in ("minimum","maximum","near_limits","middle","varied")],*smaller(m,parse_stdin(m,raw))]:
    assert domain(id,serialize(m,c))
   for invalid in INVALID[id]:
    try:parse_stdin(m,invalid)
    except ValueError:pass
    else:raise ValueError("Accepted illegal input")
   controls=[];seen=set()
   for stdin,stdout,origin in [(raw,expected,"independent_calculation")]+[(s["stdin"],s["stdout"],"published") for s in d["intake"]["samples"]]:
    c=parse_stdin(m,stdin);identity=serialize(m,c)
    assert oracle(id,identity).split()==stdout.split()
    if identity not in seen:controls.append({"case":c,"expected":stdout.strip(),"origin":origin});seen.add(identity)
   for level in ("minimum","maximum"):
    if len(controls)>=2:break
    c=construct(m,17,level);stdin=serialize(m,c)
    if stdin not in seen:controls.append({"case":c,"expected":oracle(id,stdin),"origin":"independent_calculation"});seen.add(stdin)
   meta={"version":1,"url":d["source_url"],"reference_language":"python","reference_origin":"Development reference authored for source regression, checked against original examples and separate calculation; not an accepted submission","trust_basis":"development_reference","visualization":"execution"}
   meta["tags"]=source_tags(d["source_url"],d.get("tags",[]))
   if not meta["tags"]:raise ValueError("Source tags missing; review before staging")
   pkg={"manifest":m,"reference":ref,"controls":controls,"intake":d["intake"],"provenance":draft["provenance"],"catalog":meta,"test_plan":{"version":1,"patterns":{}}}
   validate_package(pkg,allow_pending_review=True)
   path=a.destination/(id+".json")
   if path.exists() and json.loads(path.read_text(encoding="utf-8"))!=pkg:raise ValueError("Existing candidate differs; refuse overwrite")
   path.write_text(json.dumps(pkg,ensure_ascii=False,indent=2),encoding="utf-8")
   results.append({"id":id,"status":"draft_staged_not_published","controls":len(controls),"smoke_tests":info["preparation"]["tests"]})
  except Exception as e:results.append({"id":id,"status":"blocked","reason":str(e)[:250]})
 (a.destination/("first-corpus-stage-report.json" if a.corpus=="first" else "corpus40-stage-report.json")).write_text(json.dumps(results,indent=2),encoding="utf-8")
 print(json.dumps(results),flush=True)
if __name__=="__main__":main()
