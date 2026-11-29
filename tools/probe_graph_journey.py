"""G2 probe: one edge-list graph package through every downstream engine.

The manifest is written by hand (understanding is G3), so this isolates the
consumers: preparation (Docker + Qwen), student search, trace, visualization,
hints, benchmark, shrinking. The oracle is an independent BFS.
"""
import json, os, sys, time, traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "backend/src")]
from algoxray.v4_contracts import parse_stdin, serialize, validate_package, generate, smaller, validate_manifest
from algoxray.v4_test_plan import construct, LEVELS
from algoxray.v4_preparation import prepare, PreparationLimits, validate_artifact
from algoxray.v4_catalog import student_analysis
from algoxray.v4_engine import analyze_package
from algoxray.v4_observation import benchmark_source
from algoxray.v4_provider import OllamaProvider
from algoxray.learning_hints import tutor

STATEMENT = ("Components\nInput\nThe first line contains two integers n and m (1 \u2264 n \u2264 1000, 0 \u2264 m \u2264 2000). "
             "Each of the next m lines contains two integers u and v (1 \u2264 u, v \u2264 n, u \u2260 v) describing an undirected edge. "
             "No edge appears twice.\nOutput\nPrint the number of connected components.\n")
MANIFEST = {"schema_version": 2, "id": "graph_components", "title": "Components", "statement": STATEMENT, "output": "tokens",
            "fields": [{"name": "n", "kind": "int", "min": 1, "max": 1000}, {"name": "m", "kind": "int", "min": 0, "max": 2000},
                       {"name": "e", "kind": "edges", "min": 1, "max": 1000, "vertices_from": "n", "count_from": "m", "simple": True}],
            "lines": [["n", "m"], ["e"]],
            "constraints": [{"le": [{"ref": "m"}, {"div": [{"mul": [{"ref": "n"}, {"sub": [{"ref": "n"}, 1]}]}, 2]}]}]}
REFERENCE = ("import sys\nd=sys.stdin.read().split()\nn,m=int(d[0]),int(d[1])\np=list(range(n+1))\n"
             "def f(x):\n    while p[x]!=x:\n        p[x]=p[p[x]]\n        x=p[x]\n    return x\n"
             "c=n\nfor i in range(m):\n    a=f(int(d[2+2*i]))\n    b=f(int(d[3+2*i]))\n    if a!=b:\n        p[a]=b\n        c-=1\nprint(c)\n")
BUG = ("    if a!=b:\n        p[a]=b\n        c-=1\n", "    p[a]=b\n    c-=1\n")
WITNESS = "3 3\n1 2\n2 3\n1 3\n"


def oracle(raw):
    t = list(map(int, raw.split())); n, m = t[0], t[1]
    adj = {v: [] for v in range(1, n + 1)}
    for i in range(m):
        u, v = t[2 + 2 * i], t[3 + 2 * i]; adj[u].append(v); adj[v].append(u)
    seen, parts = set(), 0
    for s in adj:
        if s not in seen:
            parts += 1; queue = [s]; seen.add(s)
            while queue:
                x = queue.pop()
                for y in adj[x]:
                    if y not in seen:
                        seen.add(y); queue.append(y)
    return str(parts)


class Model:
    model = "qwen2.5-coder:7b"
    def propose(self, task, data, schema):
        return OllamaProvider().propose(task, data, schema)


def main():
    image, out = sys.argv[1], Path(sys.argv[2]); out.parent.mkdir(parents=True, exist_ok=True)
    os.environ["ALGOXRAY_V4_IMAGE"] = image
    r = {"stage": "start"}; t0 = time.monotonic()
    def step(name, **kw):
        r.update(stage=name, **kw); out.write_text(json.dumps(r, indent=2, default=str), encoding="utf-8"); print(name, flush=True)
    try:
        m = validate_manifest(json.loads(json.dumps(MANIFEST)))
        cases = list(generate(m, 7, 12)) + [construct(m, 3, lv) for lv in LEVELS]
        assert all(parse_stdin(m, serialize(m, c)) == c for c in cases)
        w = parse_stdin(m, WITNESS); shrunk = list(smaller(m, w))
        step("domain", generated=len(cases), shrink_candidates=len(shrunk))
        controls = [{"case": w, "expected": oracle(WITNESS), "origin": "independent_calculation"},
                    {"case": parse_stdin(m, "4 1\n1 2\n"), "expected": "3", "origin": "independent_calculation"}]
        pkg = {"manifest": m, "reference": REFERENCE, "controls": controls,
               "catalog": {"version": 1, "url": "https://example.invalid/components", "reference_language": "python",
                           "reference_origin": "Probe reference written for this test", "trust_basis": "development_reference",
                           "visualization": "graph", "visual_config": {"field": "e"}}, "test_plan": {"version": 1, "patterns": {}}}
        validate_package(pkg); step("package")
        a = prepare(pkg, limits=PreparationLimits(wall_seconds=200, worker_calls=40, cases=10, mutants=2, model_steps=2, matrix_calls=30),
                    image=image, provider=Model())
        validate_artifact(pkg, a, image, allow_partial=True)
        bad = [t["stdin"][:60] for t in a["tests"] if oracle(t["stdin"]) != t["expected"].strip()]
        q = a["quality"]
        step("prepared", prep_status=a["status"], stop=a["stop_reason"], tests=len(a["tests"]), oracle_mismatch=bad, prep_levels=q["coverage_levels"],
             mutants=q["confirmed_wrong_answer_mutants"], model_successes=q["model_successes"])
        wrong = REFERENCE.replace(*BUG); assert wrong != REFERENCE
        def check(src, case=None, prepared=None):
            return student_analysis(pkg, analyze_package(pkg, src, case=case, count=1, reduce_calls=0, generator="catalog",
                                                         capture_example=True, session_seconds=70, prepared=prepared, prepared_suite="extended"))
        res = check(wrong, prepared=a); wit = res.get("witness") or {}
        diagram = {k: v for k, v in res.items() if "diagram" in k or k in ("structure", "visualization")}
        step("student_wrong", wrong_status=res["status"], witness=str(wit.get("stdin", ""))[:120], trace_events=len((wit.get("trace") or {}).get("events", [])),
             diagram=json.dumps(diagram, default=str)[:400], result_keys=sorted(res)[:40])
        if res["status"] == "observed_mismatch":
            failing = parse_stdin(m, wit["stdin"])
            hints = tutor(res, Model(), lambda cand: check(cand, case=failing))
            step("hints", hint_status=hints["status"], hint_levels=len(hints["learning_hints"]))
        ok = check(REFERENCE, prepared=a); step("student_correct", correct=ok["status"])
        bench = benchmark_source(REFERENCE, [{"case": w, "stdin": serialize(m, w), "size": 6}], repeats=2, package=pkg, total_seconds=40)
        step("done", benchmark=bench["stop_reason"])
    except Exception as exc:
        r.update(error=type(exc).__name__ + ": " + str(exc)[:500], trace=traceback.format_exc()[-1500:])
    finally:
        r["seconds"] = round(time.monotonic() - t0, 1); out.write_text(json.dumps(r, indent=2, default=str), encoding="utf-8")


if __name__ == "__main__":
    main()
