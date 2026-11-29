"""Held-out end-to-end journeys for the dynamic-engines branch.

Every problem here is absent from the source recognizers, the 20/40 corpora
and the model instructions. For each one the harness supplies only what an
operator would supply (Codeforces URL, reference solution) plus independent
test data that is never shown to the model: a differently written oracle, a
legality checker, illegal inputs, a deliberately wrong student variant and a
witness. Stages: import -> understand -> grammar checks -> prepare (Docker +
Qwen) -> wrong student (witness, trace, visualization) -> hints -> correct
student -> benchmark. A stage that fails stops that problem and is reported.

The semantic review in this harness is a test-only stand-in after the
independent checks below; it is not owner approval or publication.
"""
import argparse, json, os, sys, threading, time
from collections import Counter, deque
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
# ALGOXRAY_SRC lets the same held-out data run against the unmodified baseline.
sys.path[:0] = [os.environ.get("ALGOXRAY_SRC", str(ROOT / "backend/src"))]
from algoxray.problem_engine_v3 import understand, CompileError
from algoxray.v4_intake import prepare_problem
from algoxray.v4_provider import OllamaProvider
from algoxray.v4_contracts import parse_stdin, serialize, validate_package, generate, smaller
from algoxray.v4_draft_review import resolve_semantic_review
from algoxray.v4_test_plan import construct
from algoxray.v4_preparation import prepare, PreparationLimits, validate_artifact
from algoxray.v4_catalog import student_analysis
from algoxray.v4_engine import analyze_package
from algoxray.v4_observation import benchmark_source
from algoxray.learning_hints import tutor


def ints(raw):
    return [int(x) for x in raw.split()]


def lines(raw):
    return raw.strip("\n").split("\n")


# ---------------------------------------------------------------- oracles
def o_492B(raw):
    v = ints(raw); n, l = v[0], v[1]; a = sorted(v[2:2 + n])
    gaps = [2 * a[0], 2 * (l - a[-1])] + [y - x for x, y in zip(a, a[1:])]
    return "%.10f" % (max(gaps) / 2)

def o_520A(raw):
    s = raw.split()[1].lower()
    return "YES" if all(chr(97 + i) in s for i in range(26)) else "NO"

def o_1030A(raw):
    return "HARD" if any(x == "1" for x in raw.split()[1:]) else "EASY"

def o_69A(raw):
    v = ints(raw)[1:]
    return "YES" if all(sum(v[i::3]) == 0 for i in range(3)) else "NO"

def o_25A(raw):
    v = ints(raw)[1:]
    even = sum(x % 2 == 0 for x in v[:3]) >= 2
    return str(next(i + 1 for i, x in enumerate(v) if (x % 2 == 0) != even))

def o_381A(raw):
    q = deque(ints(raw)[1:]); score = [0, 0]; turn = 0
    while q:
        score[turn] += q.popleft() if q[0] > q[-1] else q.pop()
        turn = 1 - turn
    return "%d %d" % tuple(score)

