"""Freeze and run a paired catalog evaluation with pinned inputs and budget."""

import argparse
import ast
from collections import Counter
from datetime import datetime, timezone
from functools import partial
from hashlib import sha256
import json
import math
import platform
from pathlib import Path
import re
import subprocess

from algoxray.paths import ROOT
from algoxray.v4_contracts import digest, validate_package
from algoxray.v4_engine import analyze_package
from algoxray.v4_isolation import MAX_SOURCE, execute_stdio
from algoxray.v4_run_report import sha

from check_inventory import nonempty
from run_catalog_pilot import ARMS, PROGRAMS


def fingerprint(data):
    return sha256(data).hexdigest()


def verify_bytes(root, entry, path_key, hash_key):
    path = Path(entry[path_key])
    candidate = (root / path).resolve()
    if path.is_absolute() or not candidate.is_relative_to(root):
        raise ValueError("Bundle paths must stay inside the private bundle")
    data = candidate.read_bytes()
    if entry[hash_key] != fingerprint(data):
        raise ValueError(f"Fingerprint changed for {path_key}={path}")
    return data


def required_text(record, *fields):
    if any(not nonempty(record.get(key)) for key in fields):
        raise ValueError("Missing metadata: " + ", ".join(fields))


def validate_budget(budget):
    for key, low, high in (
        ("generated_proposals", 1, 12), ("shrink_probes", 0, 32),
        ("worker_calls", 1, 60), ("session_seconds", 1, 300),
    ):
        value = budget[key]
        if type(value) is not int or not low <= value <= high:
            raise ValueError(f"Invalid {key}")
    seconds = budget["execution_seconds"]
    if type(seconds) not in (int, float) or not math.isfinite(seconds) or not .05 <= seconds <= 3:
        raise ValueError("Invalid execution_seconds")
    seeds = budget["seeds"]
    if (type(seeds) is not list or not 1 <= len(seeds) <= 10
            or any(type(seed) is not int or not 0 <= seed <= 2**32 - 1 for seed in seeds)
            or len(set(seeds)) != len(seeds)):
        raise ValueError("Use one to ten distinct uint32 seeds")


def program_identity(source):
    # Ignore layout and comments in Python code; this is not semantic clone detection.
    try:
        return sha(ast.dump(ast.parse(source), include_attributes=False))
    except (SyntaxError, ValueError, RecursionError):
        return sha(source.replace("\r\n", "\n").strip())


def development_identities():
    directory = Path(__file__).parent
    families = set()
    for filename in ("development-inventory.json", "catalog-development-inventory.json"):
        inventory = json.loads((directory / filename).read_bytes())
        families.update(row["family"].casefold() for row in inventory["entries"])
    from deep_development_cases import cases
    ids = set(PROGRAMS)
    sources = {program_identity(source) for programs in PROGRAMS.values() for _, _, source in programs}
    for task in cases():
        package = task["package"]
        families.add(task["family"].casefold())
        ids.add(package["manifest"]["id"])
        sources.update(program_identity(package[key]) for key in ("reference", "reference_alt") if key in package)
        sources.update(program_identity(row["source"]) for row in task["programs"])
    # The catalog fixtures have also been disclosed, including the graph demo.
    for path in (ROOT / "fixtures/v4_catalog").glob("*.json"):
        package = json.loads(path.read_bytes())
        ids.add(package["manifest"]["id"])
        sources.update(program_identity(package[key]) for key in ("reference", "reference_alt") if key in package)
    return families, sources, ids


