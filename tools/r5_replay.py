"""Recompile the recorded model responses of an R5 run with the current compiler (no model).

A problem counts as validated when at least one recorded response compiles to
draft_validated. Only rows of --group are replayed (default DEV; since R6, H3 is
development data too; since R7, H4 is development data). Held-out groups must
never be passed here: the group choices are a closed list for that reason.

    python tools/r5_replay.py D:\\icips-dynamic-runs\\r5-understand-base --cache D:\\icips-dynamic-runs\\sources-r5
    python tools/r5_replay.py D:\\icips-dynamic-runs\\r6-h4 --cache D:\\icips-dynamic-runs\\sources-h4 --group H4 --json out.json
"""
import argparse
import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend" / "src"))
from algoxray.problem_engine_v3 import compile_ir  # noqa: E402


def best(src, row):
    statuses = []
    for call in row.get("model_calls", []):
        try:
            ir = json.loads(call.get("response") or "")
        except (TypeError, ValueError):
            continue
        if not isinstance(ir, dict) or "rows" not in ir:
            continue
        try:
            x = compile_ir(src["statement"], ir, src["intake"])
            statuses.append((x["compiler"]["status"], x["compiler"]["blockers"][:2], x["compiler"].get("model_notes", []), x["manifest"]))
        except Exception as exc:
            statuses.append(("rejected:" + str(getattr(exc, "code", type(exc).__name__)), [str(exc)[:160]], [], None))
    rank = {"draft_validated": 0, "needs_review": 1}
    return min(statuses, key=lambda s: rank.get(s[0], 2)) if statuses else ("no_rows_response", [], [], None)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("folder", type=Path)
    p.add_argument("--cache", type=Path, required=True)
    p.add_argument("--show", action="store_true")
    p.add_argument("--group", default="DEV", choices=("DEV", "H3", "H4"))
    p.add_argument("--json", type=Path, help="write every replayed problem (status, first blockers, model notes, manifest) here")
    a = p.parse_args()
    before, after, changed, rows = Counter(), Counter(), [], {}
    for f in sorted(a.folder.glob("*.json")):
        row = json.loads(f.read_text(encoding="utf-8"))
        if row.get("group") != a.group or row.get("status") == "not_imported":
            continue
        src = json.loads((a.cache / (row["id"] + ".json")).read_text(encoding="utf-8"))
        status, blockers, notes, manifest = best(src, row)
        was = row["status"] if row["status"] in ("draft_validated", "needs_review") else "failed"
        now = status if status in ("draft_validated", "needs_review") else "failed"
        before[was] += 1
        after[now] += 1
        rows[row["id"]] = {"recorded": was, "replayed": now, "status": status, "blockers": blockers, "model_notes": notes, "manifest": manifest}
        if was != now or a.show and now != "draft_validated":
            changed.append((row["id"], was, now, status, blockers))
    print("before", dict(before), "after", dict(after))
    for item in changed:
        print("  %-7s %-16s -> %-16s %-30s %s" % (item[0], item[1], item[2], item[3], str(item[4])[:150]))
    if a.json:
        a.json.write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
