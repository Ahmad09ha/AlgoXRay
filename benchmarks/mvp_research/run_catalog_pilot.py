"""Paired testing on disclosed, authored development programs."""
import argparse
import json
import platform
import subprocess
from pathlib import Path

from algoxray.v4_catalog import Catalog
from algoxray.v4_contracts import PackageStore, digest
from algoxray.v4_engine import analyze_package
from algoxray.v4_run_report import sha


LANTERNS_BASE = """n, l = map(int, input().split())
a = sorted(map(int, input().split()))
radius = max(a[0], l-a[-1])
for i in range(1, n):
    radius = max(radius, (a[i]-a[i-1])/2)
print(radius)
"""
WATERMELON_BASE = """w = int(input())
print("YES" if any(w - part >= 2 for part in range(2, w, 2)) and w % 2 == 0 else "NO")
"""
PROGRAMS = {
    "cf492b": [
        ("missing_right_end", True, LANTERNS_BASE.replace("max(a[0], l-a[-1])", "a[0]")),
        ("integer_gap_half", True, LANTERNS_BASE.replace("(a[i]-a[i-1])/2", "(a[i]-a[i-1])//2")),
        ("iterative_correct", False, LANTERNS_BASE),
    ],
    "cf4a": [
        ("merely_even", True, 'w = int(input())\nprint("YES" if w % 2 == 0 else "NO")\n'),
        ("requires_equal_even_parts", True, 'w = int(input())\nprint("YES" if w % 4 == 0 else "NO")\n'),
        ("enumerates_even_parts", False, WATERMELON_BASE),
    ],
}
ARMS = ("catalog", "uniform_random")


def trial(package, program, seed, arm, budget):
    name, defective, source = program
    result = analyze_package(package, source, seed=seed, count=budget, reduce_calls=3,
                             generator=arm, session_seconds=120)
    report = result["run_report"]
    witness = result.get("witness")
    return {
        "problem": package["manifest"]["id"], "program": name, "authored_defect": defective,
        "source_sha256": sha(source), "package_sha256": digest(package), "seed": seed, "arm": arm,
        "status": result["status"], "run_id": report["run_id"], "wall_ms": report["elapsed_ms"],
        "physical_executions": report["physical_executions"], "image_ids": report["image_ids"],
        "stages": report["stages"], "stop_reason": report["stop_reason"], "search": result.get("search"),
        "witness": {key: witness[key] for key in ("case", "stdin", "kind")} if witness else None,
        "reduction": result.get("reduction"),
    }


def summarize(rows):
    summary = {}
    for arm in ARMS:
        selected = [row for row in rows if row["arm"] == arm]
        bad = [row for row in selected if row["authored_defect"]]
        clean = [row for row in selected if not row["authored_defect"]]
        summary[arm] = {
            "defective_runs": len(bad),
            "confirmed_witnesses": sum(row["status"] == "observed_mismatch" for row in bad),
            "clean_runs": len(clean),
            "false_alarms": sum(row["status"] == "observed_mismatch" for row in clean),
            "failure_to_judge": sum(row["status"] in ("inconclusive", "oracle_unavailable", "unstable") for row in selected),
            "search_inputs": sum((row["search"] or {}).get("unique_executed", 0) for row in selected),
            "physical_executions": sum(row["physical_executions"] for row in selected),
            "wall_ms": round(sum(row["wall_ms"] for row in selected), 1),
        }
    return summary


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--seeds", nargs="+", type=int, default=[2026])
    parser.add_argument("--count", type=int, choices=range(1, 13), default=5)
    args = parser.parse_args()
    catalog = Catalog(PackageStore(Path(".unused")))

    rows = []
    settings = {
        "evidence_class": "authored_development_only",
        "commit": subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip(),
        "python": platform.python_version(), "platform": platform.system(),
        "budget": {"generated_proposals": args.count, "reduction_trials": 3, "session_seconds": 120},
        "arms": {"catalog": "shared saved inputs then boundary and declared list patterns",
                 "uniform_random": "shared saved inputs then uniform draws from each legal conditional field interval; arrays honor dependencies"},
        "run_order": "Alternate first arm by consecutive program/seed combination. Use identical worker and common controls.",
        "seeds": args.seeds,
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("x", encoding="utf-8") as raw:
        raw.write(json.dumps({"kind": "protocol", **settings}) + "\n")
        for problem in (row for row in catalog.list() if row["id"] in PROGRAMS):
            package = catalog.load(problem["id"], problem["key"])
            for program in PROGRAMS[problem["id"]]:
                for seed in args.seeds:
                    arms = ARMS if (len(rows) // 2) % 2 == 0 else ARMS[::-1]
                    for arm in arms:
                        row = trial(package, program, seed, arm, args.count)
                        rows.append(row)
                        raw.write(json.dumps({"kind": "trial", **row}, ensure_ascii=False) + "\n")
                        raw.flush()
        summary = summarize(rows)
        raw.write(json.dumps({"kind": "summary", **summary}) + "\n")
    print(json.dumps(summary))


if __name__ == "__main__":
    main()
