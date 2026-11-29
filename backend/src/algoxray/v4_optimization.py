"""Reference-checked, alternating A/B timings on identical catalog inputs."""
from statistics import median

from .v4_checker import judge_output
from .v4_contracts import serialize
from .v4_engine import oracle
from .v4_isolation import execute_stdio
from .v4_observation import summaries, validate_text
from .v4_run_report import BudgetExhausted, RunLedger, sha


def compare_performance(package, source, candidate, inputs, *, repeats=3, seconds=2, run=execute_stdio, cancel=None, run_id=None):
    for row in inputs:
        validate_text(source, row["stdin"])
        validate_text(candidate, row["stdin"])
    controls = package["controls"]
    measured_inputs = {row["stdin"] for row in inputs}
    points = []
    checks = []
    ledger = RunLedger("optimization", source, package=package, run_id=run_id, session_seconds=120,
                       max_executions=2 * len(controls) + len(inputs) * (2 * repeats + 2),
                       parameters={"inputs": inputs, "repetitions": repeats, "seconds": seconds,
                                   "candidate_sha256": sha(candidate)})

    def finish(status, reason=None):
        return ledger.finish({"status": status, "points": points, "checks": checks, "repetitions": repeats}, stop_reason=reason)

    def run_uninstrumented(code, stdin, limit=0, *, role="reference"):
        if cancel is not None and cancel.is_set():
            return {"status": "cancelled"}
        return ledger.execute(run, role, code, stdin, trace_limit=0, seconds=seconds,
                              mode="benchmark_uninstrumented", cancel=cancel)

    def check(code, role, stdin, case, expected):
        result = run_uninstrumented(code, stdin, role=role)
        if result["status"] != "ok":
            return {"status": result["status"], "judgment": "unavailable"}
        judgment = judge_output(package, case, result.get("stdout"), expected)["status"]
        profile = result.get("profile", {})
        if profile.get("method") != "uninstrumented_execution":
            return {"status": "measurement_unavailable", "judgment": judgment}
        return {"status": "ok", "judgment": judgment,
                "wall_ns": profile.get("execution_wall_ns"), "cpu_ns": profile.get("execution_cpu_ns")}

    sources = {"baseline": source, "candidate": candidate}
    ledger.enter("controls")
    try:
        for control in controls:
            case = control["case"]
            stdin = serialize(package["manifest"], case)
            if stdin in measured_inputs:
                continue
            outcomes = {role: check(code, role, stdin, case, control["expected"])
                        for role, code in sources.items()}
            checks.append({role: result["judgment"] for role, result in outcomes.items()})
            if any(result["status"] == "cancelled" for result in outcomes.values()):
                return finish("cancelled")
        ledger.enter("paired_measurement")
        for index, row in enumerate(inputs):
            case, stdin = row["case"], row["stdin"]
            reference = oracle(package, stdin, run_uninstrumented, case=case)
            if reference["status"] != "ok":
                return finish("cancelled" if reference["status"] == "cancelled" else "reference_unavailable")
            measurements = {role: [] for role in sources}
            for attempt in range(repeats):
                order = tuple(sources) if (attempt + index) % 2 == 0 else tuple(reversed(sources))
                for role in order:
                    result = check(sources[role], role, stdin, case, reference["stdout"])
                    if result["status"] == "cancelled":
                        return finish("cancelled")
                    measurements[role].append(result)
            checks.append({role: ("rejected" if any(run["judgment"] == "rejected" for run in runs) else
                                  "accepted" if all(run["judgment"] == "accepted" for run in runs) else "unavailable")
                           for role, runs in measurements.items()})
            before, after = (summaries(measurements[role]) for role in sources)
            point = {"size": row["size"], "baseline": before, "candidate": after, "comparison": "unverified"}
            if (all(checks[-1][role] == "accepted" for role in sources) and before["completed"] == after["completed"] == repeats and
                before["wall_ns"]["min"] > 0 and after["wall_ns"]["min"] > 0):
                ratios = [old["wall_ns"] / new["wall_ns"] for old, new in zip(measurements["baseline"], measurements["candidate"])]
                point.update(comparison="faster" if after["wall_ns"]["max"] < before["wall_ns"]["min"] else
                             "slower" if before["wall_ns"]["max"] < after["wall_ns"]["min"] else "overlap",
                             paired_speedup=round(median(ratios), 3))
            points.append(point)
    except BudgetExhausted as exc:
        return finish("incomplete", str(exc))
    if any(check["candidate"] == "rejected" for check in checks):
        status = "candidate_failed"
    elif any(check["baseline"] == "rejected" for check in checks):
        status = "baseline_failed"
    elif any(value != "accepted" for check in checks for value in check.values()):
        status = "incomplete"
    else:
        statuses = {point["comparison"] for point in points}
        status = next(iter(statuses)) if len(statuses) == 1 else "mixed"
    return finish(status)
