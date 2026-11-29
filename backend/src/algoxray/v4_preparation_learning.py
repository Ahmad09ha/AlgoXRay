"""Explicit, private export of reviewed development preparation evidence.

This module does not read student submissions or create training/evaluation splits.
A development-only rights declaration is required, and candidates never become facts.
"""
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from .v4_contracts import digest
from .v4_preparation import validate_artifact


def development_records(package, artifact, *, image, rights_basis, eligible_development=False):
    if eligible_development is not True or type(rights_basis) is not str or not 12 <= len(rights_basis.strip()) <= 1000:
        raise ValueError("Explicit development-only eligibility and source rights basis required")
    validate_artifact(package, artifact, image)
    revision = digest(artifact)
    provenance = {"package_sha256": digest(package), "artifact_sha256": revision,
                  "problem_group": package["manifest"]["id"], "split": "development_only",
                  "reference_origin": package["catalog"]["reference_origin"],
                  "rights_basis": rights_basis.strip(), "training_approved": False,
                  "source_type": "synthetic_development"}
    rows = {r["id"]: r for r in artifact["tests"]}
    bugs = []
    for mutant in artifact["mutants"]:
        if mutant["status"] != "KILLED_WRONG_ANSWER":
            continue
        evidence = next((o for o in artifact["observations"] if o["mutant_id"] == mutant["id"]
                         and o["test_id"] == mutant["witness"] and o.get("reproduced") is True), None)
        if evidence is None:
            raise ValueError("Confirmed synthetic defect lacks witness")
        row = rows[mutant["witness"]]
        bugs.append({**provenance, "record_type": "verified_synthetic_wrong_answer",
                     "reference_code": package["reference"], "mutant_code": mutant["source"],
                     "mutant_id": mutant["id"], "edit_line": mutant["line"],
                     "label_scope": "known intervention, not proof of unique root cause",
                     "change": mutant["change"], "mutation_family": mutant.get("family", "legacy_unknown"), "test_id": row["id"], "stdin": row["stdin"],
                     "expected": row["expected"], "actual": evidence["actual"],
                     "reproduced": True})
    knowledge = [{**provenance, "record_type": "observed_test_strategy",
                  "test_id": row["id"], "strategy": row["strategy"], "level": row["level"],
                  "case": row["case"], "reference_repetitions": row["reference_repetitions"],
                  "scope": "observed on this reviewed reference and input"}
                 for row in artifact["tests"]]
    knowledge.extend({**provenance, "record_type": "reviewed_relation_observation" if relation["authority"] == "owner_reviewed_logic_contract" else "unreviewed_relation_candidate",
                      "relation": relation, "retrieval_approved": False}
                     for relation in artifact.get("relations", []))
    actions = []
    for record in artifact["decisions"]:
        if "status" not in record:
            continue
        actions.append({**provenance, "record_type": "tool_action_observation",
                        "step": record["step"], "model": artifact["model"],
                        "tool_versions": artifact.get("tool_versions", {}),
                        "before": {"tests": record["before_tests"], "killed": record["before_killed"],
                                   "available_targets": record["available_targets"],
                                   "available_tools": record.get("available_tools", [])},
                        "decision": record.get("decision"), "status": record["status"],
                        "observed_outcomes": record.get("outcomes", []),
                        "new_tests": record.get("new_tests", 0), "new_kills": record.get("new_kills", 0),
                        "elapsed_ms": record.get("elapsed_ms"),
                        "detail": record.get("detail")})
    return {"logic_bugs": bugs, "knowledge_observations": knowledge, "tool_actions": actions,
            "manifest": {**provenance, "record_counts": {"logic_bugs": len(bugs),
                "knowledge_observations": len(knowledge), "tool_actions": len(actions)},
                "scope": "Private development records. No student code, hidden evaluation, or automatic training approval."}}


def export_records(directory, records):
    target = Path(directory)
    if target.exists():
        raise ValueError("Export destination already exists; preserve previous exports")
    target.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=target.parent) as directory:
        stage = Path(directory) / "export"
        stage.mkdir()
        for name in ("logic_bugs", "knowledge_observations", "tool_actions"):
            with (stage / (name + ".jsonl")).open("w", encoding="utf-8", newline="\n") as stream:
                for row in records[name]:
                    stream.write(json.dumps(row, ensure_ascii=True, allow_nan=False) + "\n")
        (stage / "manifest.json").write_text(json.dumps(records["manifest"], indent=2, ensure_ascii=True), encoding="utf-8")
        stage.rename(target)
    return records["manifest"]