def load_bundle(config, root):
    split = config["split"]
    if type(config["schema_version"]) is not int or config["schema_version"] != 1 or split not in ("development", "heldout"):
        raise ValueError("Unsupported evaluation protocol or split")
    required_text(config, "experiment_id")
    if not re.fullmatch(r"[a-f0-9]{40}", config["engine_commit"]):
        raise ValueError("Use the full engine commit SHA")
    if not re.fullmatch(r"sha256:[a-f0-9]{64}", config["worker_image"]):
        raise ValueError("Use a pinned Docker image ID")
    validate_budget(config["budget"])
    development_families, disclosed_sources, disclosed_ids = development_identities()
    heldout = split == "heldout"
    if heldout:
        if root.is_relative_to(ROOT):
            raise ValueError("Keep held-out bundles outside the engine checkout")
        required_text(config["review"], "reviewer", "approval_record")
    families, task_ids, ids, sources = set(), set(), set(), set()
    problems = []
    for task in config["problems"]:
        required_text(task, "family", "version")
        family = task["family"].strip().casefold()
        if heldout and (family in development_families or not nonempty(task.get("reference_review"))):
            raise ValueError("Held-out family overlaps development or lacks a reference review")
        package = validate_package(json.loads(verify_bytes(root, task, "package_file", "package_file_sha256")))
        if "test_plan" not in package:
            raise ValueError("Evaluation packages require a saved test plan")
        task_id = package["manifest"]["id"]
        if family in families or task_id in task_ids or (heldout and task_id in disclosed_ids):
            raise ValueError("Problem family or identity is duplicated or disclosed")
        families.add(family)
        task_ids.add(task_id)
        oracle_hashes = {program_identity(package[key]) for key in ("reference", "reference_alt") if key in package}
        if heldout and oracle_hashes & disclosed_sources:
            raise ValueError("Held-out reference duplicates a disclosed development source")
        labels, programs = set(), []
        for entry in task["programs"]:
            required_text(entry, "id", "provenance")
            if heldout:
                required_text(entry, "rights_record", "exposure_record", "label_review")
            name = entry["id"].strip().casefold()
            label = entry["label"]
            if name in ids or label not in ("correct", "defective"):
                raise ValueError("Duplicate program ID or invalid label")
            source = verify_bytes(root, entry, "file", "sha256").decode("utf-8")
            if not source.strip() or len(source.encode("utf-8")) > MAX_SOURCE:
                raise ValueError("Invalid candidate source size")
            if "fault_lines" in entry:
                lines = entry["fault_lines"]
                if (label != "defective" or type(lines) is not list or not 1 <= len(lines) <= 12
                        or any(type(line) is not int or not 1 <= line <= len(source.splitlines()) for line in lines)
                        or len(set(lines)) != len(lines)):
                    raise ValueError("Invalid independently reviewed fault location")
                required_text(entry, "fault_line_review")
            source_id = program_identity(source)
            if source_id in sources or source_id in oracle_hashes or (heldout and source_id in disclosed_sources):
                raise ValueError("Duplicate, reference-identical or disclosed candidate")
            ids.add(name)
            sources.add(source_id)
            labels.add(label)
            programs.append((entry, source))
        if labels != {"correct", "defective"}:
            raise ValueError("Each problem needs both control and defective programs")
        problems.append((task, package, programs))
    if not problems:
        raise ValueError("Bundle contains no problems")
    return problems


def revision():
    return subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()


def ensure_engine(commit):
    if revision() != commit:
        raise ValueError("Current checkout differs from the frozen engine commit")
    if subprocess.check_output(["git", "status", "--porcelain", "--untracked-files=no"], cwd=ROOT):
        raise ValueError("Tracked engine checkout must be clean")


def write_row(file, row):
    file.write(json.dumps(row, ensure_ascii=False, allow_nan=False) + "\n")
    file.flush()


def freeze(config_path, output):
    config = json.loads(config_path.read_bytes())
    root = config_path.resolve().parent
    ensure_engine(config["engine_commit"])
    load_bundle(config, root)
    if output.resolve().parent != root:
        raise ValueError("Place the freeze file alongside its bundle manifest")
    frozen = {
        "format": 1, "frozen_utc": datetime.now(timezone.utc).isoformat(),
        "host_python": platform.python_version(), "host_system": platform.system(),
        "cache": "disabled", "search_mode": "benchmark_uninstrumented",
        "replays": 3, "arm_order": "alternating per paired program and seed",
        "config": config,
    }
    data = (json.dumps(frozen, indent=2, sort_keys=True, ensure_ascii=False, allow_nan=False) + "\n").encode("utf-8")
    with output.open("xb") as file:
        file.write(data)
    return fingerprint(data)


