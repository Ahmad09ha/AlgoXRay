"""DE-21: offline measure of generated-test power. No Docker, no model.

For every journey problem with a cached, validated manifest this builds three
suites from the same reviewed domain and compares how much logic they check:

  baseline   published samples + one input per generated level (the
             preparation's boundary phase),
  random+4   baseline + four more random legal inputs (same budget, no context),
  context+4  baseline + up to four context picks (v4_context_tests): statement
             special answers, dense/adjacent values, new reference steps.

The harness witness is never part of any suite. Scores:
  bug        the harness's deliberate wrong variant disagrees on some input,
  mutants    first-order mutants of the reference caught / mutants that a large
             independent pool of legal inputs can tell apart from the reference,
  branches   decision lines (if/while/for) of the reference seen going both ways.

References are written for the harness and run locally in a subprocess with a
time limit; this tool is a measurement, not part of the product path.
"""
import argparse
import glob
import json
import os
import random
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [os.environ.get("ALGOXRAY_SRC", str(ROOT / "backend/src")), str(ROOT / "tools")]
from verify_dynamic_journey import ALL_CASES, SETS, same  # noqa: E402
from algoxray.v4_contracts import parse_stdin, serialize, generate  # noqa: E402
from algoxray.v4_test_plan import construct  # noqa: E402
from algoxray.v4_preparation import mutation_candidates, GENERATED_LEVELS  # noqa: E402
from algoxray import v4_context_tests as ctx  # noqa: E402

PYTHON = getattr(sys, "_base_executable", None) or sys.executable  # no venv launcher: a timeout kills the real child
RUNNER = r'''
import io, json, sys, threading, _thread
req = json.loads(sys.stdin.read())
code = compile(req["source"], "solution.py", "exec")
res = []
for text in req["inputs"]:
    status, value = "ok", ""
    out = io.StringIO()
    saved = sys.stdin, sys.stdout
    timer = threading.Timer(req["seconds"], _thread.interrupt_main)
    try:
        try:
            timer.start()
            sys.stdin = io.TextIOWrapper(io.BytesIO(text.encode("utf-8")), encoding="utf-8")
            sys.stdout = out
            exec(code, {"__name__": "__main__"})
        except KeyboardInterrupt:
            status = "timeout"
        except SystemExit as exc:
            status = "ok" if exc.code in (None, 0) else "exception"
        except BaseException:
            status = "exception"
        finally:
            timer.cancel()
            sys.stdin, sys.stdout = saved
    except KeyboardInterrupt:
        status = "timeout"
    res.append([status, out.getvalue()[:20000]])
sys.stdout.write(json.dumps(res))
'''


def run_many(source, inputs, seconds=2.0, chunk=16):
    """Outputs per input; a hung chunk (C-level loop) is marked unavailable, not caught."""
    out = []
    for start in range(0, len(inputs), chunk):
        part = inputs[start:start + chunk]
        try:
            done = subprocess.run([PYTHON, "-I", "-c", RUNNER], input=json.dumps(
                {"source": source, "inputs": part, "seconds": seconds}), capture_output=True, text=True,
                timeout=min(30, 6 + seconds * len(part)), encoding="utf-8")
            data = json.loads(done.stdout)
            if len(data) == len(part):
                out += data
                continue
        except subprocess.TimeoutExpired:
            # A loop the timer cannot interrupt: this source is a time-limit case,
            # never a wrong answer here. Stop spending time on it.
            return out + [["unavailable", ""] for _ in inputs[len(out):]]
        except ValueError:
            pass
        out += [["unavailable", ""] for _ in part]
    return out


def probe(reference, inputs, seconds=1.0):
    try:
        done = subprocess.run([PYTHON, "-I", "-c", ctx.PROBE_SOURCE],
                              input=ctx.probe_request(reference, inputs, seconds),
                              capture_output=True, text=True, timeout=60, encoding="utf-8")
        return ctx.read_probe({"status": "ok" if done.returncode == 0 else "exception", "stdout": done.stdout}, len(inputs))
    except subprocess.TimeoutExpired:
        return None


