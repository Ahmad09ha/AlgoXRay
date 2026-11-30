"""Totals and safety counts over journey result folders (one JSON row per problem)."""
import json
import sys
from pathlib import Path

rows = []
for d in sys.argv[1:]:
    for f in sorted(Path(d).glob("*.json")):
        if f.name != "report.json":
            rows.append(json.loads(f.read_text(encoding="utf-8")))
passed = [r["id"] for r in rows if r.get("status") == "journey_passed"]
illegal = sum((r.get("grammar") or {}).get("illegal_generated", 0) for r in rows)
accepted = sum(len((r.get("grammar") or {}).get("invalid_accepted", [])) for r in rows)
accused = [r["id"] for r in rows if (r.get("student_correct") or {}).get("status") not in (None, "no_witness_found")]
hint = [r["id"] for r in rows if (r.get("hints") or {}).get("fault_line_reached")]
print(json.dumps({"problems": len(rows), "passed": len(passed), "passed_ids": passed, "illegal_generated": illegal,
                  "probes_accepted": accepted, "false_accusations": accused, "hint_at_fault_line": hint,
                  "stops": {r["id"]: (r.get("status"), str(r.get("error", ""))[:160]) for r in rows if r.get("status") != "journey_passed"}},
                 ensure_ascii=False, indent=1))
