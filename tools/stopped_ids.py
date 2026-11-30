"""Print the held-out ids whose journey stopped at understanding (space separated)."""
import json
import sys
from pathlib import Path

STOPPED = ("authoring_failed", "draft_needs_review")
ids = []
for d in sys.argv[1:]:
    for f in sorted(Path(d).glob("*.json")):
        if f.name == "report.json":
            continue
        row = json.loads(f.read_text(encoding="utf-8"))
        if row.get("status") in STOPPED and not str(row.get("error", "")).startswith("formula_not_transcribed"):
            ids.append(row["id"])
print(" ".join(ids))
