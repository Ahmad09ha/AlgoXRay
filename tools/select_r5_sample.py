"""R5: choose 100 Codeforces problems rated 800-1500 and split them 70/30 before any run.

Seeded and reproducible. Excluded: every problem already used anywhere in the
project (journey sets, imported sources, corpora, catalog fixtures), interactive
problems, special-judge problems (tag "*special") and "constructive algorithms"
(usually several valid outputs). Stratified by rating: 800..1500 in steps of 100.

    python tools/select_r5_sample.py --runs D:\\icips-dynamic-runs --output D:\\icips-dynamic-runs\\r5\\selection.json
"""
import argparse
import json
import random
import re
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SEED = 20261205
RATINGS = list(range(800, 1501, 100))
EXCLUDED_TAGS = {"interactive", "*special", "constructive algorithms"}


def used_ids(runs):
    ids = set()
    for folder in [p for p in runs.glob("sources*") if p.is_dir()] + [
            Path(r"D:\icips-deep-preparation\results\corpus40-sources"), Path(r"D:\icips-deep-preparation\results\pilot-candidates")]:
        for f in folder.glob("*.json"):
            ids.add(f.stem.upper())
    sys.path[:0] = [str(ROOT / "backend" / "src"), str(ROOT / "tools")]
    import verify_dynamic_journey as J
    ids |= {pid.upper() for pid in J.ALL_CASES}
    for f in (ROOT / "fixtures" / "v4_catalog").glob("*.json"):
        m = re.fullmatch(r"cf(\d+)([a-z]\d?)", f.stem)
        if m:
            ids.add((m[1] + m[2]).upper())
    return ids


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--runs", type=Path, required=True)
    p.add_argument("--output", type=Path, required=True)
    a = p.parse_args()
    with urllib.request.urlopen("https://codeforces.com/api/problemset.problems", timeout=60) as r:
        data = json.loads(r.read().decode("utf-8"))
    if data.get("status") != "OK":
        raise SystemExit("Codeforces API: " + str(data.get("comment")))
    used = used_ids(a.runs)
    pool = {}
    for q in data["result"]["problems"]:
        pid = "%s%s" % (q.get("contestId"), q.get("index"))
        if (q.get("rating") in RATINGS and q.get("contestId") and pid.upper() not in used
                and not EXCLUDED_TAGS & set(q.get("tags", [])) and q.get("type") == "PROGRAMMING"):
            pool.setdefault(q["rating"], []).append({"id": pid, "rating": q["rating"], "name": q["name"], "tags": q.get("tags", []),
                                                     "url": "https://codeforces.com/problemset/problem/%s/%s" % (q["contestId"], q["index"])})
    rng = random.Random(SEED)
    chosen = []
    for i, rating in enumerate(RATINGS):
        items = sorted(pool[rating], key=lambda x: x["id"])
        chosen += rng.sample(items, 13 if i < 4 else 12)
    order = list(range(len(chosen)))
    rng.shuffle(order)
    heldout = set(order[:30])
    for i, item in enumerate(chosen):
        item["group"] = "H3" if i in heldout else "DEV"
    a.output.parent.mkdir(parents=True, exist_ok=True)
    a.output.write_text(json.dumps({"seed": SEED, "ratings": RATINGS, "excluded_tags": sorted(EXCLUDED_TAGS),
                                    "excluded_used": len(used), "pool": {str(k): len(v) for k, v in pool.items()},
                                    "problems": chosen}, indent=1, ensure_ascii=False), encoding="utf-8")
    print("chosen", len(chosen), "DEV", sum(x["group"] == "DEV" for x in chosen), "H3", sum(x["group"] == "H3" for x in chosen),
          "excluded_used", len(used), "pool", {k: len(v) for k, v in pool.items()})


if __name__ == "__main__":
    main()
