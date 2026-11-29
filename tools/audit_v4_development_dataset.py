"""Audit a private authored development dataset without executing its programs.

The index verifies content integrity, provenance, group identity and reproducible
artifact links. It deliberately grants neither retrieval nor training approval.
"""
import argparse
from collections import Counter, defaultdict
from hashlib import sha256
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"backend/src"))
sys.path.insert(0,str(ROOT/"benchmarks/mvp_research"))
from deep_development_cases import cases
from run_catalog_evaluation import program_identity
from algoxray.v4_contracts import digest, parse_stdin, serialize
from algoxray.v4_preparation import PreparationStore, validate_artifact
from algoxray.v4_preparation_learning import development_records
from algoxray.v4_checker import judge_output
from algoxray.v4_run_report import sha

STREAMS=("authored_defects","synthetic_defects","knowledge_observations","tool_actions")

def file_hash(path):
    return sha256(path.read_bytes()).hexdigest()

def rows(path):
    with path.open(encoding="utf-8") as stream:
        for line in stream:
            if len(line.encode("utf-8"))>300000:
                raise ValueError("Dataset record exceeds audit budget")
            row=json.loads(line)
            key=row.pop("record_id")
            if digest(row)!=key:
                raise ValueError("Dataset record fingerprint changed")
            yield key,row