def load_freeze(path, expected):
    data = path.read_bytes()
    if not re.fullmatch(r"[a-f0-9]{64}", expected) or fingerprint(data) != expected:
        raise ValueError("Freeze fingerprint differs from the supplied fingerprint")
    frozen = json.loads(data)
    if type(frozen["format"]) is not int or frozen["format"] != 1:
        raise ValueError("Unsupported freeze format")
    if (frozen["host_python"], frozen["host_system"]) != (platform.python_version(), platform.system()):
        raise ValueError("Runner environment differs from the frozen Python or operating system")
    config = frozen["config"]
    ensure_engine(config["engine_commit"])
    return frozen, load_bundle(config, path.resolve().parent)


def trial(task, package, program, seed, arm, budget, worker, *, generator=None, prepared=None, suite="extended"):
    entry, source = program
    result = analyze_package(
        package, source, seed=seed, count=budget["generated_proposals"],
        reduce_calls=budget["shrink_probes"], generator=generator or arm, prepared=prepared, prepared_suite=suite,
        session_seconds=budget["session_seconds"], max_worker_calls=budget["worker_calls"], worker_seconds=budget["execution_seconds"], run=worker,
    )
    report = result["run_report"]
    search = result["search"]
    reduction = result.get("reduction") or result.get("partial_observation", {}).get("reduction")
    witness = result.get("witness")
    fault_lines = entry.get("fault_lines")
    ranked_lines = [row["line"] for row in result.get("evidence_localization", {}).get("ranked", [])]
    worker_rows = report["workers"]
    checker = package.get("checker", {})
    return {
        "kind": "trial", "problem": package["manifest"]["id"], "problem_version": task["version"],
        "family": task["family"], "program": entry["id"], "label": entry["label"],
        "provenance": entry["provenance"], "source_sha256": report["source_sha256"],
        "package_sha256": report["package_sha256"], "reference_sha256": sha(package["reference"]),
        "checker_version": checker.get("version"), "generator_sha256": digest(package["test_plan"]),
        "arm": arm, "seed": seed, "run_id": report["run_id"], "status": result["status"],
        "stop_reason": report["stop_reason"], "search": search,
        "shared_input_outcomes": [test["outcome"] for test in search["tests"]
                                  if test["strategy"] in ("saved_control", "saved_generated")],
        "generated_unique_completed": sum(test["strategy"] == (generator or arm) for test in search["tests"]),
        "worker_calls": report["physical_executions"], "worker_roles": dict(Counter(row["role"] for row in worker_rows)),
        "worker_statuses": dict(Counter(row["status"] for row in worker_rows)), "worker_log": worker_rows,
        "worker_seconds": sorted({row["seconds"] for row in worker_rows}),
        "replay_worker_calls": sum(row["stage"] == "replay" for row in worker_rows),
        "image_ids": report["image_ids"], "elapsed_ms": report["elapsed_ms"], "stages": report["stages"],
        "first_mismatch_ms": search.get("first_mismatch_ms"),
        "first_verified_ms": reduction.get("first_verified_ms") if reduction else None,
        "reduction": {key: reduction.get(key) for key in (
            "original_complexity", "reduced_complexity", "stop_reason", "probes",
            "reduced_replay_count", "original_replay_count", "original_replay_status",
        )} if reduction else None,
        "witness": {"stdin": witness["stdin"], "input_sha256": sha(witness["stdin"]), "kind": witness["kind"],
                    "original_stdin": result["original_witness"]["stdin"]} if witness else None,
        "trace_status": witness["student"].get("trace_status") if witness else None,
        **({"fault_localization": {"labelled_lines": fault_lines, "ranked_lines": ranked_lines[:5],
                                   "top_1": bool(set(fault_lines).intersection(ranked_lines[:1])),
                                   "top_3": bool(set(fault_lines).intersection(ranked_lines[:3])),
                                   "abstained": not ranked_lines}} if fault_lines else {}),
    }