def cached(pid, runs):
    """Newest validated manifest from earlier live runs, and the imported samples."""
    manifest, stamp = None, -1
    for path in glob.glob(str(runs / "*" / (pid + ".json"))):
        try:
            data = json.loads(Path(path).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if not isinstance(data, dict):
            continue
        draft = data.get("draft") or {}
        if draft.get("status") == "draft_validated" and not (data.get("grammar") or {}).get("illegal_generated") \
                and not (data.get("grammar") or {}).get("invalid_accepted") and os.path.getmtime(path) > stamp:
            manifest, stamp = draft["manifest"], os.path.getmtime(path)
    samples = None
    for path in glob.glob(str(runs / "**" / (pid + ".json")), recursive=True):
        try:
            data = json.loads(Path(path).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if isinstance(data, dict) and isinstance(data.get("samples"), list) and data["samples"] \
                and isinstance(data["samples"][0], dict) and "stdin" in data["samples"][0]:
            samples = data["samples"]
            break
    return manifest, samples


def canonical(m, raw):
    case = parse_stdin(m, raw)
    return serialize(m, case)


def measure(pid, runs, seed=2026):
    spec = ALL_CASES[pid]
    m, samples = cached(pid, runs)
    if m is None or samples is None:
        return {"id": pid, "status": "no_cached_manifest"}
    ref = spec["reference"]
    old, new = spec["bug"]
    bug = ref.replace(old, new, 1)
    try:
        published = []
        for s in samples:
            text = canonical(m, s["stdin"])
            if text not in published:
                published.append(text)
    except ValueError:
        return {"id": pid, "status": "samples_outside_manifest"}
    rng = random.Random(seed)
    baseline = list(published)
    for level in GENERATED_LEVELS:
        try:
            text = serialize(m, construct(m, rng.getrandbits(32), level, {}))
        except (ValueError, KeyError, TypeError):
            continue
        if text not in baseline:
            baseline.append(text)
    extra_rng = random.Random(seed + 1)
    random4 = list(baseline)
    for _ in range(40):
        if len(random4) >= len(baseline) + 4:
            break
        try:
            text = serialize(m, construct(m, extra_rng.getrandbits(32), "varied", {}))
        except (ValueError, KeyError, TypeError):
            continue
        if text not in random4:
            random4.append(text)
    # Context selection exactly as preparation runs it (the probe limits included).
    literals = ctx.statement_literals(m.get("statement", ""))
    known = [t for t in sorted(baseline, key=len) if len(t.encode()) <= ctx.MAX_CANDIDATE_BYTES]
    candidates = [c for c in ctx.candidate_cases(m, ctx.candidate_seed(seed)) if c["stdin"] not in baseline]
    batch, size = [], 0
    for text in known + [c["stdin"] for c in candidates]:
        if size + len(text) > ctx.MAX_BATCH_BYTES:
            break
        batch.append(text)
        size += len(text)
    observed = probe(ref, batch) or []
    by_text = dict(zip(batch, observed))
    base_obs = [by_text[t] for t in known if t in by_text]
    pool_c = [{**c, "probe": by_text[c["stdin"]]} for c in candidates if c["stdin"] in by_text]
    picks, report = ctx.choose(ref, literals, base_obs, pool_c, ctx.CONTEXT_PICKS)
    context = baseline + [p["stdin"] for p in picks]
    # Independent pool for "which mutants can be told apart at all".
    pool = list(published)
    for s in (11, 12, 13):
        try:
            pool += [serialize(m, c) for c in generate(m, s, 12)]
        except (ValueError, KeyError, TypeError):
            pass
    prng = random.Random(seed + 7)
    for i in range(30):
        try:
            text = serialize(m, construct(m, prng.getrandbits(32), ("varied", "minimum", "middle")[i % 3], {}))
        except (ValueError, KeyError, TypeError):
            continue
        if len(text) <= 4000:
            pool.append(text)
    pool += [c["stdin"] for c in ctx.candidate_cases(m, 777)]
    inputs = list(dict.fromkeys(baseline + random4 + context + pool))
    want = run_many(ref, inputs)
    good = {t for t, (st, _) in zip(inputs, want) if st == "ok"}
    expect = {t: out for t, (st, out) in zip(inputs, want) if st == "ok"}

    def caught(source):
        got = run_many(source, [t for t in inputs if t in good])
        return {t for t, (st, out) in zip([t for t in inputs if t in good], got)
                if st != "unavailable" and (st != "ok" or not same(spec, out, expect[t]))}
    bug_hits = caught(bug)
    mutants = mutation_candidates(ref, 40)
    hits = [caught(mu["source"]) for mu in mutants]
    killable = [h for h in hits if h]

    def score(suite):
        s = set(suite)
        full = probe(ref, [t for t in suite if t in good], seconds=30.0) or []
        arcs = set().union(*(o["arcs"] for o in full)) if full else set()
        br = ctx.branch_report(ref, arcs)
        return {"tests": len(suite), "bug": bool(bug_hits & s), "mutants": sum(bool(h & s) for h in killable),
                "killable": len(killable), "both_ways": br["both_ways"], "decisions": br["decisions"],
                "answers": sorted({x for o in full for x in o["lines"] if x.casefold() in {y.casefold() for y in literals}})}
    return {"id": pid, "status": "measured", "family": spec.get("family"), "literals": literals,
            "baseline": score(baseline), "random4": score(random4), "context4": score(context),
            "picks": [{"kind": p["kind"], "reason": p["reason"], "new_steps": p["new_steps"], "bytes": len(p["stdin"])} for p in picks],
            "context_report": {k: v for k, v in report.items() if k != "branches"},
            "bug_catchable": bool(bug_hits)}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--runs", type=Path, required=True, help="Directory of earlier live journey runs")
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--set", nargs="*", default=sorted(SETS))
    p.add_argument("--only", nargs="*")
    p.add_argument("--parallel", type=int, default=4)
    p.add_argument("--resume", type=Path, help="Earlier output: keep its measured rows")
    a = p.parse_args()
    ids = a.only or [pid for name in a.set for pid in SETS[name]]
    rows = []
    if a.resume and a.resume.exists():
        rows = [r for r in json.loads(a.resume.read_text(encoding="utf-8")) if r["id"] in ids]
    kept = {r["id"] for r in rows}
    def one(pid):
        if pid in kept:
            return next(r for r in rows if r["id"] == pid)
        row = _safe(pid, a.runs)
        rows.append(row)
        a.output.write_text(json.dumps(rows, indent=1), encoding="utf-8")
        print("done", pid, row["status"], flush=True)
        return row
    with ThreadPoolExecutor(a.parallel) as pool:
        list(pool.map(one, ids))
    rows.sort(key=lambda r: ids.index(r["id"]))
    a.output.write_text(json.dumps(rows, indent=1), encoding="utf-8")
    measured = [r for r in rows if r["status"] == "measured"]
    print("measured", len(measured), "of", len(rows))
    for name in ("baseline", "random4", "context4"):
        bugs = sum(r[name]["bug"] for r in measured if r["bug_catchable"])
        catchable = sum(r["bug_catchable"] for r in measured)
        kill = sum(r[name]["mutants"] for r in measured)
        total = sum(r[name]["killable"] for r in measured)
        both = sum(r[name]["both_ways"] for r in measured)
        dec = sum(r[name]["decisions"] for r in measured)
        tests = sum(r[name]["tests"] for r in measured)
        print(f"{name:9s} tests={tests} bug={bugs}/{catchable} mutants={kill}/{total} "
              f"({100 * kill / max(1, total):.1f}%) both_ways={both}/{dec}")
    for r in measured:
        print(r["id"], "bug", int(r["baseline"]["bug"]), int(r["random4"]["bug"]), int(r["context4"]["bug"]),
              "mut", r["baseline"]["mutants"], r["random4"]["mutants"], r["context4"]["mutants"], "/", r["baseline"]["killable"],
              "br", r["baseline"]["both_ways"], r["random4"]["both_ways"], r["context4"]["both_ways"], "/", r["baseline"]["decisions"],
              "lit", r["literals"], "reached", r["context_report"]["answers_reached"])
    for r in rows:
        if r["status"] != "measured":
            print(r["id"], r["status"], r.get("error", ""))


def _safe(pid, runs):
    try:
        return measure(pid, runs)
    except Exception as exc:  # measurement must report, not hide, a failure
        return {"id": pid, "status": "error", "error": type(exc).__name__ + ": " + str(exc)[:200]}


if __name__ == "__main__":
    main()
