"""RQ1/RQ2 baseline comparison on held-out problems (paper revision).

Per problem that passed its journey: the same manifest is prepared again
(same limits and local model), then each bug variant is tested under a fixed
execution budget N = size of the AlgoXRay prepared suite:
  B0  published examples only
  B1  N random valid inputs from the manifest generator (3 seeds)
  B5  the AlgoXRay prepared suite
Bug variants: the harness's injected bug plus first-order mutants of the
reference. Expected outputs come from the independent host oracle of the
harness (never from the program under test). A variant that no condition
detects is reported as "undetected by all" and kept visible, not dropped.
Every failing input found is shrunk greedily (bounded) to report witness size.
Student-side code only runs in the Docker worker (uninstrumented mode).
"""
import argparse, json, os, sys, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

SRC = os.environ["ALGOXRAY_SRC"]
sys.path[:0] = [SRC, str(Path(SRC).parents[1] / "tools")]
import verify_dynamic_journey as J
from algoxray.v4_contracts import parse_stdin, serialize, generate, smaller, validate_package
from algoxray.v4_preparation import prepare, PreparationLimits, mutation_candidates
from algoxray.v4_isolation import execute_stdio


def tokens(raw):
    return len(raw.split())


class Runner:
    def __init__(self, image):
        self.image, self.calls = image, 0

    def fails(self, spec, src, raw):
        self.calls += 1
        r = execute_stdio(src, raw, seconds=1.0, trace_limit=0, mode="benchmark_uninstrumented", image=self.image)
        if r.get("status") == "timeout":
            return None  # resource outcome, not a wrong answer
        if r.get("status") != "ok":
            return r.get("status") == "exception"
        return not J.same(spec, r.get("stdout", ""), spec["oracle"](raw))


def shrink(run, spec, m, src, raw, budget=20):
    case = parse_stdin(m, raw); best = raw; used = 0; progress = True
    while progress and used < budget:
        progress = False
        for c in smaller(m, case):
            if used >= budget:
                break
            cand = serialize(m, c)
            if not J._safe_legal(spec, cand):
                continue
            used += 1
            if run.fails(spec, src, cand):
                case, best, progress = c, cand, True
                break
    return {"tokens_before": tokens(raw), "tokens_after": tokens(best), "shrink_runs": used}


def condition(run, spec, m, src, inputs):
    for i, raw in enumerate(inputs, 1):
        if not J._safe_legal(spec, raw):
            continue
        if run.fails(spec, src, raw):
            return {"detected": True, "executions": i, "witness": shrink(run, spec, m, src, raw)}
    return {"detected": False, "executions": len(inputs)}


def problem(pid, rows, cache, image, mutants):
    spec = J.ALL_CASES[pid]; row = json.loads((rows / (pid + ".json")).read_text(encoding="utf-8"))
    if row.get("status") != "journey_passed":
        return {"id": pid, "skipped": row.get("status")}
    m = row["draft"]["manifest"]; d = J.source(pid, cache)
    controls, seen = [], set()
    for raw, expected, origin in [(spec["witness"], spec["oracle"](spec["witness"]), "independent_calculation")] + \
            [(x["stdin"], x["stdout"], "published") for x in d["samples"]]:
        c = parse_stdin(m, raw); key = serialize(m, c)
        if key not in seen:
            controls.append({"case": c, "expected": expected.strip(), "origin": origin}); seen.add(key)
    pkg = {"manifest": m, "reference": spec["reference"], "controls": controls, "intake": d["intake"],
           "catalog": {"version": 1, "url": spec["url"], "reference_language": "python",
                       "reference_origin": "Held-out test reference written for this harness; no accepted-submission claim",
                       "trust_basis": "development_reference", "visualization": "execution"},
           "test_plan": {"version": 1, "patterns": {}}}
    validate_package(pkg)
    t = time.monotonic()
    a = prepare(pkg, limits=PreparationLimits(wall_seconds=200, worker_calls=40, cases=10, mutants=2, model_steps=2, matrix_calls=30),
                image=image, provider=J.SerialModel())
    prep_seconds = round(time.monotonic() - t, 1)
    suite = [x["stdin"] for x in a["tests"]]; n = len(suite)
    old, new = spec["bug"]
    bugs = [{"id": "injected", "family": "injected", "source": spec["reference"].replace(old, new, 1)}]
    for mu in mutation_candidates(spec["reference"], mutants):
        bugs.append({"id": mu["id"][:12], "family": mu.get("family"), "change": mu.get("change"), "line": mu.get("line"), "source": mu["source"]})
    run = Runner(image); out = []
    published = [x["stdin"] for x in d["samples"]]
    for b in bugs:
        res = {"bug": b["id"], "family": b["family"], "change": b.get("change"), "line": b.get("line"),
               "B0": condition(run, spec, m, b["source"], published),
               "B1": [condition(run, spec, m, b["source"], [serialize(m, c) for c in generate(m, seed, n)]) for seed in (11, 12, 13)],
               "B5": condition(run, spec, m, b["source"], suite)}
        out.append(res)
    return {"id": pid, "family": spec.get("family"), "budget_N": n, "prepared_status": a["status"],
            "prepare_seconds": prep_seconds, "time_capacity_skipped": len(a["quality"].get("reference_time_capacity_cases", [])),
            "executions": run.calls, "bugs": out}


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--rows", type=Path, nargs="+", required=True)
    p.add_argument("--cache", type=Path, required=True)
    p.add_argument("--image", required=True)
    p.add_argument("--mutants", type=int, default=6)
    p.add_argument("--output", type=Path, required=True)
    a = p.parse_args(); os.environ["ALGOXRAY_V4_IMAGE"] = a.image
    jobs = [(f.stem, d) for d in a.rows for f in sorted(d.glob("*.json")) if f.name != "report.json"]
    results = []
    with ThreadPoolExecutor(max_workers=2) as pool:
        for r in pool.map(lambda j: problem(j[0], j[1], a.cache, a.image, a.mutants), jobs):
            results.append(r); print(r["id"], "skipped" if "skipped" in r else "N=%d bugs=%d" % (r["budget_N"], len(r["bugs"])), flush=True)
            a.output.write_text(json.dumps(results, indent=1, ensure_ascii=False), encoding="utf-8")
    done = [r for r in results if "bugs" in r]
    for cond in ("B0", "B1", "B5"):
        det = tot = 0
        for r in done:
            for b in r["bugs"]:
                tot += 1
                det += (sum(x["detected"] for x in b[cond]) / 3) if cond == "B1" else b[cond]["detected"]
        print(cond, "detected %.1f / %d bug variants" % (det, tot))


if __name__ == "__main__":
    main()
