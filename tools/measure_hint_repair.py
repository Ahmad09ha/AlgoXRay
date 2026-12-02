"""DE-23: offline measure of the verified repair search behind hints. No Docker, no model.

For every journey problem: the harness's deliberate wrong variant is the
student program, the harness witness is the failing input, the reference's
own output is the expected output. The repair search screens single edits
(locally, same constant screen program), verifies the best by re-running on
the witness, and we check:
  found      a verified edit exists,
  at_fault   its line is the line the bug was planted on,
  general    the edited program also matches the reference on a pool of
             other legal inputs (not required by the product; reported).
References are harness-written; everything runs locally with time limits.
"""
import argparse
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
from measure_test_power import cached, run_many, PYTHON  # noqa: E402
from algoxray.v4_contracts import serialize, generate  # noqa: E402
from algoxray.v4_test_plan import construct  # noqa: E402
from algoxray import learning_repair as repair  # noqa: E402


USE_EXTRA = True


def local_run(source, stdin, **kwargs):
    try:
        done = subprocess.run([PYTHON, "-I", "-c", source], input=stdin, capture_output=True, text=True,
                              timeout=kwargs.get("seconds", 3) * 4 + 10, encoding="utf-8")
        return {"status": "ok" if done.returncode == 0 else "exception", "stdout": done.stdout}
    except subprocess.TimeoutExpired:
        return {"status": "timeout", "stdout": ""}


def measure(pid, runs):
    spec = ALL_CASES[pid]
    ref = spec["reference"]
    old, new = spec["bug"]
    wrong = ref.replace(old, new, 1)
    fault = next((i + 1 for i, (x, y) in enumerate(zip(ref.splitlines(), wrong.splitlines())) if x != y),
                 min(len(ref.splitlines()), len(wrong.splitlines())))
    witness = spec["witness"]
    expected = run_many(ref, [witness])[0]
    got = run_many(wrong, [witness])[0]
    if expected[0] != "ok":
        return {"id": pid, "status": "reference_failed"}
    if got[0] == "ok" and same(spec, got[1], expected[1]):
        return {"id": pid, "status": "witness_does_not_fail"}
    data = {"status": "observed_mismatch", "student_source": wrong,
            "witness": {"stdin": witness, "reference": {"status": "ok", "stdout": expected[1]},
                        "student": {"status": got[0], "stdout": got[1]}, "judgment": {"status": "rejected"}}}

    def probe(candidate):
        out = run_many(candidate["source"], [witness])[0]
        return "witness_passed" if out[0] == "ok" and same(spec, out[1], expected[1]) else "witness_still_fails"
    m, _ = cached(pid, runs)

    def legal_pool(seed, count):
        pool = []
        if m:
            rng = random.Random(seed)
            for i in range(count * 3):
                if len(pool) >= count:
                    break
                try:
                    text = serialize(m, construct(m, rng.getrandbits(32), ("varied", "minimum", "middle", "near_limits")[i % 4], {}))
                except (ValueError, KeyError, TypeError):
                    continue
                if len(text) <= 4000 and text not in pool:
                    pool.append(text)
        return pool
    # Stand-in for the prepared suite: small legal inputs with the reference's outputs.
    saved = legal_pool(11, 12)
    outs = run_many(ref, saved)
    extra = [{"stdin": s, "expected": o[1]} for s, o in zip(saved, outs) if o[0] == "ok"]
    fix, report = repair.search(data, [], probe, repair.isolated_screen(run=local_run, image="local"),
                                extra_cases=extra if USE_EXTRA else ())
    row = {"id": pid, "status": "measured", "family": spec.get("family"), "fault_line": fault,
           "bug": {"old": old.strip()[:60], "new": new.strip()[:60]},
           "search": {k: v for k, v in report.items() if k != "verified"}, "verified_tries": report["verified"]}
    row["found"] = fix is not None
    row["at_fault"] = bool(fix) and fix["line"] == fault
    located = report.get("located")
    row["located"] = located["line"] if located else None
    row["located_at_fault"] = not fix and bool(located) and located["line"] == fault
    row["pointer_at_fault"] = row["at_fault"] or row["located_at_fault"]
    if fix:
        row["fix"] = {"line": fix["line"], "family": fix["family"], "change": fix["change"]}
        pool = [x for x in legal_pool(5, 30) if x not in saved]
        if pool:
            want = run_many(ref, pool)
            have = run_many(fix["source"], pool)
            row["general"] = all(w[0] != "ok" or (h[0] == "ok" and same(spec, h[1], w[1])) for w, h in zip(want, have))
    return row


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--runs", type=Path, required=True)
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--only", nargs="*")
    p.add_argument("--parallel", type=int, default=6)
    p.add_argument("--witness-only", action="store_true", help="Screen on the witness only (no saved tests)")
    a = p.parse_args()
    global USE_EXTRA
    USE_EXTRA = not a.witness_only
    ids = a.only or [pid for cases in SETS.values() for pid in cases]

    def safe(pid):
        try:
            return measure(pid, a.runs)
        except Exception as exc:
            return {"id": pid, "status": "error", "error": type(exc).__name__ + ": " + str(exc)[:200]}
    with ThreadPoolExecutor(a.parallel) as pool:
        rows = list(pool.map(safe, ids))
    a.output.write_text(json.dumps(rows, indent=1, ensure_ascii=False), encoding="utf-8")
    m = [r for r in rows if r["status"] == "measured"]
    print("measured", len(m), "of", len(rows))
    print("found", sum(r["found"] for r in m), "at_fault", sum(r["at_fault"] for r in m),
          "general", sum(r.get("general", False) for r in m),
          "located_at_fault", sum(r["located_at_fault"] for r in m), "pointer_at_fault", sum(r["pointer_at_fault"] for r in m))
    for r in m:
        print(r["id"], "F" if r["found"] else "-", "@" if r["at_fault"] else "-", "G" if r.get("general") else "-",
              "L" + str(r["located"]) if r["located"] else "-",
              r["fault_line"], r.get("fix"), r["search"]["status"], r["search"].get("screen_passed"), r["bug"])
    for r in rows:
        if r["status"] != "measured":
            print(r["id"], r["status"], r.get("error", ""))


if __name__ == "__main__":
    main()
