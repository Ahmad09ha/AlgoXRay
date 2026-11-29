"""Offline measurement of the clause-coverage gate (DE-12, step 3.1).

No model calls. Two read-only measurements:

1. historical: every manifest of the 48-domain differential (stored and staged
   packages with their provenance quotations, plus the three large source
   drafts) is checked; unmapped clauses are listed for manual judgement.
2. replay: model responses recorded by earlier journey runs are compiled again
   with the current compiler. Each draft that is now `draft_validated` is
   checked against the independent legality checker of the journey harness
   (generated, level, shrunk inputs and the illegal probes), as the harness does.
"""
import argparse, json, os, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [os.environ.get("ALGOXRAY_SRC", str(ROOT / "backend/src")), str(ROOT / "tools")]
from algoxray.v4_draft_review import review_draft
from algoxray.v4_clause_coverage import clause_coverage, public
from algoxray.problem_engine_v3 import compile_ir, source_candidate, repeat_evidence, CompileError
from algoxray.v4_contracts import generate, serialize, parse_stdin, smaller
from algoxray.v4_test_plan import construct


def historical(data, sources):
    rows = []
    items = []
    for sub, pattern in (("pilot-candidates", "*[AB].json"), ("v4-packages", "*.json")):
        for d in sorted((data / sub).glob(pattern)):
            if d.name.startswith("."):
                continue
            q = json.loads(d.read_text(encoding="utf-8"))
            if "manifest" in q:
                items.append((sub + ":" + d.stem[:12], q["manifest"], (q.get("provenance") or {}).get("evidence", []),
                              not (q.get("provenance") or {}).get("unresolved"), None))
    for d in sorted(sources.glob("*[AB].json")):
        if d.stem in ("344A", "455A", "580A"):
            q = json.loads(d.read_text(encoding="utf-8"))
            items.append(("large:" + d.stem, None, None, True, q))
    for key, m, evidence, approved, src in items:
        if src is not None:
            ir = source_candidate(src["statement"])
            x = compile_ir(src["statement"], ir, src["intake"])
            rows.append({"key": key, "approved": True, "status": x["compiler"]["status"],
                         "unmapped": x["compiler"]["clause_coverage"]["unmapped"], "blockers": x["compiler"]["blockers"]})
            continue
        checks = review_draft(m["statement"], m, evidence, [])["checks"]
        quote = repeat_evidence(m["statement"], m["repeat"]) if "repeat" in m else ""
        cov = clause_coverage(m["statement"], m, evidence, checks, [], quote)
        rows.append({"key": key, "approved": approved, "complete": cov["complete"], "unmapped": cov["unmapped"],
                     "clauses": [{"text": c["text"], "status": c["status"], "atoms": [(a["kind"], a["text"], a["mapped_by"]) for a in c["atoms"]]}
                                 for c in cov["clauses"]]})
    return rows


def legality(pid, m):
    import verify_dynamic_journey as J
    spec = J.ALL_CASES[pid]
    produced = [serialize(m, c) for c in generate(m, 2026, 12)]
    produced += [serialize(m, construct(m, 17, lv)) for lv in ("minimum", "maximum", "near_limits", "middle", "varied")]
    produced += [serialize(m, c) for c in smaller(m, parse_stdin(m, spec["witness"]))]
    bad = [x for x in produced if not J._safe_legal(spec, x)]
    accepted = []
    for raw in spec["invalid"]:
        try:
            parse_stdin(m, raw)
        except ValueError:
            continue
        accepted.append(raw)
    return {"generated": len(produced), "illegal": len(bad), "illegal_examples": [x[:100] for x in bad[:2]], "probes_accepted": len(accepted)}


def replay(run_dirs, cache):
    out = []
    for run in run_dirs:
        for f in sorted(run.glob("*.json")):
            if f.name == "report.json":
                continue
            row = json.loads(f.read_text(encoding="utf-8"))
            src = cache / (row["id"] + ".json")
            if not src.exists() or not row.get("model_calls"):
                continue
            d = json.loads(src.read_text(encoding="utf-8"))
            attempts = []
            for call in row["model_calls"]:
                try:
                    ir = json.loads(call.get("response") or "")
                except (TypeError, ValueError):
                    continue
                if type(ir) is not dict or "rows" not in ir:
                    continue
                try:
                    x = compile_ir(d["statement"], ir, d["intake"])
                except CompileError as exc:
                    attempts.append({"status": "rejected", "code": exc.code, "reason": str(exc)[:160]})
                    continue
                a = {"status": x["compiler"]["status"], "blockers": x["compiler"]["blockers"],
                     "model_notes": x["compiler"].get("model_notes", []), "unmapped": x["compiler"]["clause_coverage"]["unmapped"]}
                if a["status"] == "draft_validated":
                    try:
                        a["legality"] = legality(row["id"], x["manifest"])
                    except Exception as exc:  # report, never hide
                        a["legality"] = {"error": repr(exc)[:200]}
                attempts.append(a)
            out.append({"run": run.name, "id": row["id"], "before": row.get("status"),
                        "before_blockers": (row.get("draft") or {}).get("blockers"), "attempts": attempts})
            print("replayed", run.name, row["id"], [x["status"] for x in attempts], flush=True)
    return out


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--data", type=Path, required=True)
    p.add_argument("--sources", type=Path, required=True, help="corpus40 sources (large source drafts)")
    p.add_argument("--cache", type=Path, required=True, help="held-out imported statements")
    p.add_argument("--runs", type=Path, nargs="*", default=[])
    p.add_argument("--output", type=Path, required=True)
    a = p.parse_args()
    result = {"historical": historical(a.data, a.sources), "replay": replay(a.runs, a.cache)}
    a.output.write_text(json.dumps(result, indent=1, ensure_ascii=False), encoding="utf-8")
    h = result["historical"]
    print("historical:", len(h), "with unmapped:", sum(1 for r in h if r["unmapped"]),
          "approved with unmapped:", sum(1 for r in h if r["unmapped"] and r["approved"]))
    for r in h:
        if r["unmapped"]:
            print("  ", r["key"], "approved" if r["approved"] else "staged", r["unmapped"])
    for r in result["replay"]:
        print(r["run"], r["id"], r["before"], "->", [(x["status"], x.get("unmapped"), x.get("legality")) for x in r["attempts"]])


if __name__ == "__main__":
    main()
