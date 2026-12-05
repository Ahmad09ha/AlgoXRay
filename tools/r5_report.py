"""Summarize an R5 understanding run (read-only).

    python tools/r5_report.py D:\\icips-dynamic-runs\\r5-understand-base [--group DEV] [--details]

Held-out (H3) rows are only counted unless --details is given with --group H3;
R5 never inspects H3 failures before the final measurement.
"""
import argparse
import json
import re
from collections import Counter
from pathlib import Path


def kind(blocker):
    b = str(blocker)
    if b.startswith("Not represented"):
        return "not_represented"
    m = re.match(r"Review uncited or unmatched attribute: \w+\.(\w+)", b)
    if m:
        return "uncited:" + m.group(1)
    if b.startswith("Manual semantic review"):
        return "manual_review"
    if b.startswith("Unverified"):
        return "unverified_evidence"
    return "model_note_or_other"


def main():
    p = argparse.ArgumentParser()
    p.add_argument("folder", type=Path)
    p.add_argument("--group", choices=["DEV", "H3"])
    p.add_argument("--details", action="store_true")
    a = p.parse_args()
    rows = [json.loads(f.read_text(encoding="utf-8")) for f in sorted(a.folder.glob("*.json"))]
    rows = [r for r in rows if a.group is None or r.get("group") == a.group]
    by_group = Counter((r.get("group"), r["status"]) for r in rows)
    print("rows", len(rows))
    for (g, s), n in sorted(by_group.items()):
        print("  %-4s %-22s %d" % (g, s, n))
    if a.group == "H3" and not a.details:
        return
    if a.group is None:
        rows = [r for r in rows if r.get("group") == "DEV"]
    codes = Counter(r.get("code") for r in rows if r["status"] == "authoring_failed")
    print("authoring_failed codes:", dict(codes))
    kinds = Counter(kind(b) for r in rows if r["status"] == "needs_review" for b in r.get("blockers") or [])
    print("needs_review blocker kinds:", dict(kinds))
    if a.details:
        for r in sorted(rows, key=lambda r: (r["status"], r["id"])):
            if r["status"] == "draft_validated":
                continue
            print("\n==", r["id"], r.get("rating"), r["status"], r.get("code", ""), "formula_images" if r.get("formula_images") else "")
            for b in (r.get("blockers") or [r.get("error", "")])[:5]:
                print("   -", str(b)[:230])


if __name__ == "__main__":
    main()
