"""R6: choose a fresh held-out set H4 (40 Codeforces problems rated 800-1500) before any R6 run.

H3 was inspected during R5 and is development data now, so claims about R6 need problems
nobody has looked at. Same rules as tools/select_r5_sample.py (seeded, stratified by rating,
no interactive / special-judge / constructive problems), and every problem already used in
the project is excluded, including all 100 R5 problems (DEV and H3).

    python tools/select_h4_sample.py --runs D:\\icips-dynamic-runs --output docs/dynamic_engines/H4_SELECTION.json

Rules for H4: nobody reads these statements, drafts or failures until the R6 engine is frozen;
the first run is the reported run; after that H4 becomes development data too.
"""
import argparse
import json
import random
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from select_r5_sample import RATINGS, EXCLUDED_TAGS, used_ids  # noqa: E402

SEED = 20261206
PER_RATING = 5


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--runs", type=Path, required=True)
    p.add_argument("--output", type=Path, required=True)
    # R7: the same rules choose later held-out sets (H5, ...); every earlier set is excluded
    # through the runs\sources* folders (an imported set always has one) and R5_SELECTION.json.
    p.add_argument("--seed", type=int, default=SEED)
    p.add_argument("--group", default="H4")
    a = p.parse_args()
    with urllib.request.urlopen("https://codeforces.com/api/problemset.problems", timeout=60) as r:
        data = json.loads(r.read().decode("utf-8"))
    if data.get("status") != "OK":
        raise SystemExit("Codeforces API: " + str(data.get("comment")))
    used = used_ids(a.runs)
    r5 = json.loads((ROOT / "docs" / "dynamic_engines" / "R5_SELECTION.json").read_text(encoding="utf-8"))
    used |= {q["id"].upper() for q in r5["problems"]}
    pool = {}
    for q in data["result"]["problems"]:
        pid = "%s%s" % (q.get("contestId"), q.get("index"))
        if (q.get("rating") in RATINGS and q.get("contestId") and pid.upper() not in used
                and not EXCLUDED_TAGS & set(q.get("tags", [])) and q.get("type") == "PROGRAMMING"):
            pool.setdefault(q["rating"], []).append({"id": pid, "rating": q["rating"], "name": q["name"], "tags": q.get("tags", []),
                                                     "url": "https://codeforces.com/problemset/problem/%s/%s" % (q["contestId"], q["index"]),
                                                     "group": a.group})
    for extra in sorted((ROOT / "docs" / "dynamic_engines").glob("H*_SELECTION.json")):
        used |= {q["id"].upper() for q in json.loads(extra.read_text(encoding="utf-8"))["problems"]}
    for rating in pool:
        pool[rating] = [q for q in pool[rating] if q["id"].upper() not in used]
    rng = random.Random(a.seed)
    chosen = []
    for rating in RATINGS:
        chosen += rng.sample(sorted(pool[rating], key=lambda x: x["id"]), PER_RATING)
    rng.shuffle(chosen)
    a.output.parent.mkdir(parents=True, exist_ok=True)
    a.output.write_text(json.dumps({"seed": a.seed, "group": a.group, "ratings": RATINGS, "per_rating": PER_RATING, "excluded_tags": sorted(EXCLUDED_TAGS),
                                    "excluded_used": len(used), "pool": {str(k): len(v) for k, v in pool.items()},
                                    "problems": chosen}, indent=1, ensure_ascii=False), encoding="utf-8")
    print("chosen", len(chosen), "excluded_used", len(used))


if __name__ == "__main__":
    main()
