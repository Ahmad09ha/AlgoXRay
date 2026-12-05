"""Summarize tools/count_rules.py output into tables (read-only).

    python tools/rule_report.py results\\rule-counter\\rule_hits.json
"""
import json
import sys
from collections import Counter
from pathlib import Path


def bucket(n):
    return "0" if n == 0 else "1" if n == 1 else "2" if n == 2 else "3+"


def table(sites):
    rows = Counter((s["module"], bucket(s["problems"])) for s in sites)
    modules = sorted({s["module"] for s in sites})
    out = ["| module | sites | 0 | 1 | 2 | 3+ |", "|---|---|---|---|---|---|"]
    for m in modules + ["ALL"]:
        get = (lambda b: rows[(m, b)]) if m != "ALL" else (lambda b: sum(v for (_, k), v in rows.items() if k == b))
        total = sum(get(b) for b in ("0", "1", "2", "3+"))
        out.append("| %s | %d | %d | %d | %d | %d |" % (m, total, get("0"), get("1"), get("2"), get("3+")))
    return out


def listing(sites, limit=400):
    out = ["| site | function | problems | hits | code |", "|---|---|---|---|---|"]
    for s in sites[:limit]:
        out.append("| %s:%d | %s | %d | %s | `%s` |" % (s["module"], s["line"], s["function"], s["problems"],
                   ", ".join(s["hits"][:6]), s["code"].replace("|", "\\|").replace("`", "'")[:140]))
    return out


def main():
    path = Path(sys.argv[1])
    data = json.loads(path.read_text(encoding="utf-8"))
    sites = data["sites"]
    text = [s for s in sites if s["text"]]
    heldout_only = sorted((s for s in sites if s["problems"] and "DEV" not in s["by_group"]),
                          key=lambda s: (s["module"], s["line"]))
    lines = ["# Rule counter summary", "",
             "stats: `%s`" % json.dumps(data["stats"]), "",
             "statuses: `%s`" % json.dumps(data["statuses"]), "",
             "problems: %d %s" % (data["problems"], json.dumps(data["groups"])), "",
             "## All decision points", ""] + table(sites) + [
             "", "## Text-matching decision points (a literal with 3+ English words)", ""] + table(text) + [
             "", "### Text points that fired on 0 problems", ""] + listing(sorted((s for s in text if s["problems"] == 0), key=lambda s: (s["module"], s["line"]))) + [
             "", "### Text points that fired on exactly 1 problem", ""] + listing(sorted((s for s in text if s["problems"] == 1), key=lambda s: (s["module"], s["line"]))) + [
             "", "## Points that fired only on held-out problems (H1/H2), never on development", ""] + listing(heldout_only) + [
             "", "## Template recognizers (source_candidate), statements matched", "",
             "| recognizer | statements | ids |", "|---|---|---|"] + [
             "| %s | %d | %s |" % (name, len(ids), ", ".join(ids[:10])) for name, ids in data["recognizers"].items()]
    out = path.with_name("summary.md")
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines[:12] + table(sites) + [""] + table(text)))
    print("heldout_only:", len(heldout_only))
    print("recognizers:", {k: len(v) for k, v in data["recognizers"].items()})


if __name__ == "__main__":
    main()
