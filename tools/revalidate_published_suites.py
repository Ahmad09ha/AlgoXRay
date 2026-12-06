"""Offline upgrade preflight: verify current-oracle replay of old published tests.

Uses the same package and preparation stores as the server (algoxray.paths), so
the certificates it writes are the ones the server reads when it replays a suite
prepared by an older engine. Without --data-root it uses ALGOXRAY_DATA_ROOT, or
results/ in this checkout.
"""
import argparse,json,os,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/"backend/src"),str(ROOT/"results/private-deps")]
from algoxray.v4_contracts import digest
from algoxray.v4_preparation import PreparationStore,engine_revision,validate_artifact
from algoxray.v4_preparation_compatibility import revalidate

def stores(data_root=None):
    """(packages, preparation) exactly as the server resolves them."""
    if data_root is not None:os.environ["ALGOXRAY_DATA_ROOT"]=str(data_root)
    from algoxray.paths import package_store,preparation_store
    return package_store(),preparation_store()

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-root",type=Path,help="Existing results directory (not a new catalog)")
    parser.add_argument("--image",help="Pinned worker image ID (default: the configured local worker)")
    args=parser.parse_args()
    packages,store=stores(args.data_root)
    catalog=packages/".catalog.json"
    if not catalog.is_file():
        print(json.dumps({"engine":engine_revision(),"verified":[],"note":"no published catalog at "+str(packages)}),flush=True)
        return
    if args.image:image=args.image
    else:
        from algoxray.v4_isolation import configured_image
        image=configured_image()
    if not (store/"artifacts").is_dir():
        raise SystemExit("Preparation store not found: "+str(store)+" (published suites cannot be replayed)")
    index=json.loads(catalog.read_text(encoding="utf-8"))
    results=[]
    for name,entry in index.items():
        if not entry.get("enabled") or not entry.get("prepared_key"):continue
        p=json.loads((packages/(entry["key"]+".json")).read_text(encoding="utf-8"))
        if digest(p)!=entry["key"] or p["manifest"]["id"]!=name:raise ValueError("Catalog package identity mismatch")
        a=PreparationStore(store/"artifacts").load(entry["prepared_key"])
        if a["engine_revision"]==engine_revision():
            validate_artifact(p,a,image)
        else:
            revalidate(p,a,image,store,progress=lambda n,total:print(name,n,total,flush=True) if n==total or n%5==0 else None,
                       log=lambda event,name=name:print(json.dumps({"id":name,**event}),flush=True))
        results.append({"id":name,"tests":len(a["tests"]),"package":entry["key"],"artifact":entry["prepared_key"],"replay":"verified"})
        print(json.dumps(results[-1]),flush=True)
    if index!=json.loads(catalog.read_text(encoding="utf-8")):
        raise ValueError("Catalog changed during preflight; rerun before switching")
    print(json.dumps({"engine":engine_revision(),"verified":results}),flush=True)
if __name__=="__main__":main()
