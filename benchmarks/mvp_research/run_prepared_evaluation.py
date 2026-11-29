"""B5 paired core/extended evaluation on frozen, reviewed artifacts.

Use the existing catalog freeze protocol. Artifacts are included in the
bundle before freezing. No model call, training, KB access, or reference
execution occurs in this runner. A held-out reviewer must attest to exposure
and provenance; passing the mechanical checks is not independent review.
"""
import argparse
from collections import Counter
import json
from pathlib import Path
import time

from algoxray.v4_contracts import digest
from algoxray.v4_preparation import PreparationLimits, replay, validate_artifact
from algoxray.v4_run_report import sha
from run_catalog_evaluation import load_freeze, load_bundle, freeze, verify_bytes, ensure_engine, required_text, write_row


def artifact_sets(config, problems, root):
    sets = {}
    for task, package, programs in problems:
        if config["split"] == "heldout":
            required_text(task, "preparation_exposure_record")
        entries = task.get("prepared_artifacts")
        if not isinstance(entries, list) or len(entries) != len(config["budget"]["seeds"]):
            raise ValueError("Supply one prepared artifact per frozen seed")
        by_seed = {}
        for entry in entries:
            artifact = json.loads(verify_bytes(root, entry, "file", "sha256"))
            validate_artifact(package, artifact, config["worker_image"])
            if digest(artifact) != entry.get("artifact_sha256"):
                raise ValueError("Prepared artifact canonical fingerprint changed")
            seed = artifact["seed"]
            if seed in by_seed or seed not in config["budget"]["seeds"]:
                raise ValueError("Duplicate or unfrozen artifact seed")
            if config["split"] == "heldout" and artifact.get("knowledge_context", {}).get("reviewed_observations"):
                raise ValueError("Held-out B5 requires no retrieved development observations")
            by_seed[seed] = artifact
        if set(by_seed) != set(config["budget"]["seeds"]):
            raise ValueError("Prepared seeds do not match the frozen budget")
        sets[package["manifest"]["id"]] = by_seed
    return sets


def summarize(rows):
    result = {}
    for arm in ("core", "extended"):
        selected = [r for r in rows if r["arm"] == arm]
        result[arm] = {"runs": len(selected), "correct": sum(r["label"] == "correct" for r in selected),
                       "defective": sum(r["label"] == "defective" for r in selected),
                       "detected": sum(r["label"] == "defective" and r["status"] == "observed_mismatch" for r in selected),
                       "false_alarms": sum(r["label"] == "correct" and r["status"] == "observed_mismatch" for r in selected),
                       "inconclusive": sum(r["status"] not in ("observed_mismatch", "passed_selected_suite") for r in selected),
                       "workers": sum(r["worker_calls"] for r in selected),
                       "wall_ms": round(sum(r["wall_ms"] for r in selected), 3)}
    pairs = {}
    for row in rows:
        identity = (row["problem"], row["program"], row["seed"])
        pairs.setdefault(identity, {})[row["arm"]] = row
    paired = Counter()
    for pair in pairs.values():
        if set(pair) != {"core", "extended"}:
            paired["missing_arm"] += 1
            continue
        core, ext = pair["core"], pair["extended"]
        if core["label"] == "defective":
            if ext["status"] == "observed_mismatch":
                paired["extended_detected"] += 1
                if core["status"] != "observed_mismatch":
                    paired["not_detected_by_core"] += 1
                    if core["status"] != "passed_selected_suite":
                        paired["core_inconclusive"] += 1
            if core["status"] == "observed_mismatch" and ext["status"] != "observed_mismatch":
                paired["core_only_detected"] += 1
    result["paired"] = dict(paired)
    return result


def run(freeze_path, fingerprint, output):
    frozen, problems = load_freeze(freeze_path, fingerprint)
    config = frozen["config"]
    artifacts = artifact_sets(config, problems, freeze_path.resolve().parent)
    budget = config["budget"]
    limits = PreparationLimits(wall_seconds=budget["session_seconds"], worker_calls=budget["worker_calls"],
                               worker_seconds=budget["execution_seconds"])
    rows = []
    with output.open("x", encoding="utf-8") as stream:
        write_row(stream, {"kind": "protocol", "experiment": "B5", "freeze_sha256": fingerprint,
                           "split": config["split"], "engine_commit": config["engine_commit"],
                           "worker_image": config["worker_image"], "budget": budget,
                           "scope": "Fixed prepared artifact; finite suite evidence only."})
        for task, package, programs in problems:
            problem = package["manifest"]["id"]
            for entry, source in programs:
                for seed in budget["seeds"]:
                    artifact = artifacts[problem][seed]
                    arms = ("core", "extended") if (len(rows) // 2) % 2 == 0 else ("extended", "core")
                    for arm in arms:
                        started = time.monotonic()
                        result = replay(package, artifact, source, suite=arm, limits=limits, image=config["worker_image"])
                        row = {"kind": "trial", "problem": problem, "family": task["family"],
                               "program": entry["id"], "label": entry["label"], "seed": seed, "arm": arm,
                               "status": result["status"], "stop_reason": result["stop_reason"],
                               "planned": result["planned"], "executed": result["executed"],
                               "source_sha256": sha(source), "artifact_sha256": digest(artifact),
                               "worker_calls": len(result["workers"]), "wall_ms": round((time.monotonic()-started)*1000, 3),
                               "outcomes": result["results"]}
                        rows.append(row)
                        write_row(stream, row)
        summary = summarize(rows)
        write_row(stream, {"kind": "summary", **summary})
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    lock = commands.add_parser("freeze")
    lock.add_argument("config", type=Path)
    lock.add_argument("--out", required=True, type=Path)
    evaluate = commands.add_parser("run")
    evaluate.add_argument("freeze", type=Path)
    evaluate.add_argument("--sha256", required=True)
    evaluate.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    if args.command == "freeze":
        config = json.loads(args.config.read_bytes())
        root = args.config.resolve().parent
        ensure_engine(config["engine_commit"])
        artifact_sets(config, load_bundle(config, root), root)
        print(freeze(args.config, args.out))
    else:
        print(json.dumps(run(args.freeze, args.sha256, args.out), ensure_ascii=True))


if __name__ == "__main__":
    main()
