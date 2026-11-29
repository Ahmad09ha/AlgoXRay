"""Freeze and run paired B0–B5 preparation comparisons on private bundles."""
import argparse
from collections import Counter
from dataclasses import asdict
from functools import partial
import json
import os
from pathlib import Path
import re
from statistics import median, quantiles
import time

from algoxray.paths import ROOT
from algoxray.v4_contracts import digest
from algoxray.v4_isolation import configured_image, execute_stdio
from algoxray.v4_preparation import PreparationLimits, PreparationStore, prepare
from algoxray.v4_preparation_symbolic import supports as supports_solver
from algoxray.v4_provider import DEFAULT_LOCAL_MODEL, OllamaProvider, model_inventory
from algoxray.v4_run_report import sha

from run_catalog_evaluation import (
    ensure_engine, fingerprint, freeze, load_bundle, load_freeze, required_text, revision, trial, write_row,
)

POLICIES = {
    "B1": "fixed",
    "B2": "model",
    "B3": "without_mutation_feedback",
    "B4_relations": "without_relations",
    "B4_solver": "without_solver",
}
ARMS = ("B0", *POLICIES, "B5_core")
COMPLETE = ("no_witness_found", "observed_mismatch")


def preparation_config(config):
    data = config["preparation"]
    if set(data) != {"limits", "model", "model_digest", "arms"} or data["arms"] != list(ARMS):
        raise ValueError("Invalid or incomplete preparation comparison")
    if data["model"] not in (DEFAULT_LOCAL_MODEL, "qwen2.5-coder:3b"):
        raise ValueError("Use a supported local model")
    if not re.fullmatch(r"[a-f0-9]{64}", data["model_digest"]):
        raise ValueError("Pin the local model digest")
    limits = PreparationLimits(**data["limits"]).validate()
    if dict(data["limits"]) != asdict(limits) or limits.worker_seconds != config["budget"]["execution_seconds"]:
        raise ValueError("Pin every preparation limit and the same execution timeout")
    return data, limits


def verify_model(data):
    if not any(item["name"] == data["model"] and item.get("digest") == data["model_digest"]
               for item in model_inventory()):
        raise ValueError("Frozen local Ollama model is unavailable or has changed")


def supports_relations(package):
    manifest = package["manifest"]
    return bool(package.get("logic_contract", {}).get("relations")) or (
        "repeat" not in manifest and "checker" not in package
        and any(f["kind"] == "ints" and not f.get("sorted") for f in manifest["fields"])
    )


def verify_exposure(config, problems):
    if config["split"] == "heldout":
        for task, _, _ in problems:
            required_text(task, "preparation_exposure_record")


