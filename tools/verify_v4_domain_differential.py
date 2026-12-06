"""Read-only differential snapshot of existing supported domain journeys."""
import argparse,json,sys,time,itertools
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/"backend/src"),str(ROOT/"results/private-deps")]
from algoxray.v4_contracts import validate_manifest,generate,serialize,parse_stdin,digest,smaller
from algoxray.v4_test_plan import construct

def main():
 p=argparse.ArgumentParser();p.add_argument("--data",type=Path,required=True);p.add_argument("--sources",type=Path,required=True);p.add_argument("--output",type=Path,required=True);p.add_argument("--compare",type=Path);a=p.parse_args()
 domains={}
 for d in sorted((a.data/"pilot-candidates").glob("*[AB].json")):
  q=json.loads(d.read_text(encoding="utf-8"))
  if "manifest" in q:domains["staged:"+d.stem]=(q["manifest"],q.get("test_plan",{}).get("patterns",{}))
 for d in sorted((a.data/"v4-packages").glob("*.json")):
  if d.name.startswith("."):continue
  q=json.loads(d.read_text(encoding="utf-8"))
  if "manifest" in q:domains["stored:"+d.stem]=(q["manifest"],q.get("test_plan",{}).get("patterns",{}))
 # R6: the three large source drafts were compiled from source templates that are
 # removed; their manifests are frozen (tools/differential_large_manifests.json, made
 # with the last template code) so this snapshot still checks the generator alone.
 # --sources is kept for command-line compatibility and is no longer read.
 for key,m in sorted(json.loads((ROOT/"tools"/"differential_large_manifests.json").read_text(encoding="utf-8")).items()):
  domains[key]=(m,{})
 rows={}
 def record(m,c):
  raw=serialize(m,c);assert parse_stdin(m,raw)==c
  return {"case":digest(c),"stdin":digest(raw),"bytes":len(raw.encode())}
 for key,(m,patterns) in domains.items():
  validate_manifest(m);t=time.monotonic()
  out={"manifest":digest(m),"generated":[],"levels":{}}
  for c in generate(m,2026,3):out["generated"].append(record(m,c))
  for level in ("minimum","maximum","near_limits","middle","varied"):
   c=construct(m,17,level,patterns);out["levels"][level]=record(m,c)
  # Compare bounded shrink prefixes on small input shapes; full large
  # reduction tests are separate to avoid large copies in the snapshot.
  if out["levels"]["maximum"]["bytes"]<16384:
   c=construct(m,17,"maximum")
   out["shrink"]=[record(m,x) for x in itertools.islice(smaller(m,c),4)]
  rows[key]=out;print(key,round(time.monotonic()-t,2),flush=True)
 a.output.write_text(json.dumps(rows,sort_keys=True,indent=2),encoding="utf-8")
 if a.compare:
  previous=json.loads(a.compare.read_text(encoding="utf-8"))
  assert previous.keys()==rows.keys(),(set(previous)-set(rows),set(rows)-set(previous))
  mismatch=[key for key in rows if rows[key]!=previous[key]]
  assert not mismatch,mismatch
 print("Differential domains:",len(rows),"cases:",sum(len(x["generated"])+len(x["levels"])+len(x.get("shrink",[])) for x in rows.values()),flush=True)
if __name__=="__main__":main()
