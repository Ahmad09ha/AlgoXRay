"""Private authored-development pilot for prepared-suite quality and retrieval.

Do not use for an independent study. Existing disclosed development programs
are deliberately reused. All storage is isolated; no production KB is changed.
"""
import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend/src"))
sys.path.insert(0, str(ROOT / "benchmarks/mvp_research"))
from algoxray.v4_contracts import digest
from algoxray.v4_preparation import PreparationLimits, PreparationStore, prepare, replay, validate_artifact
from algoxray.v4_preparation_knowledge import KnowledgeStore
from algoxray.v4_provider import OllamaProvider
from run_catalog_pilot import PROGRAMS


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--image", required=True)
    parser.add_argument("--lanterns-store", required=True, type=Path)
    parser.add_argument("--lanterns-key", required=True)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    out = args.output.resolve()
    out.mkdir(parents=True, exist_ok=False)
    def package(name):
        return json.loads((ROOT / "fixtures/v4_catalog" / (name + ".json")).read_bytes())
    lanterns = package("cf492b")
    existing = PreparationStore(args.lanterns_store).load(args.lanterns_key)
    validate_artifact(lanterns, existing, args.image)
    knowledge = KnowledgeStore(out / "isolated-test-knowledge")
    evidence_id = knowledge.approve(lanterns, existing, image=args.image,
                                  rights_basis="Test-only simulated operator review of original authored development fixture; no training/distribution authorization.",
                                  eligible_development=True, owner_reviewed=True)
    watermelon = package("cf4a")
    context = knowledge.retrieve(watermelon)
    assert evidence_id in {r["evidence_id"] for r in context["reviewed_observations"]}
    limits = PreparationLimits(wall_seconds=240, worker_calls=140, cases=30, mutants=4, model_steps=3, matrix_calls=32)
    started = time.monotonic()
    artifact = prepare(watermelon, limits=limits, image=args.image, provider=OllamaProvider(),
                       knowledge_context=context)
    key = PreparationStore(out / "artifacts").save(artifact)
    report = {"scope": "Disclosed authored development pilot only; not independent or held-out evidence.",
              "preparation": {"artifact": key, "status": artifact["status"], "quality": artifact["quality"],
                              "elapsed_seconds": round(time.monotonic()-started, 2)},
              "trials": []}
    def save():
        (out / "report.json").write_text(json.dumps(report, indent=2, ensure_ascii=True), encoding="utf-8")
    save()
    print(json.dumps({"preparation": report["preparation"]}), flush=True)
    if artifact["status"] != "completed":
        return 1
    assert artifact["quality"]["knowledge_records"] == 1
    assert all(evidence_id in row["knowledge_ids"] for row in artifact["decisions"])
    knowledge.revoke(evidence_id)
    assert not knowledge.retrieve(watermelon)["reviewed_observations"]
    report["withdrawal_verified"] = True
    for p, a in ((watermelon, artifact), (lanterns, existing)):
        name = p["manifest"]["id"]
        correct = next(x for x in PROGRAMS[name] if not x[1])
        defective = next(x for x in PROGRAMS[name] if x[1])
        for program_index, (program, bad, source) in enumerate((correct, defective)):
            for suite in (("core", "extended") if program_index == 0 else ("extended", "core")):
                started = time.monotonic()
                result = replay(p, a, source, suite=suite, image=args.image,
                                limits=PreparationLimits(wall_seconds=150, worker_calls=100))
                row = {"problem": name, "program": program, "authored_defect": bad, "suite": suite,
                       "status": result["status"], "planned": result["planned"], "executed": result["executed"],
                       "worker_calls": len(result["workers"]), "seconds": round(time.monotonic()-started,2),
                       "package_sha256": digest(p), "artifact_sha256": digest(a)}
                report["trials"].append(row)
                save()
                print(json.dumps(row), flush=True)
    report["summary"] = {}
    for arm in ("core", "extended"):
        rows = [r for r in report["trials"] if r["suite"] == arm]
        report["summary"][arm] = {"correct": sum(not r["authored_defect"] for r in rows),
                                 "defective": sum(r["authored_defect"] for r in rows),
                                 "defects_detected": sum(r["authored_defect"] and r["status"] == "observed_mismatch" for r in rows),
                                 "false_alarms": sum(not r["authored_defect"] and r["status"] == "observed_mismatch" for r in rows),
                                 "inconclusive": sum(r["status"] not in ("observed_mismatch", "passed_selected_suite") for r in rows),
                                 "worker_calls": sum(r["worker_calls"] for r in rows),
                                 "seconds": round(sum(r["seconds"] for r in rows), 2)}
    save()
    print(json.dumps(report["summary"]), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
