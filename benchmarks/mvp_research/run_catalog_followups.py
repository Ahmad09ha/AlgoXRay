"""Optional development experiments on mutations and a supported scalar guard."""
import argparse
import ast
import json
from pathlib import Path

from algoxray.v4_catalog import Catalog
from algoxray.v4_checker import judge_output
from algoxray.v4_contracts import PackageStore, serialize
from algoxray.v4_engine import oracle
from algoxray.v4_isolation import execute_stdio
from algoxray.v4_test_plan import construct, plan, unique_proposals

from run_catalog_pilot import PROGRAMS


def mutations(package, seed):
    manifest = package["manifest"]
    cases = [row for row, _ in unique_proposals(manifest, plan(package, seed, 5),
                                                   {"proposed": 0, "rejected_invalid": 0, "duplicate": 0})]
    expected = []
    for row in cases:
        expected.append(oracle(package, serialize(manifest, row["case"]), raw_worker, case=row["case"]))
    matrix = []
    for name, defective, source in PROGRAMS[manifest["id"]]:
        if not defective:
            continue
        outcomes = []
        for row, reference in zip(cases, expected):
            if reference["status"] != "ok":
                outcomes.append("oracle_unavailable")
                continue
            student = raw_worker(source, serialize(manifest, row["case"]), 0)
            outcome = student["status"]
            if outcome == "ok":
                verdict = judge_output(package, row["case"], student["stdout"], reference["stdout"])
                outcome = "killed" if verdict["status"] == "rejected" else verdict["status"]
            outcomes.append(outcome)
        matrix.append({"program": name, "provenance": "authored_mutation", "outcomes": outcomes,
                       "disposition": "detected" if "killed" in outcomes else "survived_requires_review"})
    return {"problem": manifest["id"], "cases": cases, "matrix": matrix}


def raw_worker(source, stdin, trace_limit):
    mode = "trace_profile" if trace_limit else "benchmark_uninstrumented"
    return execute_stdio(source, stdin, trace_limit=trace_limit, mode=mode)


def scalar_guard(manifest, source):
    """Recognize a single read followed immediately by a scalar if against a constant."""
    fields = manifest["fields"]
    if "repeat" in manifest or len(fields) != 1 or fields[0]["kind"] != "int":
        return None
    try:
        body = ast.parse(source).body
    except SyntaxError:
        return None
    if len(body) < 2:
        return None
    read, guard = body[:2]
    if not isinstance(read, ast.Assign) or len(read.targets) != 1 or not isinstance(read.targets[0], ast.Name):
        return None
    if ast.unparse(read.value) != "int(input())" or not isinstance(guard, ast.If):
        return None
    test = guard.test
    if not isinstance(test, ast.Compare) or not isinstance(test.left, ast.Name) or test.left.id != read.targets[0].id:
        return None
    if len(test.ops) != 1 or not isinstance(test.ops[0], (ast.Lt, ast.LtE, ast.Gt, ast.GtE, ast.Eq, ast.NotEq)):
        return None
    right = test.comparators[0]
    if not isinstance(right, ast.Constant) or type(right.value) is not int or not guard.orelse:
        return None
    branch_lines = {"true": guard.body[0].lineno, "false": guard.orelse[0].lineno}
    if guard.lineno in branch_lines.values() or len(set(branch_lines.values())) != 2:
        return None
    spec = fields[0]
    return branch_lines, [{spec["name"]: value} for value in range(right.value - 1, right.value + 2)
                          if spec["min"] <= value <= spec["max"]]


def compare_guard(package, seed):
    source = """weight = int(input())
if weight <= 4:
    print("NO")
else:
    print("YES" if weight % 2 == 0 else "NO")
"""
    refused = source.replace("weight <= 4", "weight * 2 <= 8")
    manifest = package["manifest"]
    assert scalar_guard(manifest, refused) is None
    branches, proposals = scalar_guard(manifest, source)
    uniform = [construct(manifest, seed + i, "varied") for i in range(len(proposals))]
    result = {"problem": manifest["id"], "scope": "explicit scalar assignment and immediate guard",
              "rejected_unmapped_condition": True, "arms": {}}
    for label, cases in (("guard_boundary", proposals), ("uniform_random", uniform)):
        rows = []
        for case in cases:
            stdin = serialize(manifest, case)
            reference = oracle(package, stdin, raw_worker, case=case)
            student = raw_worker(source, stdin, 32)
            events = student.get("events", [])
            reached = {key: [event["event_id"] for event in events if event["kind"] == "line" and event["line"] == line]
                       for key, line in branches.items()}
            accepted = reference["status"] == student["status"] == "ok"
            judgment = judge_output(package, case, student["stdout"], reference["stdout"]) if accepted else None
            rows.append({"case": case, "student_status": student["status"], "reference_status": reference["status"],
                         "judgment": judgment, "confirmed_branch_events": {key: ids for key, ids in reached.items() if ids}})
        result["arms"][label] = rows
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--seed", type=int, default=2026)
    args = parser.parse_args()
    catalog = Catalog(PackageStore(Path(".unused")))
    packages = {row["id"]: catalog.load(row["id"], row["key"]) for row in catalog.list() if row["id"] in PROGRAMS}
    with args.out.open("x", encoding="utf-8") as file:
        json.dump({"scope": "disclosed development only", "seed": args.seed,
                   "mutations": [mutations(p, args.seed) for p in packages.values()],
                   "guard_trial": compare_guard(packages["cf4a"], args.seed)}, file, indent=2)


if __name__ == "__main__":
    main()