def summarize(rows):
    arms = {}
    for arm in ARMS:
        selected = [row for row in rows if row["arm"] == arm]
        by_label = {label: [row for row in selected if row["label"] == label] for label in ("correct", "defective")}
        counts = {
            label: {"sessions": len(items), "programs": len({row["program"] for row in items}),
                    "outcomes": dict(Counter(row["status"] for row in items)),
                    "programs_with_witness": len({row["program"] for row in items if row["status"] == "observed_mismatch"})}
            for label, items in by_label.items()
        }
        arms[arm] = {**counts, "worker_calls": sum(row["worker_calls"] for row in selected)}
    return arms


def summarize_pairs(rows):
    """Match attempts within a single run, keeping unfinished pairs visible."""
    groups = {}
    for row in rows:
        key = (row["problem"], row["problem_version"], row["program"], row["seed"])
        group = groups.setdefault(key, {})
        arm = row["arm"]
        if arm not in ARMS or arm in group:
            raise ValueError("Unknown or duplicate arm for a matched pair")
        group[arm] = row

    outcomes = {label: Counter() for label in ("correct", "defective")}
    pairs = []
    for (problem, version, program, seed), group in groups.items():
        trial = next(iter(group.values()))
        if len(group) == len(ARMS):
            catalog, random = (group[arm] for arm in ARMS)
            same_fields = ("label", "family", "source_sha256", "package_sha256")
            if any(catalog[field] != random[field] for field in same_fields):
                raise ValueError("Paired arms differ in label, family, source, or package")
            statuses = tuple(row["status"] for row in (catalog, random))
            decided = {"observed_mismatch", "no_witness_found"}
            if not all(status in decided for status in statuses):
                outcome = "unresolved"
            else:
                outcome = {
                    ("observed_mismatch", "observed_mismatch"): "both_witnesses",
                    ("observed_mismatch", "no_witness_found"): "catalog_only",
                    ("no_witness_found", "observed_mismatch"): "uniform_random_only",
                    ("no_witness_found", "no_witness_found"): "neither_witness",
                }[statuses]
        else:
            outcome = "incomplete"
        outcomes[trial["label"]][outcome] += 1
        pairs.append({
            "problem": problem, "problem_version": version, "program": program, "seed": seed,
            "family": trial["family"], "label": trial["label"], "outcome": outcome,
            "arms": {
                arm: {field: row[field] for field in ("status", "stop_reason", "worker_calls", "worker_statuses")}
                for arm, row in group.items()
            },
        })
    return {
        "pairs_observed": len(pairs),
        "pairs_with_both_arms": sum(pair["outcome"] != "incomplete" for pair in pairs),
        "outcomes_by_label": {label: dict(counts) for label, counts in outcomes.items()},
        "pairs": pairs,
    }