def audit(root, *, require_complete=True):
    root=root.resolve()
    manifest=json.loads((root/"manifest.json").read_bytes())
    if manifest.get("split")!="development_only" or manifest.get("training_approved") is not False:
        raise ValueError("Dataset eligibility changed")
    if require_complete and manifest.get("status")!="completed":
        raise ValueError("Dataset build is incomplete")
    tasks={t["package"]["manifest"]["id"]:t for t in cases()}
    families=manifest["families"]
    if set(families)-set(tasks):raise ValueError("Unknown problem in dataset")
    image=manifest["worker_image"]
    counts={};file_hashes={"manifest.json":file_hash(root/"manifest.json")}
    group_counts=defaultdict(Counter)
    seen=set();duplicate_pairs=defaultdict(list)
    expected_authored=set();expected_exports={s:set() for s in STREAMS[1:]}
    for identity,info in families.items():
        task=tasks[identity];p=task["package"]
        if info["family"]!=task["family"] or info["package_sha256"]!=digest(p):
            raise ValueError("Dataset problem provenance changed")
        if info["status"]!="verified":continue
        verification=root/(identity+"-verification.json")
        evidence=json.loads(verification.read_bytes())
        file_hashes[verification.name]=file_hash(verification)
        authored={r["id"]:r for r in task["programs"] if r["label"]=="defective"}
        if len(evidence["records"])!=len(authored) or len(evidence["workers"])!=info["verification_workers"]:
            raise ValueError("Verification record count mismatch")
        for row in evidence["records"]:
            defect=authored[row["program_id"]]
            stdin=serialize(p["manifest"],defect["witness"])
            if (row["defective_code"]!=defect["source"] or row["reference_code"]!=p["reference"] or row["stdin"]!=stdin or row["expected"]!=defect["expected"] or
                    row["case"]!=defect["witness"] or row["input_sha256"]!=sha(stdin) or row["fault_label"]!=defect["fault_label"] or
                    row["problem_group"]!=task["family"] or row["problem_id"]!=identity or row["package_sha256"]!=digest(p) or row["worker_image"]!=image or
                    row["engine_revision"]!=manifest["engine_revision"] or row["reproduced"] is not True or row["alternative_agreed"] is not True or row["oracle_repetitions"]!=2 or
                    judge_output(p,row["case"],row["actual"],row["expected"])["status"]!="rejected"):
                raise ValueError("Authored defect evidence mismatch")
            matching=[w for w in evidence["workers"] if w["source_sha256"]==sha(defect["source"]) and w["input_sha256"]==sha(stdin) and
                      w["status"]=="ok" and w["image_id"]==image and w["cleanup_confirmed"] is True and w["output_sha256"]==sha(row["actual"])]
            if len(matching)<2:raise ValueError("Missing reproduced worker evidence")
            for source in (p["reference"],p["reference_alt"]):
                matching_ref=[w for w in evidence["workers"] if w["source_sha256"]==sha(source) and w["input_sha256"]==sha(stdin) and
                      w["status"]=="ok" and w["image_id"]==image and w["cleanup_confirmed"] is True]
                if len(matching_ref)<2:raise ValueError("Missing independent oracle evidence")
            expected_authored.add(digest(row))
        prep=info.get("preparation",{})
        if prep.get("status")=="completed":
            artifact=PreparationStore(root/"artifacts").load(prep["artifact_sha256"])
            validate_artifact(p,artifact,image)
            file_hashes["artifacts/"+prep["artifact_sha256"]+".json"]=file_hash(root/"artifacts"/(prep["artifact_sha256"]+".json"))
            records=development_records(p,artifact,image=image,rights_basis=task["rights_basis"],eligible_development=True)
            for target,source in (("synthetic_defects","logic_bugs"),("knowledge_observations","knowledge_observations"),("tool_actions","tool_actions")):
                for record in records[source]:
                    expected_exports[target].add(digest({**record,"problem_id":identity,"problem_group":task["family"]}))
    for stream in STREAMS:
        path=root/(stream+".jsonl")
        file_hashes[path.name]=file_hash(path)
        ids=set()
        for key,row in rows(path):
            if key in seen:raise ValueError("Duplicate record fingerprint")
            seen.add(key);ids.add(key)
            task=tasks.get(row.get("problem_id"))
            if (task is None or row.get("problem_group")!=task["family"] or row.get("package_sha256")!=digest(task["package"])
                    or row.get("split")!="development_only" or row.get("training_approved") is not False or row.get("rights_basis")!=task["rights_basis"]):
                raise ValueError("Record provenance or eligibility mismatch")
            if stream in ("authored_defects","synthetic_defects"):
                source=row.get("defective_code",row.get("mutant_code"))
                if not isinstance(source,str) or row.get("reproduced") is not True:
                    raise ValueError("Missing verified defect")
                # Same code pair in one family is reported even when it has
                # multiple witnesses. It must not inflate unique defect counts.
                duplicate_pairs[(task["family"],program_identity(row["reference_code"]),program_identity(source))].append(key)
            group_counts[task["family"]][stream]+=1
        expected=expected_authored if stream=="authored_defects" else expected_exports[stream]
        if ids!=expected or len(ids)!=manifest["records"][stream]:
            raise ValueError("Dataset stream differs from verified source evidence: "+stream)
        counts[stream]=len(ids)
    return {"format":1,"status":"audited","scope":"Disclosed development only; mechanical validation not a legal or independent review",
            "training_approved":False,"retrieval_approved":False,"split":"development_only",
            "counts":counts,"groups":{name:dict(counts) for name,counts in sorted(group_counts.items())},
            "unique_defect_code_pairs":len(duplicate_pairs),
            "duplicate_defect_code_pairs":[{"problem_group":k[0],"record_ids":v} for k,v in duplicate_pairs.items() if len(v)>1],
            "files_sha256":file_hashes,
            "required_before_training":["independent rights and privacy review","group-aware train/validation partition","independent holdout outside disclosed development families"]}

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dataset",type=Path)
    parser.add_argument("--out",required=True,type=Path)
    parser.add_argument("--allow-partial",action="store_true")
    args=parser.parse_args()
    result=audit(args.dataset,require_complete=not args.allow_partial)
    with args.out.open("x",encoding="utf-8") as stream:
        json.dump(result,stream,ensure_ascii=True,indent=2,allow_nan=False)
        stream.write("\n")
    print(json.dumps({k:result[k] for k in ("status","counts","unique_defect_code_pairs","training_approved")},ensure_ascii=True))

if __name__=="__main__":main()
