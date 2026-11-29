"""Local, isolated API pilot on authored development fixtures (not held-out evaluation)."""
import argparse
import json
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend/src"))
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--image", required=True)
parser.add_argument("--output", type=Path, required=True)
args = parser.parse_args()
os.environ["ALGOXRAY_V4_IMAGE"] = args.image
out = args.output.resolve()
out.mkdir(parents=True, exist_ok=False)
os.environ["ALGOXRAY_V4_PACKAGE_STORE"] = str(out / "catalog")
os.environ["ALGOXRAY_V4_PREPARATION_STORE"] = str(out / "prep")
from fastapi import FastAPI
from fastapi.testclient import TestClient
from algoxray.v4_api import router_for
from algoxray.v4_contracts import digest
from algoxray.v4_preparation import PreparationStore
from algoxray.v4_preparation_learning import development_records, export_records

app = FastAPI()
app.include_router(router_for(lambda request: None, "isolated-pilot-token"))
client = TestClient(app)
headers = {"X-AlgoXRay-Token": "isolated-pilot-token"}

def post(path, body, owner=False):
    response = client.post("/api/v4" + path, json=body, headers=headers if owner else {})
    if response.status_code != 200:
        raise AssertionError((response.status_code, response.text))
    return response.json()

def run_problem(name, correct, defective, steps, budget):
    package = json.loads((ROOT / "fixtures" / "v4_catalog" / (name + ".json")).read_text(encoding="utf-8"))
    key = digest(package)
    start = time.monotonic()
    job = post("/preparation/start", {"package_key": key, "wall_seconds": budget, "worker_calls": 160,
               "cases": 35, "mutants": 5, "model_steps": steps}, True)
    while job["status"] in ("queued", "running", "cancelling"):
        time.sleep(1)
        job = post("/preparation/status", {"job_id": job["job_id"]}, True)
    print(json.dumps({"problem": name, "preparation": job, "elapsed_seconds": round(time.monotonic()-start,2)}, ensure_ascii=True), flush=True)
    report = {"job": job}
    if job["status"] != "completed":
        return report
    published = post("/preparation/publish", {"job_id": job["job_id"], "owner_reviewed": True}, True)
    report["published_tests"] = published["prepared_tests"]
    for suffix, source, expected in (("correct", correct, "no_witness_found"), ("defective", defective, "observed_mismatch")):
        started = time.monotonic()
        run = post("/catalog/analyze", {"problem_id": name, "package_key": key, "source": source,
                   "analysis_id": ("a" if suffix=="correct" else "b")*32, "use_ai": False})
        workers = run["run_report"]["workers"]
        row = {"status": run["status"], "expected_status": expected, "search": run.get("search"),
               "elapsed_seconds": round(time.monotonic()-started, 2),
               "worker_calls": len(workers),
               "search_reference_calls": sum(w["stage"]=="search" and w["role"]=="reference" for w in workers),
               "search_student_calls": sum(w["stage"]=="search" and w["role"]=="student" for w in workers)}
        if run.get("witness"):
            row["witness_kind"] = run["witness"]["kind"]
        report[suffix] = row
        print(json.dumps({"problem": name, "solution": suffix, **{k:v for k,v in row.items() if k!="search"}, "prepared_complete": (row["search"] or {}).get("prepared_complete")}, ensure_ascii=True),flush=True)
        assert run["status"] == expected, (name, suffix, row)
        assert row["search_reference_calls"] == 0, row
        if suffix == "correct":
            assert row["search"]["prepared_complete"], row
        assert not any(k in run for k in ("mutants","decisions","reference_source"))
    return report

report = {}
try:
    report["cf4a"] = run_problem("cf4a",
      "n=int(input())\nprint('YES' if n>2 and not n%2 else 'NO')\n",
      "n=int(input())\nprint('YES' if n%2==0 else 'NO')\n", 5, 240)
    (out / "report.json").write_text(json.dumps(report, indent=2, ensure_ascii=True), encoding="utf-8")
    report["cf492b"] = run_problem("cf492b",
      "n,L=map(int,input().split())\na=sorted(map(int,input().split()))\nprint(max(a[0], L-a[-1], max((y-x)/2 for x,y in zip(a,a[1:])) if len(a)>1 else 0))\n",
      "n,L=map(int,input().split())\na=sorted(map(int,input().split()))\nprint(max((y-x)/2 for x,y in zip(a,a[1:])) if len(a)>1 else 0)\n", 6, 300)
finally:
    (out / "report.json").write_text(json.dumps(report, indent=2, ensure_ascii=True), encoding="utf-8")
complete = len(report) == 2 and all(r["job"]["status"] == "completed" and "correct" in r and "defective" in r for r in report.values())
print("pilot completed" if complete else "pilot partial", flush=True)
raise SystemExit(0 if complete else 1)
