"""Preparation journey tests. All workers are explicit test doubles."""
import copy
import json
import time
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from algoxray import v4_api
from algoxray.v4_contracts import digest
from algoxray.v4_engine import analyze_package
from algoxray.v4_preparation import PreparationLimits, prepare
from algoxray.v4_preparation_jobs import PreparationJobs
from algoxray.v4_run_report import sha

IMAGE = "sha256:" + "b" * 64
ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture
def package():
    return json.loads((ROOT / "fixtures/v4_catalog/cf4a.json").read_text(encoding="utf-8"))


class Planner:
    model = "test-double"
    def propose(self, task, data, schema):
        if task == "preparation_case":
            return {"case": {"w": 6}}
        assert task == "preparation_plan"
        return {"tool": "targeted_case", "target": "general", "reason": "exercise equality and parity"}


def worker_for(package):
    calls = []
    def run(source, stdin, **kwargs):
        calls.append((source, stdin))
        w = int(stdin)
        expected = "YES" if w % 2 == 0 and w >= 4 else "NO"
        actual = expected if source in (package["reference"], "independent-correct") else ("NO" if expected == "YES" else "YES")
        return {"status": "ok", "stdout": actual, "events": [],
                "source_sha256": sha(source), "input_sha256": sha(stdin),
                "image_id": kwargs.get("image", IMAGE), "cleanup_confirmed": True}
    return run, calls


def limits(**kwargs):
    return PreparationLimits(**{"wall_seconds": 60, "worker_calls": 100, "cases": 40,
                                "mutants": 3, "model_steps": 1, **kwargs})


def wait_job(client, job_id, headers):
    for _ in range(200):
        r = client.post("/api/v4/preparation/status", json={"job_id": job_id}, headers=headers)
        assert r.status_code == 200, r.text
        job = r.json()
        if job["status"] not in ("queued", "running", "cancelling"):
            return job
        time.sleep(.025)
    pytest.fail("Preparation did not finish")


def test_resume_reuses_verified_reference_rows(package):
    worker, calls = worker_for(package)
    partial = prepare(package, limits=limits(worker_calls=9), run=worker, image=IMAGE, provider=Planner())
    assert partial["status"] == "partial" and partial["tests"]
    observed = {r["stdin"] for r in partial["tests"]}
    start = len(calls)
    resumed = prepare(package, limits=limits(), run=worker, image=IMAGE, provider=Planner(), resume=partial)
    assert resumed["status"] == "completed"
    assert observed <= {r["stdin"] for r in resumed["tests"]}
    assert all(not (src == package["reference"] and stdin in observed) for src, stdin in calls[start:])
    assert len(resumed["workers"]) >= len(partial["workers"])


def test_prepared_search_uses_student_only_on_pass(package, monkeypatch):
    monkeypatch.setenv("ALGOXRAY_V4_IMAGE", IMAGE)
    worker, calls = worker_for(package)
    artifact = prepare(package, limits=limits(), run=worker, image=IMAGE, provider=Planner())
    start = len(calls)
    result = analyze_package(package, "independent-correct", generator="catalog", prepared=artifact,
                             run=worker, reduce_calls=0, count=1, capture_example=False)
    assert result["status"] == "no_witness_found"
    assert result["search"]["prepared_complete"]
    assert result["search"]["unique_executed"] == len(artifact["extended"])
    assert all(src == "independent-correct" for src, _ in calls[start:])
    assert len(calls[start:]) == len(artifact["extended"])
    assert result["run_report"]["parameters"]["prepared_artifact_sha256"] == digest(artifact)


def test_operator_start_cancel_resume_publish_and_student_search(package, monkeypatch, tmp_path):
    monkeypatch.setenv("ALGOXRAY_V4_PACKAGE_STORE", str(tmp_path / "catalog"))
    monkeypatch.setenv("ALGOXRAY_V4_PREPARATION_STORE", str(tmp_path / "prep"))
    monkeypatch.setenv("ALGOXRAY_V4_IMAGE", IMAGE)
    worker, calls = worker_for(package)

    def runner(p, **kwargs):
        return prepare(p, run=worker, **kwargs)
    monkeypatch.setattr(v4_api, "PreparationJobs", lambda root: PreparationJobs(
        root, runner=runner, provider_factory=Planner, image_factory=lambda: IMAGE))
    actual_analyze = v4_api.analyze_package
    def analyze(p, source, **kwargs):
        return actual_analyze(p, source, run=worker, **{**kwargs, "capture_example": False})
    monkeypatch.setattr(v4_api, "analyze_package", analyze)
    app = FastAPI()
    app.include_router(v4_api.router_for(lambda request: None, "owner-token"))
    client = TestClient(app)
    headers = {"X-AlgoXRay-Token": "owner-token"}
    key = digest(package)
    body = {"package_key": key, "worker_calls": 9, "model_steps": 1}
    assert client.post("/api/v4/preparation/start", json=body).status_code == 403
    response = client.post("/api/v4/preparation/start", json=body, headers=headers)
    assert response.status_code == 200, response.text
    job = wait_job(client, response.json()["job_id"], headers)
    assert job["status"] == "partial"
    assert client.post("/api/v4/preparation/publish", json={"job_id": job["job_id"], "owner_reviewed": True}, headers=headers).status_code == 422
    response = client.post("/api/v4/preparation/start", json={**body, "worker_calls": 100, "resume_job": job["job_id"]}, headers=headers)
    assert response.status_code == 200, response.text
    job = wait_job(client, response.json()["job_id"], headers)
    assert job["status"] == "completed", job
    assert client.post("/api/v4/preparation/status", json={"job_id": job["job_id"]}).status_code == 403
    assert client.post("/api/v4/preparation/publish", json={"job_id": job["job_id"]}, headers=headers).status_code == 403
    response = client.post("/api/v4/preparation/publish", json={"job_id": job["job_id"], "owner_reviewed": True}, headers=headers)
    assert response.status_code == 200, response.text
    start = len(calls)
    response = client.post("/api/v4/catalog/analyze", json={"problem_id": "cf4a", "package_key": key,
                         "source": "independent-correct", "analysis_id": "1"*32, "use_ai": False})
    assert response.status_code == 200, response.text
    result = response.json()
    assert result["status"] == "no_witness_found"
    assert result["search"]["prepared_complete"]
    assert len(calls[start:]) == result["search"]["prepared_planned"]
    assert all(src == "independent-correct" for src, _ in calls[start:])
    assert "mutants" not in result and "decisions" not in result and "reference_source" not in result


