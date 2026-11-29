"""Offline upgrade preflight: verify current-oracle replay of old published tests."""
import argparse,json,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/"backend/src"),str(ROOT/"results/private-deps")]
from algoxray.v4_contracts import digest
from algoxray.v4_preparation import PreparationStore,engine_revision,validate_artifact
from algoxray.v4_preparation_compatibility import revalidate

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-root",type=Path,required=True,help="Existing results directory (not a new catalog)")
    parser.add_argument("--image",required=True)
    args=parser.parse_args()
    packages=args.data_root/"v4-packages"
    store=args.data_root/"v4-preparation"
    index=json.loads((packages/".catalog.json").read_text(encoding="utf-8"))
    results=[]
    for name,entry in index.items():
        if not entry.get("enabled") or not entry.get("prepared_key"):continue
        p=json.loads((packages/(entry["key"]+".json")).read_text(encoding="utf-8"))
        if digest(p)!=entry["key"] or p["manifest"]["id"]!=name:raise ValueError("Catalog package identity mismatch")
        a=PreparationStore(store/"artifacts").load(entry["prepared_key"])
        if a["engine_revision"]==engine_revision():
            validate_artifact(p,a,args.image)
        else:
            revalidate(p,a,args.image,store,progress=lambda n,total:print(name,n,total,flush=True) if n==total or n%5==0 else None)
        results.append({"id":name,"tests":len(a["tests"]),"package":entry["key"],"artifact":entry["prepared_key"],"replay":"verified"})
        print(json.dumps(results[-1]),flush=True)
    if index!=json.loads((packages/".catalog.json").read_text(encoding="utf-8")):
        raise ValueError("Catalog changed during preflight; rerun before switching")
    print(json.dumps({"engine":engine_revision(),"verified":results}),flush=True)
if __name__=="__main__":main()
