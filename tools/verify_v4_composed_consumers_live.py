"""Exercise existing preparation consumers on internal composed domains.

This does not use or bypass public package admission. Native source fixtures
are reviewed development inputs, with independently computed outputs.
"""
import argparse,json,random,sys,time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/"backend/src"),str(ROOT/"results/private-deps")]
from verify_v4_composed_grammar_live import SPECS,REFERENCE,independent
from algoxray.v4_domain_grammar import GrammarPlan
from algoxray.v4_contracts import serialize,parse_stdin,equal,complexity,smaller
from algoxray.v4_test_plan import plan,unique_proposals
from algoxray.v4_preparation import _model_candidates
from algoxray.v4_preparation_quality import coverage,finite_coverage
from algoxray.v4_preparation_structured import proposals
from algoxray.v4_guidance import hypothesis_cases,suggestions
from algoxray.v4_provider import OllamaProvider,ProviderError
from algoxray.v4_isolation import execute_stdio
from algoxray.v4_run_report import sha

WRONG={
 "230A":REFERENCE["230A"].replace("s<=x","s<x"),
 "427A":REFERENCE["427A"].replace("elif p:","elif p>1:"),
 "474B":REFERENCE["474B"].replace("bisect_left","bisect_right"),
 "706B":REFERENCE["706B"].replace("bisect_right","bisect_left"),
}
def main():
 p=argparse.ArgumentParser();p.add_argument("--sources",type=Path,required=True);p.add_argument("--image",required=True);p.add_argument("--output",type=Path,required=True);a=p.parse_args()
 a.output.mkdir(parents=True,exist_ok=True);results=[]
 for id,raw_spec in SPECS.items():
  started=time.monotonic();m=GrammarPlan.compile(raw_spec)
  source=json.loads((a.sources/(id+".json")).read_text(encoding="utf-8"))
  controls=[]
  for sample in source["samples"]:
   c=parse_stdin(m,sample["stdin"]);assert independent(id,sample["stdin"]).split()==sample["stdout"].split()
   controls.append({"case":c,"origin":"published","expected":sample["stdout"]})
  pkg={"manifest":m,"controls":controls,"reference":REFERENCE[id],"test_plan":{"version":1,"patterns":{}}}
  pending=list(plan(pkg,2026,5))
  pending.extend({"case":r["case"],"level":"varied","origin":"reference_derived","strategy":r["kind"]} for r in proposals(pkg,2026,max_cases=3))
  pending.extend({"case":c,"level":"varied","origin":"reference_derived","strategy":"hypothesis"} for c in hypothesis_cases(m,2026,3))
  model={"status":"not_run","accepted":0,"rejected":0}
  try:
   provider=OllamaProvider(timeout=70)
   selected,rejected=suggestions(provider,m,WRONG[id],witness={"source_examples":[{"case":c["case"],"expected":c["expected"]} for c in controls[:1]]})
   model={"status":"returned","accepted":len(selected),"rejected":rejected}
   for proposal in selected:
    for c,level,seed in _model_candidates(pkg,{"tool":"targeted_case","case":proposal["case"]},random.Random(2026)):
     pending.append({"case":c,"level":level,"origin":"reference_derived","strategy":"model_targeted"})
  except ProviderError as e:model={"status":"provider_error","detail":str(e),"accepted":0,"rejected":0}
  stats={"proposed":0,"rejected_invalid":0,"duplicate":0};accepted=list(unique_proposals(m,pending,stats))
  assert stats["rejected_invalid"]==0
  assert len(accepted)+stats["duplicate"]==stats["proposed"]
  rows=[row for row,_ in accepted];levels=coverage(m,rows)
  assert levels["minimum"] and levels["maximum"] and levels["published"]
  # Compute independent expected output for every retained test, including
  # structured and model-origin candidates. Execute all in the pinned worker.
  observations=[];witness=None
  for row,key in accepted:
   c=row["case"];raw=serialize(m,c);assert key==sha(raw) and parse_stdin(m,raw)==c
   expected=independent(id,raw)
   r=execute_stdio(REFERENCE[id],raw,image=a.image,seconds=3.0,trace_limit=0)
   assert r["status"]=="ok" and r.get("cleanup_confirmed") is True,(id,row["level"],r.get("status"))
   assert equal({"output":"tokens"},r["stdout"],expected),(id,row["level"])
   observations.append({"sha":key,"strategy":row["strategy"],"level":row["level"],"bytes":len(raw.encode()),"output_bytes":len(r["stdout"].encode())})
   # Find a real witness for a known faulty implementation without
   # increasing the worker budget on every input after one is found.
   if witness is None:
    w=execute_stdio(WRONG[id],raw,image=a.image,seconds=3.0,trace_limit=0)
    assert w["status"]=="ok" and w.get("cleanup_confirmed") is True
    if not equal({"output":"tokens"},w["stdout"],expected):
     witness={"sha":key,"strategy":row["strategy"],"input_bytes":len(raw.encode())}
  result={"id":id,"retained":len(accepted),"stats":stats,"coverage":levels,"model":model,"independent_outputs_matched":len(observations),"wrong_witness":witness,"finite":finite_coverage(m,rows),"seconds":round(time.monotonic()-started,2),"observations":observations}
  results.append(result);print(json.dumps({k:v for k,v in result.items() if k!="observations"}),flush=True)
  (a.output/"report.json").write_text(json.dumps({"scope":"Internal shared consumer benchmark; no full preparation artifacts, public admission, source autoauthoring or Accepted provenance","rows":results},indent=2),encoding="utf-8")
 assert all(r["wrong_witness"] for r in results),"One or more seeded faults lack a retained witness"
if __name__=="__main__":main()
