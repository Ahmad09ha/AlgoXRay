"""Private composed package lifecycle using real source fixtures, Qwen and Docker.

No public authoring, owner approval, Accepted provenance, or publication.
"""
import argparse,json,sys,time,copy
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/"backend/src"),str(ROOT/"results/private-deps")]
from verify_v4_composed_grammar_live import SPECS,REFERENCE,independent
from verify_v4_composed_consumers_live import WRONG
from algoxray.v4_composed_package import SCOPE,ComposedPackageStore,validate_composed_package
from algoxray.v4_domain_grammar import GrammarPlan
from algoxray.v4_contracts import equal,validate_package,digest
from algoxray.v4_preparation import (PreparationLimits,PreparationStore,prepare_composed,validate_composed_artifact,replay_composed)
from algoxray.v4_provider import OllamaProvider

def package_for(id,source):
 plan=GrammarPlan.compile(SPECS[id]);manifest={"schema_version":3,"id":"dev_cf"+id.lower(),
    "title":"Private source fixture "+id,"statement":source["statement"],"output":"tokens","grammar":SPECS[id]}
 controls=[]
 for sample in source["intake"]["samples"]:
  case=plan.parse(sample["stdin"]);expected=independent(id,sample["stdin"])
  assert equal(manifest,expected,sample["stdout"])
  if not any(c["case"]==case for c in controls):
   controls.append({"case":case,"expected":sample["stdout"],"origin":"published"})
 if len(controls)<2:
  for level in ("minimum","middle","varied"):
   c=plan.construct(2026,level)
   if any(x["case"]==c for x in controls):continue
   controls.append({"case":c,"expected":independent(id,plan.serialize(c)),"origin":"independent_calculation"})
   if len(controls)>=2:break
 p={"scope":SCOPE,"manifest":manifest,"reference":REFERENCE[id],"controls":controls,
     "intake":source["intake"],"test_plan":{"version":1,"patterns":{}}}
 validate_composed_package(p)
 return p

def main():
 p=argparse.ArgumentParser();p.add_argument("--sources",type=Path,required=True);p.add_argument("--image",required=True);p.add_argument("--output",type=Path,required=True);p.add_argument("--only",nargs="+",choices=list(SPECS));a=p.parse_args()
 a.output.mkdir(parents=True,exist_ok=True);packages=ComposedPackageStore(a.output/"packages");artifacts=PreparationStore(a.output/"artifacts")
 rows=[]
 for id in a.only or SPECS:
  t=time.monotonic();source=json.loads((a.sources/(id+".json")).read_text(encoding="utf-8"))
  p=package_for(id,source);key=packages.save(p);p=packages.load(key)
  try:validate_package(p)
  except ValueError:pass
  else:raise AssertionError("Private native package admitted to public store")
  limits=PreparationLimits(wall_seconds=240,worker_calls=100,cases=12,mutants=2,model_steps=3,worker_seconds=3,matrix_calls=30)
  checkpoint_path=a.output/(id+"-checkpoint.json")
  def checkpoint(value):
   # Keep the latest real checkpoint; do not rewrite original package.
   temp=checkpoint_path.with_suffix(".tmp")
   temp.write_text(json.dumps(value,ensure_ascii=True,allow_nan=False),encoding="utf-8");temp.replace(checkpoint_path)
  artifact=prepare_composed(p,limits=limits,provider=OllamaProvider(timeout=70),image=a.image,checkpoint=checkpoint)
  ak=artifacts.save(artifact);artifact=artifacts.load(ak)
  validate_composed_artifact(p,artifact,a.image,allow_partial=True)
  assert artifact["development_only"] and artifact["tests"]
  assert not artifact["relations"]
  for row in artifact["tests"]:
   assert equal(p["manifest"],row["expected"],independent(id,row["stdin"])),(id,row["level"])
   assert row["reference_repetitions"]==2
  result={"id":id,"status":artifact["status"],"stop_reason":artifact["stop_reason"],"package":key,"artifact":ak,
    "tests":len(artifact["tests"]),"coverage":artifact["quality"]["coverage_levels"],
    "model_successes":artifact["quality"]["model_successes"],"model_errors":artifact["quality"]["model_errors"],
    "confirmed_mutants":artifact["quality"]["confirmed_wrong_answer_mutants"],"workers":len(artifact["workers"]),
    "independent_outputs_matched":len(artifact["tests"]),"correct_replay":None,"wrong_replay":None}
  if artifact["status"]=="completed":
   validate_composed_artifact(p,artifact,a.image)
   replay_limits=PreparationLimits(wall_seconds=120,worker_calls=50,worker_seconds=3)
   good=replay_composed(p,artifact,REFERENCE[id],suite="extended",limits=replay_limits,image=a.image)
   bad=replay_composed(p,artifact,WRONG[id],suite="extended",limits=replay_limits,image=a.image)
   result.update(correct_replay=good["status"],wrong_replay=bad["status"])
   (a.output/(id+"-replays.json")).write_text(json.dumps({"correct":good,"wrong":bad},indent=2),encoding="utf-8")
  result["seconds"]=round(time.monotonic()-t,2);rows.append(result)
  print(json.dumps(result),flush=True)
  (a.output/"report.json").write_text(json.dumps({"scope":"Private real composed package lifecycle; no public preparation/authoring or Accepted claim","rows":rows},indent=2),encoding="utf-8")
if __name__=="__main__":main()