def o_486A(raw):
    n = int(raw.split()[0])
    return str(n // 2 if n % 2 == 0 else -(n + 1) // 2)

def o_1335A(raw):
    return "\n".join(str(max(0, n - n // 2 - 1)) for n in ints(raw)[1:])

def o_785A(raw):
    faces = {"Tetrahedron": 4, "Cube": 6, "Octahedron": 8, "Dodecahedron": 12, "Icosahedron": 20}
    return str(sum(faces[x] for x in raw.split()[1:]))

def o_141A(raw):
    a, b, c = lines(raw)[:3]
    return "YES" if Counter(a.strip()) + Counter(b.strip()) == Counter(c.strip()) else "NO"


# ------------------------------------------------------- legality checkers
def l_492B(raw):
    rows = lines(raw); n, l = ints(rows[0]); a = ints(rows[1])
    return len(rows) == 2 and 1 <= n <= 1000 and 1 <= l <= 10**9 and len(a) == n and all(0 <= x <= l for x in a)

def l_520A(raw):
    rows = lines(raw); n = int(rows[0]); s = rows[1].strip()
    return len(rows) == 2 and 1 <= n <= 100 and len(s) == n and s.isascii() and s.isalpha()

def l_1030A(raw):
    rows = lines(raw); n = int(rows[0]); a = rows[1].split()
    return len(rows) == 2 and 1 <= n <= 100 and len(a) == n and all(x in ("0", "1") for x in a)

def l_69A(raw):
    rows = lines(raw); n = int(rows[0])
    return 1 <= n <= 100 and len(rows) == n + 1 and all(len(ints(r)) == 3 and all(-100 <= x <= 100 for x in ints(r)) for r in rows[1:])

def l_25A(raw):
    rows = lines(raw); n = int(rows[0]); a = ints(rows[1])
    even = sum(x % 2 == 0 for x in a)
    return len(rows) == 2 and 3 <= n <= 100 and len(a) == n and all(1 <= x <= 100 for x in a) and (even == 1 or even == n - 1)

def l_381A(raw):
    rows = lines(raw); n = int(rows[0]); a = ints(rows[1])
    return len(rows) == 2 and 1 <= n <= 1000 and len(a) == n and len(set(a)) == n and all(1 <= x <= 1000 for x in a)

def l_486A(raw):
    t = raw.split(); return len(t) == 1 and 1 <= int(t[0]) <= 10**15

def l_1335A(raw):
    rows = lines(raw); t = int(rows[0])
    return 1 <= t <= 10**4 and len(rows) == t + 1 and all(len(r.split()) == 1 and 1 <= int(r) <= 2 * 10**9 for r in rows[1:])

def l_785A(raw):
    rows = lines(raw); n = int(rows[0]); names = {"Tetrahedron", "Cube", "Octahedron", "Dodecahedron", "Icosahedron"}
    return 1 <= n <= 200000 and len(rows) == n + 1 and all(r.strip() in names for r in rows[1:])

def l_141A(raw):
    rows = lines(raw)
    return len(rows) == 3 and all(1 <= len(r.strip()) <= 100 and r.strip().isascii() and r.strip().isalpha() and r.strip().isupper() for r in rows)


# ----------------------------------------------------- operator-side data
CASES = {
    "492B": dict(url="https://codeforces.com/problemset/problem/492/B", oracle=o_492B, legal=l_492B, float=True,
        reference="n,l=map(int,input().split())\na=sorted(map(int,input().split()))\nd=max(a[0],l-a[-1])*2\nfor i in range(1,n):\n    d=max(d,a[i]-a[i-1])\nprint('%.10f'%(d/2))\n",
        bug=("d=max(a[0],l-a[-1])*2", "d=max(a[0],l-a[-1])"), witness="1 10\n3\n",
        invalid=["1 10\n11", "0 10\n", "2 10\n1", "1 0\n0"]),
    "520A": dict(url="https://codeforces.com/problemset/problem/520/A", oracle=o_520A, legal=l_520A,
        reference="n=int(input())\ns=input().strip().lower()\nprint('YES' if len(set(s))==26 else 'NO')\n",
        bug=("s=input().strip().lower()", "s=input().strip()"), witness="26\nAbcdefghijklmnopqrstuvwxya\n",
        invalid=["3\nab", "2\na1", "101\n" + "a" * 101]),
    "1030A": dict(url="https://codeforces.com/problemset/problem/1030/A", oracle=o_1030A, legal=l_1030A,
        reference="n=int(input())\na=input().split()\nprint('HARD' if '1' in a else 'EASY')\n",
        bug=("'1' in a", "a[0]=='1'"), witness="2\n0 1\n", invalid=["2\n0 2", "0\n", "2\n1"]),
    "69A": dict(url="https://codeforces.com/problemset/problem/69/A", oracle=o_69A, legal=l_69A,
        reference="n=int(input())\ns=[0,0,0]\nfor _ in range(n):\n    x=list(map(int,input().split()))\n    for i in range(3):\n        s[i]+=x[i]\nprint('YES' if s==[0,0,0] else 'NO')\n",
        bug=("for i in range(3):", "for i in range(2):"), witness="1\n0 0 1\n", invalid=["1\n0 0", "1\n101 0 0", "0\n"]),
    "25A": dict(url="https://codeforces.com/problemset/problem/25/A", oracle=o_25A, legal=l_25A,
        reference="n=int(input())\na=list(map(int,input().split()))\ne=[i for i,x in enumerate(a) if x%2==0]\no=[i for i,x in enumerate(a) if x%2]\nprint((e if len(e)==1 else o)[0]+1)\n",
        bug=("[0]+1)", "[0])"), witness="3\n2 4 7\n", invalid=["3\n2 4 6", "3\n1 3 5", "2\n1 2", "4\n2 4 3 5"]),
    "381A": dict(url="https://codeforces.com/problemset/problem/381/A", oracle=o_381A, legal=l_381A,
        reference="n=int(input())\na=list(map(int,input().split()))\ni,j=0,n-1\ns=[0,0]\nt=0\nwhile i<=j:\n    if a[i]>a[j]:\n        s[t]+=a[i];i+=1\n    else:\n        s[t]+=a[j];j-=1\n    t^=1\nprint(s[0],s[1])\n",
        bug=("if a[i]>a[j]:", "if a[i]<a[j]:"), witness="2\n1 2\n", invalid=["2\n1 1", "1\n0", "1\n1001"]),
    "486A": dict(url="https://codeforces.com/problemset/problem/486/A", oracle=o_486A, legal=l_486A,
        reference="n=int(input())\nprint(n//2 if n%2==0 else n//2-n)\n",
        bug=("n//2-n", "-(n//2)"), witness="5\n", invalid=["0", "1000000000000001"]),
    "1335A": dict(url="https://codeforces.com/problemset/problem/1335/A", oracle=o_1335A, legal=l_1335A,
        reference="for _ in range(int(input())):\n    n=int(input())\n    print((n-1)//2)\n",
        bug=("(n-1)//2", "n//2-1"), witness="1\n7\n", invalid=["0\n", "1\n0", "1\n2000000001"]),
    "785A": dict(url="https://codeforces.com/problemset/problem/785/A", oracle=o_785A, legal=l_785A,
        reference="f={'Tetrahedron':4,'Cube':6,'Octahedron':8,'Dodecahedron':12,'Icosahedron':20}\nn=int(input())\nprint(sum(f[input().strip()] for _ in range(n)))\n",
        bug=("'Icosahedron':20", "'Icosahedron':12"), witness="1\nIcosahedron\n", invalid=["1\nSphere", "0\n"]),
    "141A": dict(url="https://codeforces.com/problemset/problem/141/A", oracle=o_141A, legal=l_141A,
        reference="a=input().strip()\nb=input().strip()\nc=input().strip()\nprint('YES' if sorted(a+b)==sorted(c) else 'NO')\n",
        bug=("sorted(a+b)==sorted(c)", "sorted(a)+sorted(b)==sorted(c)"), witness="B\nA\nAB\n",
        invalid=["a\nB\nAB", "A1\nB\nA1B", "A\nB"]),
}


def same(spec, got, want):
    a, b = got.split(), want.split()
    if not spec.get("float"):
        return a == b
    return len(a) == len(b) and all(abs(float(x) - float(y)) <= 1e-6 * max(1.0, abs(float(y))) for x, y in zip(a, b))


MODEL_LOCK = threading.Lock()


class SerialModel:
    model = "qwen2.5-coder:7b"

    def __init__(self):
        self.calls = []

    def propose(self, task, data, schema):
        with MODEL_LOCK:
            started = time.monotonic()
            try:
                result = OllamaProvider().propose(task, data, schema)
            except Exception as exc:
                self.calls.append({"task": task, "feedback": data.get("repair_feedback") if type(data) is dict else None,
                                   "error": str(exc)[:300], "seconds": round(time.monotonic() - started, 1)})
                raise
            self.calls.append({"task": task, "feedback": data.get("repair_feedback") if type(data) is dict else None,
                               "response": json.dumps(result, ensure_ascii=False)[:2500], "seconds": round(time.monotonic() - started, 1)})
            return result


WRITE_LOCK = threading.Lock()


def save(out, pid, row):
    with WRITE_LOCK:
        (out / (pid + ".json")).write_text(json.dumps(row, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
        print(pid, row.get("stage"), row.get("status"), str(row.get("error", ""))[:200].encode("ascii", "backslashreplace").decode(), flush=True)


def source(pid, cache):
    path = cache / (pid + ".json")
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    d = prepare_problem("codeforces", url=CASES[pid]["url"])
    cache.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(d, ensure_ascii=False, indent=2), encoding="utf-8")
    return d


def run_case(pid, out, cache, image, stop_after):
    spec = CASES[pid]; start = time.monotonic()
    r = {"id": pid, "url": spec["url"], "stage": "import", "status": "running"}
    model = SerialModel()

    def step(name, **kw):
        r.update(stage=name, **kw); save(out, pid, r)

    try:
        d = source(pid, cache)
        intake = d["intake"]
        for x in d["samples"]:
            assert same(spec, spec["oracle"](x["stdin"]), x["stdout"]), ("Independent oracle disagrees with a published sample", x)
            assert spec["legal"](x["stdin"]), ("Legality checker rejects a published sample", x)
        assert spec["legal"](spec["witness"]) and not any(_safe_legal(spec, raw) for raw in spec["invalid"])
        step("authoring", samples=len(d["samples"]))
        try:
            draft = understand(d["statement"], intake, model, attempts=3, wall_seconds=170)
        except CompileError as exc:
            r.update(status="authoring_failed", error=exc.code + ": " + str(exc)); return r
        m = draft["manifest"]
        r["draft"] = {"status": draft["compiler"]["status"], "blockers": draft["compiler"]["blockers"],
                      "history": draft["compiler"]["history"], "manifest": m}
        if draft["compiler"]["status"] != "draft_validated":
            r.update(status="draft_needs_review", error=str(draft["compiler"]["blockers"])[:300]); return r
        # Independent checks of the drafted domain, not merely sample agreement.
        produced = [serialize(m, c) for c in generate(m, 2026, 12)]
        produced += [serialize(m, construct(m, 17, lv)) for lv in ("minimum", "maximum", "near_limits", "middle", "varied")]
        witness_case = parse_stdin(m, spec["witness"])
        produced += [serialize(m, c) for c in smaller(m, witness_case)]
        bad = [x for x in produced if not _safe_legal(spec, x)]
        accepted = []
        for raw in spec["invalid"]:
            try:
                parse_stdin(m, raw)
            except ValueError:
                continue
            accepted.append(raw)
        r["grammar"] = {"generated": len(produced), "illegal_generated": len(bad), "illegal_examples": [x[:120] for x in bad[:3]],
                        "invalid_probes": len(spec["invalid"]), "invalid_accepted": accepted}
        if bad or accepted:
            r.update(stage="grammar", status="wrong_domain", error="Draft domain differs from the independent legality checker"); return r
        controls = []; seen = set()
        for raw, expected, origin in [(spec["witness"], spec["oracle"](spec["witness"]), "independent_calculation")] + \
                [(x["stdin"], x["stdout"], "published") for x in d["samples"]]:
            c = parse_stdin(m, raw); key = serialize(m, c)
            if key not in seen:
                controls.append({"case": c, "expected": expected.strip(), "origin": origin}); seen.add(key)
        pkg = resolve_semantic_review({"manifest": m, "reference": spec["reference"], "controls": controls, "intake": draft["intake"],
            "provenance": draft["provenance"],
            "catalog": {"version": 1, "url": spec["url"], "reference_language": "python",
                        "reference_origin": "Held-out test reference written for this harness; no accepted-submission claim",
                        "trust_basis": "development_reference", "visualization": "execution"},
            "test_plan": {"version": 1, "patterns": {}}})
        validate_package(pkg)
        step("grammar_validated")
        if stop_after == "authoring":
            r["status"] = "authoring_passed"; return r
        limits = PreparationLimits(wall_seconds=200, worker_calls=40, cases=10, mutants=2, model_steps=2, matrix_calls=30)
        step("preparing")
        a = prepare(pkg, limits=limits, image=image, provider=model)
        validate_artifact(pkg, a, image, allow_partial=True)
        for test in a["tests"]:
            assert _safe_legal(spec, test["stdin"]), "Prepared suite contains an illegal input"
            assert same(spec, spec["oracle"](test["stdin"]), test["expected"]), "Prepared expected output differs from the independent oracle"
        q = a["quality"]
        r["preparation"] = {"status": a["status"], "stop": a["stop_reason"], "tests": len(a["tests"]), "levels": q["coverage_levels"],
                            "invalid": q["invalid"], "duplicates": q["duplicate"], "model_successes": q["model_successes"],
                            "model_errors": q["model_errors"], "mutants": q["confirmed_wrong_answer_mutants"],
                            "matrix_resolved": q["resolved_pairs"], "matrix_possible": q["possible_pairs"]}
        step("prepared")
        if a["status"] != "completed":
            r.update(status="preparation_incomplete", error=a["stop_reason"]); return r
        old, new = spec["bug"]; wrong = spec["reference"].replace(old, new, 1); assert wrong != spec["reference"]
        fault_line = next(i + 1 for i, (x, y) in enumerate(zip(spec["reference"].splitlines(), wrong.splitlines())) if x != y)

        def check(src, case=None, prepared=None):
            return student_analysis(pkg, analyze_package(pkg, src, case=case, count=1, reduce_calls=0, generator="catalog",
                capture_example=True, session_seconds=70, prepared=prepared, prepared_suite="extended"))

        step("student_wrong")
        result = check(wrong, prepared=a)
        w = result.get("witness") or {}; trace = w.get("trace", {})
        r["student_wrong"] = {"status": result["status"], "fault_line": fault_line, "witness_stdin": str(w.get("stdin", ""))[:200],
                              "trace_events": len(trace.get("events", [])), "profile": bool(trace.get("profile")),
                              "flow": bool(result.get("observed_flow")), "trace_tables": bool(result.get("trace_tables")),
                              "visualization": result.get("visualization")}
        if result["status"] != "observed_mismatch":
            r.update(status="wrong_not_detected", error=result["status"]); return r
        assert same(spec, spec["oracle"](w["stdin"]), str(w.get("expected", spec["oracle"](w["stdin"])))), "Witness expected output disagrees"
        failing = parse_stdin(m, w["stdin"])
        step("hints")
        hints = tutor(result, model, lambda cand: check(cand, case=failing))
        r["hints"] = {"status": hints["status"], "levels": len(hints["learning_hints"]),
                      "fault_line_reached": any(h.get("line") == fault_line for h in hints["learning_hints"]),
                      "verified_fix_at_fault": any(h.get("line") == fault_line and h.get("authority") == "witness_verified" for h in hints["learning_hints"])}
        step("student_correct")
        correct = check(spec["reference"], prepared=a)
        r["student_correct"] = {"status": correct["status"]}
        if correct["status"] != "no_witness_found":
            r.update(status="false_accusation", error=correct["status"]); return r
        step("benchmark")
        bench = benchmark_source(spec["reference"], [{"case": failing, "stdin": serialize(m, failing), "size": len(w["stdin"].split())}],
                                 repeats=2, package=pkg, total_seconds=45)
        r["performance"] = {"stop": bench["stop_reason"], "points": len(bench["points"]), "growth": bench["growth"]["status"]}
        r["status"] = "journey_passed"
    except Exception as exc:
        r.update(status="failed", error=type(exc).__name__ + ": " + str(exc)[:400])
    finally:
        r["seconds"] = round(time.monotonic() - start, 2)
        r["model_calls"] = model.calls
        save(out, pid, r)
    return r


def _safe_legal(spec, raw):
    try:
        return bool(spec["legal"](raw))
    except (ValueError, IndexError, KeyError):
        return False


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--cache", type=Path, required=True, help="Imported statements (kept outside Git)")
    p.add_argument("--image", required=True)
    p.add_argument("--only", nargs="*")
    p.add_argument("--parallel", type=int, default=2)
    p.add_argument("--stop-after", choices=["authoring", "all"], default="all")
    args = p.parse_args(); os.environ["ALGOXRAY_V4_IMAGE"] = args.image
    args.output.mkdir(parents=True, exist_ok=True)
    ids = args.only or list(CASES)
    with ThreadPoolExecutor(max_workers=args.parallel) as pool:
        for f in as_completed([pool.submit(run_case, pid, args.output, args.cache, args.image, args.stop_after) for pid in ids]):
            f.result()
    rows = [json.loads((args.output / (pid + ".json")).read_text(encoding="utf-8")) for pid in ids]
    (args.output / "report.json").write_text(json.dumps({"scope": "held-out development journeys; not publication", "rows": rows},
                                                        ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    print("FINAL", [(x["id"], x["status"], x["stage"]) for x in rows], flush=True)


if __name__ == "__main__":
    main()