def test_model_semantic_edit_requires_execution_witness(package):
    class Semantic:
        model = "test-double"
        def propose(self, task, data, schema):
            if task == "preparation_mutant":
                return {"line": 2, "replacement": "print('NO')", "reason": "reject all valid weights"}
            return {"tool": "semantic_mutation", "target": "general", "reason": "model directed edit"}
    worker, _ = worker_for(package)
    result = prepare(package, limits=limits(mutants=4), run=worker, image=IMAGE, provider=Semantic())
    assert result["status"] == "completed"
    assert any(m["change"] == "model_single_line" and m["status"] == "KILLED_WRONG_ANSWER" for m in result["mutants"])


def test_optional_symbolic_predicate_adapter(package):
    pytest.importorskip("z3")
    from algoxray.v4_preparation_symbolic import proposals
    results = proposals(package, [{"w": 1}, {"w": 2}])
    assert results and all(1 <= x["case"]["w"] <= 100 for x in results)
    assert len({x["case"]["w"] for x in results}) == len(results)
    assert all(x["case"]["w"] not in (1, 2) for x in results)

def test_development_export_is_explicit_and_does_not_approve_training(package, tmp_path):
    from algoxray.v4_preparation_learning import development_records, export_records
    worker, _ = worker_for(package)
    result = prepare(package, limits=limits(), run=worker, image=IMAGE, provider=Planner())
    with pytest.raises(ValueError, match="eligibility"):
        development_records(package, result, image=IMAGE, rights_basis="original fixture code")
    records = development_records(package, result, image=IMAGE, rights_basis="original authored development fixture code",
                                  eligible_development=True)
    assert records["logic_bugs"]
    assert all(row["training_approved"] is False and row["split"] == "development_only" for row in records["logic_bugs"])
    assert records["tool_actions"]
    target = tmp_path / "private-export"
    manifest = export_records(target, records)
    assert (target / "logic_bugs.jsonl").is_file()
    assert (target / "tool_actions.jsonl").is_file()
    assert manifest["record_counts"]["logic_bugs"] == len(records["logic_bugs"])
    with pytest.raises(ValueError, match="already exists"):
        export_records(target, records)

def test_rejected_model_strategy_changes_next_available_tools(package):
    class Recovering:
        model = "test-double"
        def __init__(self):
            self.tools = []
        def propose(self, task, data, schema):
            self.tools.append(data["allowed_tools"])
            if len(self.tools) == 1:
                return {"tool": "targeted_case", "target": "general", "reason": "invalid", "case": {"w": 101}}
            return {"tool": "hypothesis", "target": "general", "reason": "use legal grammar"}
    worker, _ = worker_for(package)
    provider = Recovering()
    result = prepare(package, limits=limits(model_steps=2), run=worker, image=IMAGE, provider=provider)
    assert result["status"] == "completed"
    assert "targeted_case" not in provider.tools[1]
    assert result["quality"]["model_successes"] == 1
    assert result["quality"]["model_errors"] == 1


def test_metamorphic_candidate_uses_independent_reference_outputs():
    package = json.loads((ROOT / "fixtures/v4_catalog/cf492b.json").read_text(encoding="utf-8"))
    class Model:
        model = "test-double"
        def propose(self, task, data, schema):
            return {"tool": "metamorphic_probe", "target": "general", "reason": "check reordering candidate"}
    def worker(source, stdin, **kwargs):
        tokens = list(map(int, stdin.split()))
        n, length, *positions = tokens
        a = sorted(positions)
        radius = max(a[0], length-a[-1], max(((y-x)/2 for x,y in zip(a,a[1:])), default=0))
        return {"status": "ok", "stdout": str(radius if source == package["reference"] else radius+1),
                "image_id": kwargs["image"], "cleanup_confirmed": True,
                "source_sha256": sha(source), "input_sha256": sha(stdin)}
    result = prepare(package, provider=Model(), limits=limits(), run=worker, image=IMAGE)
    assert result["status"] == "completed", result["decisions"]
    relation = result["relations"][0]
    assert relation["reference_observation"] == "accepted"
    assert relation["student_verdict_allowed"] is False
    assert relation["source_test"] in result["core"] and relation["followup_test"] in result["core"]