def summarize_log(path):
    """Read a single evaluation JSONL, including a log stopped between arms."""
    with path.open(encoding="utf-8") as file:
        protocol = json.loads(next(file, "{}"))
        if protocol.get("kind") != "protocol":
            raise ValueError("Evaluation log must start with its protocol")
        rows = []
        finished = False
        for line_number, line in enumerate(file, start=2):
            # A crash during a write can leave the last line unfinished.
            if not line.endswith("\n"):
                try:
                    entry = json.loads(line)
                except json.JSONDecodeError:
                    break
            else:
                entry = json.loads(line)
            if finished:
                raise ValueError("Unexpected row after summary")
            if entry["kind"] == "trial":
                rows.append(entry)
            elif entry["kind"] == "summary":
                finished = True
            elif entry["kind"] != "worker_probe":
                raise ValueError(f"Unexpected record on line {line_number}")

    paired = summarize_pairs(rows)
    expected = protocol.get("planned_pairs")
    if finished and (paired["pairs_observed"] != paired["pairs_with_both_arms"]
                     or (expected is not None and expected != paired["pairs_observed"])):
        raise ValueError("Final summary follows an incomplete set of trials")
    return {
        "kind": "summary", "split": protocol["split"], "experiment_id": protocol["experiment_id"],
        "freeze_sha256": protocol["freeze_sha256"], "log_complete": finished,
        "planned_pairs": expected, "arms": summarize(rows), "paired": paired,
    }


def run(freeze_path, fingerprint_value, output):
    frozen, problems = load_freeze(freeze_path, fingerprint_value)
    config = frozen["config"]
    budget = config["budget"]
    worker = partial(execute_stdio, image=config["worker_image"])
    if config["split"] == "heldout" and output.resolve().is_relative_to(ROOT):
        raise ValueError("Keep held-out results outside the engine checkout")
    rows = []
    with output.open("x", encoding="utf-8", newline="\n") as file:
        write_row(file, {
            "kind": "protocol", "split": config["split"], "experiment_id": config["experiment_id"],
            "freeze_sha256": fingerprint_value, "engine_commit": config["engine_commit"],
            "worker_image": config["worker_image"], "budget": budget, "host_python": frozen["host_python"],
            "host_system": frozen["host_system"], "cache": frozen["cache"],
            "search_mode": frozen["search_mode"], "replays": frozen["replays"],
            "arm_order": frozen["arm_order"],
            "planned_pairs": sum(len(programs) for _, _, programs in problems) * len(budget["seeds"]),
        })
        for mode, trace_limit in (("benchmark_uninstrumented", 0), ("trace_profile", 16)):
            probe = worker("print(42)", "", seconds=budget["execution_seconds"], trace_limit=trace_limit, mode=mode)
            passed = (probe["status"] == "ok" and probe.get("stdout", "").strip() == "42"
                      and probe.get("image_id") == config["worker_image"] and probe.get("cleanup_confirmed") is True)
            write_row(file, {"kind": "worker_probe", "mode": mode, "status": probe["status"], "passed": passed})
            if not passed:
                raise ValueError(f"Worker probe failed in {mode}; evaluation did not start")
        for task, package, programs in problems:
            for program in programs:
                for seed in budget["seeds"]:
                    order = ARMS if (len(rows) // 2) % 2 == 0 else ARMS[::-1]
                    for arm in order:
                        row = trial(task, package, program, seed, arm, budget, worker)
                        rows.append(row)
                        write_row(file, row)
        write_row(file, {"kind": "summary", "arms": summarize(rows), "paired": summarize_pairs(rows)})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    seal = commands.add_parser("freeze")
    seal.add_argument("manifest", type=Path)
    seal.add_argument("--out", type=Path, required=True)
    execute = commands.add_parser("run")
    execute.add_argument("freeze", type=Path)
    execute.add_argument("--sha256", required=True)
    execute.add_argument("--out", type=Path, required=True)
    report = commands.add_parser("summarize", help="Compare results by matched program and seed")
    report.add_argument("log", type=Path)
    args = parser.parse_args()
    try:
        if args.command == "freeze":
            print(freeze(args.manifest, args.out))
        elif args.command == "run":
            run(args.freeze, args.sha256, args.out)
        else:
            print(json.dumps(summarize_log(args.log), ensure_ascii=False, indent=2))
    except (OSError, ValueError, TypeError, KeyError, AttributeError, subprocess.CalledProcessError) as error:
        parser.exit(1, f"Evaluation stopped: {error}\n")


if __name__ == "__main__":
    main()