def write_development_config(destination, image, families, *, model, steps):
    from deep_development_cases import cases

    selected = [task for task in cases() if task["family"] in families]
    if {task["family"] for task in selected} != set(families) or not selected:
        raise ValueError("Select one or more disclosed development families")
    models = [item["digest"] for item in model_inventory() if item["name"] == model]
    if not models:
        raise ValueError("Selected local model unavailable")
    limits = PreparationLimits(worker_calls=128, cases=32, mutants=3, model_steps=steps, matrix_calls=16).validate()
    config = {
        "schema_version": 1, "experiment_id": "disclosed-deep-preparation-pilot", "split": "development",
        "engine_commit": revision(), "worker_image": image,
        "budget": {"generated_proposals": 8, "shrink_probes": 0, "worker_calls": 60,
                   "session_seconds": 240, "execution_seconds": limits.worker_seconds, "seeds": [2026]},
        "preparation": {"limits": asdict(limits), "model": model, "model_digest": models[0], "arms": list(ARMS)},
        "problems": [],
    }
    preparation_config(config)
    destination.mkdir(parents=True)
    for task in selected:
        package = task["package"]
        problem = package["manifest"]["id"]
        data = (json.dumps(package, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
        package_file = problem + ".json"
        (destination / package_file).write_bytes(data)
        entries = []
        for program in task["programs"]:
            identity = f"{problem}_{program['id']}"
            code = program["source"].encode("utf-8")
            path = identity + ".py"
            (destination / path).write_bytes(code)
            entries.append({"id": identity, "file": path, "sha256": fingerprint(code), "label": program["label"],
                            "provenance": "Disclosed authored AlgoXRay development fixture"})
        config["problems"].append({"family": task["family"], "version": str(package["catalog"]["version"]),
                                   "package_file": package_file, "package_file_sha256": fingerprint(data),
                                   "programs": entries})
    path = destination / "config.json"
    path.write_text(json.dumps(config, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return path


def latency(values):
    values = sorted(values)
    if not values:
        return {"observations": 0, "p50_ms": None, "p95_ms": None}
    p95 = quantiles(values, n=100, method="inclusive")[94] if len(values) > 1 else values[0]
    return {"observations": len(values), "p50_ms": round(median(values), 2), "p95_ms": round(p95, 2)}


def detected(row):
    return row["status"] == "observed_mismatch" and (row.get("witness") or {}).get("kind") == "wrong_answer"


def summarize(rows, preparations):
    result = {}
    for arm in ARMS:
        trials = [r for r in rows if r["arm"] == arm]
        prepared = [r for r in preparations if r["arm"] == arm]
        labelled = [r.get("fault_localization", {}) for r in trials if r.get("fault_lines_labelled")]
        result[arm] = {
            "expected_trials": len(trials),
            "correct": sum(r["label"] == "correct" for r in trials),
            "defective": sum(r["label"] == "defective" for r in trials),
            "logic_detected": sum(r["label"] == "defective" and detected(r) for r in trials),
            "false_alarms": sum(r["label"] == "correct" and r["status"] == "observed_mismatch" for r in trials),
            "statuses": dict(Counter(r["status"] for r in trials)),
            "student_worker_calls": sum(r["worker_calls"] for r in trials),
            "preparation_worker_calls": sum(r["worker_calls"] for r in prepared),
            "preparation_ms": round(sum(r["elapsed_ms"] for r in prepared), 2),
            "student_wall": latency([r["elapsed_ms"] for r in trials if r["status"] in COMPLETE]),
            "first_verified": latency([r["first_verified_ms"] for r in trials if r.get("first_verified_ms") is not None]),
            "fault_localization": {"labelled": len(labelled),
                                   "top_1": sum(bool(row.get("top_1")) for row in labelled),
                                   "top_3": sum(bool(row.get("top_3")) for row in labelled),
                                   "abstained": sum(row.get("abstained", True) for row in labelled)},
        }
    groups = {}
    for row in rows:
        groups.setdefault((row["problem"], row["program"], row["seed"]), {})[row["arm"]] = row
    comparisons = {}
    for comparison in ("B0", "B1", "B3", "B4_relations", "B4_solver", "B5_core"):
        outcomes = Counter()
        for arms in groups.values():
            full, other = arms["B2"], arms[comparison]
            if full["label"] != "defective":
                continue
            if full["status"] not in COMPLETE or other["status"] not in COMPLETE:
                outcomes["inconclusive_or_unsupported"] += 1
            elif detected(full) and detected(other):
                outcomes["both_detected"] += 1
            elif detected(full):
                outcomes["full_only"] += 1
            elif detected(other):
                outcomes["comparison_only"] += 1
            else:
                outcomes["neither_detected"] += 1
        comparisons[comparison] = dict(outcomes)
    return {"arms": result, "paired_defective_vs_B2": comparisons}


def run(freeze_path, fingerprint_value, output):
    frozen, problems = load_freeze(freeze_path, fingerprint_value)
    config = frozen["config"]
    spec, limits = preparation_config(config)
    verify_exposure(config, problems)
    verify_model(spec)
    if config["split"] == "heldout" and output.resolve().is_relative_to(ROOT):
        raise ValueError("Keep held-out results outside the engine checkout")
    image = config["worker_image"]
    if configured_image() != image:
        raise ValueError("Set ALGOXRAY_V4_IMAGE to the frozen worker image before running")
    worker = partial(execute_stdio, image=image)
    budget = config["budget"]
    provider = OllamaProvider(model=spec["model"])
    store = PreparationStore(output.with_suffix(".artifacts"))
    artifacts, preparations, rows = {}, [], []
    with output.open("x", encoding="utf-8") as file:
        write_row(file, {"kind": "protocol", "experiment": "B0-B5", "freeze_sha256": fingerprint_value,
                         "config": config, "arm_order": "alternating", "baseline": "catalog search at frozen engine commit",
                         "scope": "Programs remain outside preparation and local-model context."})
        probe = worker("print(42)", "", seconds=budget["execution_seconds"], trace_limit=0, mode="benchmark_uninstrumented")
        if (probe.get("status"), probe.get("image_id"), probe.get("cleanup_confirmed"), probe.get("stdout", "").strip()) != ("ok", image, True, "42"):
            raise ValueError("Pinned worker qualification failed")
        for index, (task, package, _) in enumerate(problems):
            problem = package["manifest"]["id"]
            for seed_index, seed in enumerate(budget["seeds"]):
                order = list(POLICIES)
                if (index + seed_index) % 2:
                    order.reverse()
                for arm in order:
                    policy = POLICIES[arm]
                    started = time.monotonic()
                    supported = ((arm != "B4_relations" or supports_relations(package))
                                 and (arm != "B4_solver" or supports_solver(package)))
                    artifact = prepare(package, limits=limits, seed=seed, image=image, policy=policy,
                                       provider=provider if policy != "fixed" else None) if supported else None
                    key = store.save(artifact) if artifact is not None else None
                    status = artifact["status"] if artifact is not None else "unsupported"
                    reason = artifact["stop_reason"] if artifact is not None else "method_not_applicable"
                    artifacts[problem, seed, arm] = (artifact, status, reason)
                    row = {"kind": "preparation", "problem": problem, "family": task["family"], "seed": seed,
                           "arm": arm, "policy": policy, "status": status, "stop_reason": reason,
                           "worker_calls": len(artifact["workers"]) if artifact is not None else 0,
                           "elapsed_ms": round((time.monotonic() - started) * 1000, 3), "artifact_sha256": key,
                           "package_sha256": digest(package), "quality": artifact["quality"] if artifact is not None else None,
                           "selected_tools": dict(Counter(d["decision"]["tool"] for d in (artifact or {}).get("decisions", [])
                                                          if d.get("status") == "executed"))}
                    preparations.append(row)
                    write_row(file, row)
        verify_model(spec)
        for task, package, programs in problems:
            problem = package["manifest"]["id"]
            for program in programs:
                for seed in budget["seeds"]:
                    order = ARMS if (len(rows) // len(ARMS)) % 2 == 0 else ARMS[::-1]
                    for arm in order:
                        artifact, status, reason = (None, "completed", None) if arm == "B0" else artifacts[
                            problem, seed, "B2" if arm == "B5_core" else arm]
                        if status == "completed":
                            row = trial(task, package, program, seed, arm, budget, worker, generator="catalog",
                                        prepared=artifact, suite="core" if arm == "B5_core" else "extended")
                        else:
                            entry, source = program
                            row = {"kind": "trial", "problem": problem, "family": task["family"], "program": entry["id"],
                                   "seed": seed, "label": entry["label"], "arm": arm, "source_sha256": sha(source),
                                   "status": "unsupported" if status == "unsupported" else "preparation_inconclusive",
                                   "stop_reason": reason, "elapsed_ms": 0, "worker_calls": 0, "witness": None}
                        row["artifact_sha256"] = digest(artifact) if artifact is not None else None
                        row["fault_lines_labelled"] = bool(program[0].get("fault_lines"))
                        rows.append(row)
                        write_row(file, row)
        summary = summarize(rows, preparations)
        write_row(file, {"kind": "summary", **summary})
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    development = commands.add_parser("development-config")
    development.add_argument("directory", type=Path)
    development.add_argument("--image", default=os.environ.get("ALGOXRAY_V4_IMAGE"))
    development.add_argument("--family", action="append", required=True)
    development.add_argument("--model", default=DEFAULT_LOCAL_MODEL)
    development.add_argument("--steps", type=int, default=2)
    lock = commands.add_parser("freeze")
    lock.add_argument("config", type=Path)
    lock.add_argument("--out", required=True, type=Path)
    execute = commands.add_parser("run")
    execute.add_argument("freeze", type=Path)
    execute.add_argument("--sha256", required=True)
    execute.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    if args.command == "development-config":
        print(write_development_config(args.directory, args.image or configured_image(), args.family,
                                       model=args.model, steps=args.steps))
    elif args.command == "freeze":
        config = json.loads(args.config.read_bytes())
        ensure_engine(config["engine_commit"])
        data, _ = preparation_config(config)
        verify_exposure(config, load_bundle(config, args.config.resolve().parent))
        verify_model(data)
        print(freeze(args.config, args.out))
    else:
        print(json.dumps(run(args.freeze, args.sha256, args.out), ensure_ascii=False))


if __name__ == "__main__":
    main()
