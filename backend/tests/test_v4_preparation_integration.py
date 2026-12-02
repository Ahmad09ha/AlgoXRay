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

    from algoxray.v4_repair import verify_repair
    monkeypatch.setattr(v4_api, "verify_repair", lambda *args, **kwargs: verify_repair(*args, run=worker, **kwargs))
    recheck = {"problem_id": "cf4a", "package_key": key, "mode": "trace", "source": "known-wrong",
               "stdin": "4\n", "candidate": "independent-correct", "analysis_id": "2"*32,
               "prepared_artifact_sha256": result["search"]["prepared_artifact_sha256"]}
    response = client.post("/api/v4/catalog/recheck", json=recheck)
    assert response.status_code == 200, response.text
    checked = response.json()
    assert checked["status"] == "passed_named_tests"
    assert checked["prepared_artifact_sha256"] == recheck["prepared_artifact_sha256"]
    assert checked["prepared_planned"] == result["search"]["prepared_planned"]
    assert len([r for r in checked["checks"] if "prepared_regression" in r["labels"]]) == checked["prepared_planned"]
    private = [r for r in checked["checks"] if r["kind"] == "prepared_regression"]
    assert private and all(not {"case", "expected", "actual"}.intersection(row) for row in private)
    response = client.post("/api/v4/catalog/recheck", json={**recheck, "prepared_artifact_sha256":"8"*64})
    assert response.status_code == 422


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

def test_weighted_suite_covers_confirmed_mutants_and_preserves_controls():
    from algoxray.v4_preparation_suite import select_suite
    rows = [
        {"id": "control", "level": "published", "mandatory": True, "stdin": "0\n"},
        {"id": "early", "level": "varied", "mandatory": False, "stdin": "1\n"},
        {"id": "old_a", "level": "varied", "mandatory": False, "stdin": "2\n" * 500},
        {"id": "old_b", "level": "varied", "mandatory": False, "stdin": "3\n" * 500},
        {"id": "both", "level": "varied", "mandatory": False, "stdin": "4\n"},
    ]
    mutants = [{"id": mid, "status": "KILLED_WRONG_ANSWER"} for mid in ("a", "b")]
    matrix = [{"test_id": t, "mutant_id": m, "outcome": "wrong_answer", "reproduced": True}
              for t, m in [("old_a", "a"), ("old_b", "b"), ("both", "a"), ("both", "b")]]
    matrix.append({"test_id": "control", "mutant_id": "a", "outcome": "wrong_answer", "reproduced": False})
    result = select_suite(rows, mutants, matrix, [], ("published", "varied"))
    assert result["core"] == ["control", "early", "both"]
    assert result["extended"] == [row["id"] for row in rows]
    assert result["confirmed_mutants"] == result["covered_confirmed_mutants"] == 2
    assert result["unknown_pairs"] == 6
    assert result["core_input_bytes"] < result["extended_input_bytes"]


def test_matrix_expansion_budget_and_tampering(package):
    from algoxray.v4_preparation import validate_artifact
    worker, _ = worker_for(package)
    artifact = prepare(package, limits=limits(matrix_calls=60), run=worker, image=IMAGE, provider=Planner())
    q = artifact["quality"]
    assert artifact["status"] == "completed"
    assert 0 < q["matrix_extra_calls"] <= 60
    assert q["resolved_pairs"] > q["confirmed_wrong_answer_mutants"]
    assert q["resolved_pairs"] <= q["possible_pairs"]
    assert q["known_mutants_preserved"] == q["confirmed_wrong_answer_mutants"]
    validate_artifact(package, artifact, IMAGE)
    edited = copy.deepcopy(artifact)
    edited["suite_selection"]["unknown_pairs"] += 1
    with pytest.raises(ValueError, match="selection"):
        validate_artifact(package, edited, IMAGE)
    edited = copy.deepcopy(artifact)
    observation = next(o for o in edited["observations"] if o.get("reproduced"))
    observation["actual"] = next(r["expected"] for r in edited["tests"] if r["id"] == observation["test_id"])
    with pytest.raises(ValueError, match="does not disagree"):
        validate_artifact(package, edited, IMAGE)
    small = prepare(package, limits=limits(matrix_calls=1), run=worker, image=IMAGE, provider=Planner())
    assert small["status"] == "completed"
    assert small["quality"]["matrix_extra_calls"] == 0
    assert small["quality"]["matrix_stop"] == "matrix_worker_budget"


def test_reviewed_knowledge_retrieves_only_other_group_and_withdraws(package, tmp_path):
    from algoxray.v4_preparation_knowledge import KnowledgeStore
    worker, _ = worker_for(package)
    artifact = prepare(package, limits=limits(), run=worker, image=IMAGE, provider=Planner())
    store = KnowledgeStore(tmp_path / "knowledge")
    other = copy.deepcopy(package)
    other["manifest"]["id"] = "different_dev_group"
    other["catalog"]["url"] = ""
    assert store.retrieve(other)["reviewed_observations"] == []
    with pytest.raises(ValueError, match="Explicit"):
        store.approve(package, artifact, image=IMAGE, owner_reviewed=False, eligible_development=True,
                      rights_basis="Private original authored fixture; development only")
    reason = "Original authored fixture; private development use only"
    evidence_id = store.approve(package, artifact, image=IMAGE, owner_reviewed=True, eligible_development=True, rights_basis=reason)
    assert store.approve(package, artifact, image=IMAGE, owner_reviewed=True, eligible_development=True, rights_basis=reason) == evidence_id
    assert store.retrieve(package)["reviewed_observations"] == []
    retrieved = store.retrieve(other)["reviewed_observations"]
    assert [row["evidence_id"] for row in retrieved] == [evidence_id]
    assert reason not in json.dumps(retrieved) and package["reference"] not in json.dumps(retrieved)
    class Recording(Planner):
        def __init__(self):
            self.context = None
        def propose(self, task, data, schema):
            if task == "preparation_plan":
                self.context = data["retrieved_knowledge"]
            return super().propose(task, data, schema)
    other_worker, _ = worker_for(other)
    model = Recording()
    result = prepare(other, limits=limits(), run=other_worker, image=IMAGE, provider=model, knowledge_context=store.retrieve(other))
    assert result["quality"]["knowledge_records"] == 1
    assert model.context["reviewed_observations"][0]["evidence_id"] == evidence_id
    assert result["decisions"][0]["knowledge_ids"] == [evidence_id]
    store.revoke(evidence_id)
    assert store.retrieve(other)["reviewed_observations"] == []
    with pytest.raises(ValueError, match="revoked"):
        store.approve(package, artifact, image=IMAGE, owner_reviewed=True, eligible_development=True, rights_basis=reason)


def sort_contract_package():
    return {
        "manifest": {"id": "dev_sort_contract", "title": "Development sorting contract",
                     "statement": "Sort n integers in ascending order, preserving multiplicities.",
                     "fields": [{"name": "n", "kind": "int", "min": 1, "max": 8},
                                {"name": "a", "kind": "ints", "min": -10, "max": 10, "length_from": "n"}],
                     "lines": [["n"], ["a"]], "output": "tokens"},
        "reference": "n=int(input())\na=list(map(int,input().split()))\nprint(*sorted(a))\n",
        "controls": [{"case": {"n": 3, "a": [3, -2, 1]}, "expected": "-2 1 3", "origin": "independent_calculation"},
                     {"case": {"n": 2, "a": [1, 1]}, "expected": "1 1", "origin": "independent_calculation"}],
        "catalog": {"version": 1, "url": "", "reference_language": "python", "reference_origin": "Original development test fixture",
                    "trust_basis": "development_reference", "visualization": "execution"},
        "test_plan": {"version": 1, "patterns": {"a": ["duplicate", "ascending", "descending"]}},
        "logic_contract": {"version": 1, "source_basis": "Original task definition reviewed for development.",
                           "properties": [{"id": "sort", "kind": "sorted_integer_multiset", "field": "a"}],
                           "relations": [{"id": "reverse", "kind": "reverse_list_same_output", "field": "a"},
                                         {"id": "sort_input", "kind": "sort_list_same_output", "field": "a"},
                                         {"id": "translate", "kind": "translate_list_integer_output", "field": "a", "offset": -2},
                                         {"id": "scale", "kind": "scale_list_integer_output", "field": "a", "factor": 2}]}
    }


def test_reviewed_logic_properties_and_relations_are_verified():
    from algoxray.v4_preparation import validate_artifact
    from algoxray.v4_contracts import validate_package
    from algoxray.v4_preparation_properties import property_observations
    package = sort_contract_package()
    validate_package(package)
    class Model:
        model = "test-double"
        def propose(self, task, data, schema):
            return {"tool": "targeted_case", "target": "general", "reason": "Duplicates", "case": {"n": 3, "a": [2, 2, -1]}}
    def worker(source, stdin, **kwargs):
        values = list(map(int, stdin.split()))[1:]
        actual = sorted(values) if source == package["reference"] else values
        return {"status": "ok", "stdout": " ".join(map(str, actual)), "events": [],
                "image_id": kwargs.get("image", IMAGE), "cleanup_confirmed": True,
                "source_sha256": sha(source), "input_sha256": sha(stdin)}
    result = prepare(package, provider=Model(), limits=limits(worker_calls=180), run=worker, image=IMAGE)
    assert result["status"] == "completed", result["stop_reason"]
    assert result["quality"]["reviewed_property_observations"] == len(result["tests"])
    assert result["quality"]["reviewed_relation_observations"] >= 2
    assert {"sort_input", "translate"} <= {row["rule_id"] for row in result["relations"]}
    assert all(r["authority"] == "owner_reviewed_logic_contract" for r in result["relations"])
    assert all(r["reference_observation"] == "accepted" for r in result["relations"])
    assert all(not r["student_verdict_allowed"] for r in result["relations"])
    validate_artifact(package, result, IMAGE)
    assert property_observations(package, {"n": 3, "a": [2,2,-1]}, "-1 2")[0]["status"] == "violated"
    bad = copy.deepcopy(package)
    bad["controls"][0]["expected"] = "3 -2 1"
    with pytest.raises(ValueError, match="Control violates"):
        validate_package(bad)
    def broken_reference(source, stdin, **kwargs):
        result = worker(source, stdin, **kwargs)
        if stdin.split()[0] == "1":
            result["stdout"] = "999"
        return result
    partial = prepare(package, provider=Model(), limits=limits(), run=broken_reference, image=IMAGE)
    assert partial["status"] == "partial" and partial["stop_reason"] == "oracle_unavailable"

def test_trace_alignment_observes_only_compatible_complete_traces():
    from algoxray.v4_trace_comparison import compare_traces
    def event(event_id, line, x):
        return {"kind": "line", "line": line, "event_id": event_id, "frame_id": "frame", "function": "<module>", "locals": x}
    student = {"trace_status": "complete", "events": [event("s1", 1, {}), event("s2", 2, {"x": 2})]}
    reference = {"trace_status": "complete", "events": [event("r1", 1, {}), event("r2", 2, {"x": 1})]}
    result = compare_traces("x=2\nprint(x)\n", "x=1\nprint(x)\n", student, reference)
    assert result["status"] == "observed_scalar_divergence"
    assert result["student_event_id"] == "s2" and result["shared_variables"] == ["x"]
    assert result["causal_verified"] is False and "r2" not in json.dumps(result)
    assert compare_traces("x=2\nprint(x)\n", "print(1)\n", student, reference)["status"] == "incomparable"
    assert compare_traces("x=2\nprint(x)\n", "x=1\nprint(x)\n", student, {**reference, "trace_status": "truncated"})["status"] == "incomparable"


def test_prepared_publication_rejects_late_results_and_can_roll_back(package, tmp_path):
    from algoxray.v4_catalog import Catalog
    from algoxray.v4_contracts import PackageStore

    catalog = Catalog(PackageStore(tmp_path / "catalog"))
    key = digest(package)
    initial = catalog.publication("cf4a")["revision"]
    first = "1" * 64
    second = "2" * 64
    assert catalog.publish(key, True, prepared_key=first, expected_revision=initial)["publication_revision"] == 1
    pinned, pinned_suite = catalog.resolve("cf4a", key)
    assert digest(pinned) == key and pinned_suite == first
    repeated = catalog.publish(key, True, prepared_key=first, expected_revision=initial)
    assert repeated["publication_revision"] == 1
    with pytest.raises(ValueError, match="publication changed"):
        catalog.publish(key, True, prepared_key=second, expected_revision=initial)
    catalog.publish(key, True, prepared_key=second, expected_revision=1)
    assert catalog.resolve("cf4a", key)[1] == second
    assert catalog.resolve("cf4a", key, prepared_key=first)[1] == first
    assert pinned_suite == first

    def stale(*_):
        raise ValueError("Prepared artifact environment changed")
    with pytest.raises(ValueError, match="environment changed"):
        catalog.rollback("cf4a", key, first, 2, stale)
    assert catalog.resolve("cf4a", key)[1] == second
    rollback = catalog.rollback("cf4a", key, first, 2, lambda p, k: (p, k))
    assert rollback["publication_revision"] == 3
    assert catalog.resolve("cf4a", key)[1] == first
    with pytest.raises(ValueError, match="publication changed"):
        catalog.rollback("cf4a", key, second, 2, lambda p, k: (p, k))


def test_cancel_wins_over_worker_completion(package, tmp_path):
    from threading import Event

    worker, _ = worker_for(package)
    completed = prepare(package, limits=limits(), run=worker, image=IMAGE, provider=Planner())
    ready, release = Event(), Event()

    def runner(_, **kwargs):
        ready.set()
        assert release.wait(3)
        return completed

    jobs = PreparationJobs(tmp_path, runner=runner, image_factory=lambda: IMAGE, provider_factory=Planner)
    original = jobs.start(package, limits(), 2026)
    assert ready.wait(3)
    assert jobs.start(package, limits(), 2026)["job_id"] == original["job_id"]
    with pytest.raises(ValueError, match="Another"):
        jobs.start(package, limits(model_steps=2), 2026)
    jobs.cancel(original["job_id"])
    release.set()
    for _ in range(200):
        status = jobs.status(original["job_id"])
        if status["status"] == "cancelled":
            break
        time.sleep(.01)
    assert status["status"] == "cancelled"
    assert "preparation_incomplete" in status["readiness"]["blocking"]
    assert status["resumable"]
    assert jobs.cancel(original["job_id"])["status"] == "cancelled"


def test_research_policies_keep_oracle_and_core_scope(package, monkeypatch):
    from algoxray.v4_preparation_jobs import publication_readiness

    monkeypatch.setenv("ALGOXRAY_V4_IMAGE", IMAGE)
    worker, calls = worker_for(package)
    fixed = prepare(package, limits=limits(), image=IMAGE, run=worker, policy="fixed")
    assert fixed["status"] == "completed" and fixed["quality"]["model_successes"] == 0
    assert "local_planning_incomplete" in publication_readiness(package, fixed)["blocking"]

    class BlindPlanner(Planner):
        def propose(self, task, data, schema):
            if task == "preparation_plan":
                assert data["survivors"] == [] and data["mutant_slots"] == 0
                assert "semantic_mutation" not in data["allowed_tools"]
                assert "hypothesis_target" not in data["allowed_tools"]
            return super().propose(task, data, schema)

    blind = prepare(package, limits=limits(matrix_calls=12), image=IMAGE, run=worker,
                    provider=BlindPlanner(), policy="without_mutation_feedback")
    assert blind["status"] == "completed"
    assert all(d["new_kills"] == 0 for d in blind["decisions"])
    assert blind["observations"]
    # Workers run the reference, its mutants, or the fixed DE-21 context probe
    # (a constant program that receives the reference as data).
    from algoxray.v4_context_tests import PROBE_SOURCE
    assert all(o["source_sha256"] in {sha(package["reference"]), sha(PROBE_SOURCE), *(m["id"] for m in blind["mutants"])}
               for o in blind["workers"])
    start = len(calls)
    result = analyze_package(package, "independent-correct", generator="catalog", prepared=blind,
                             prepared_suite="core", run=worker, reduce_calls=0)
    assert result["search"]["prepared_suite"] == "core"
    assert result["search"]["prepared_complete"]
    assert len(calls[start:]) == result["search"]["prepared_planned"] == len(blind["core"])


def test_interrupted_job_can_restart_before_first_checkpoint(package, tmp_path):
    from algoxray.v4_preparation_jobs import atomic_json

    worker, _ = worker_for(package)
    jobs = PreparationJobs(tmp_path, runner=lambda p, **options: prepare(p, run=worker, **options),
                           image_factory=lambda: IMAGE, provider_factory=Planner)
    key = "f" * 32
    atomic_json(jobs._path(key), {"status": "queued", "package_key": digest(package), "seed": 2026})
    assert jobs.status(key)["stop_reason"] == "process_interrupted"
    resumed = jobs.start(package, limits(), 2026, resume_job=key)
    assert resumed["job_id"] != key
    for _ in range(200):
        status = jobs.status(resumed["job_id"])
        if status["status"] not in ("queued", "running"):
            break
        time.sleep(.01)
    assert status["status"] == "completed"


def test_trace_tables_require_same_frame_complete_changed_collection():
    from algoxray.v4_catalog_diagrams import diagram_choices, trace_tables

    def event(frame, values):
        return {"frame_id": frame, "function": "solve", "locals": values}

    events = [
        event("F1", {"dp": [[0, 0], [0, 0]], "large": {"kind": "list", "items": [0], "size": 25, "truncated": True}}),
        event("F2", {"dp": [[1, 0], [0, 0]]}),
        event("F1", {"dp": [[0, 2], [0, 0]], "large": {"kind": "list", "items": [2], "size": 25, "truncated": True}}),
        event("F1", {"dp": [[0, 2], [0]]}),
    ]
    tables = trace_tables(events)
    assert tables == [{"name": "dp", "frame_id": "F1", "function": "solve", "layout": "matrix", "observed_changes": 1}]
    witness = {"student": {"events": events}}
    assert diagram_choices(None, witness, tables) == ["trace_table"]
    assert not diagram_choices(None, witness)


def test_reference_runtime_uses_only_uninstrumented_guest_clock(package):
    worker, _ = worker_for(package)

    def measured(source, stdin, **kwargs):
        result = worker(source, stdin, **kwargs)
        return {**result, "profile": {"method": "uninstrumented_execution",
                                      "execution_wall_ns": 250_000, "execution_cpu_ns": 230_000},
                "elapsed_ms": 50}

    artifact = prepare(package, limits=limits(), image=IMAGE, run=measured, provider=Planner())
    timing = artifact["quality"]["reference_performance"]
    assert timing["measured_cases"] == len(artifact["tests"])
    assert timing["samples"] == 2 * len(artifact["tests"])
    assert timing["median_case_wall_ms"] == timing["slowest_case_wall_ms"] == .25


def test_prepared_repair_detects_candidate_regression_using_saved_oracle(package, monkeypatch):
    from algoxray.v4_repair import verify_repair

    monkeypatch.setenv("ALGOXRAY_V4_IMAGE", IMAGE)
    worker, calls = worker_for(package)
    prepared = prepare(package, limits=limits(), image=IMAGE, run=worker, provider=Planner())
    regression = next(row for row in prepared["tests"] if row["case"] == {"w": 6})

    def run(source, stdin, **options):
        result = worker(source, stdin, **options)
        if source == "partial-fix" and stdin != regression["stdin"]:
            result["stdout"] = "YES" if int(stdin) >= 4 and int(stdin) % 2 == 0 else "NO"
        return result

    start = len(calls)
    result = verify_repair(package, "known-wrong", "partial-fix", {"w": 4}, run=run, prepared=prepared)
    assert result["status"] == "not_passed_or_inconclusive"
    assert any(row["case"] == {"w": 6} and row["status"] == "not_passed" for row in result["checks"])
    assert (package["reference"], regression["stdin"]) not in calls[start:]


@pytest.mark.parametrize(("kind", "accepted", "rejected"),
                         [("minimum_integer", "-4", "7"), ("maximum_integer", "7", "-4"),
                          ("integer_in_input", "2", "3")])
def test_reviewed_scalar_output_from_list(kind, accepted, rejected):
    from algoxray.v4_preparation_properties import property_observations

    package = sort_contract_package()
    package["logic_contract"]["properties"] = [{"id": "scalar", "kind": kind, "field": "a"}]
    case = {"n": 3, "a": [7, -4, 2]}
    assert property_observations(package, case, accepted)[0]["status"] == "satisfied"
    assert property_observations(package, case, rejected)[0]["status"] == "violated"

def test_quality_driven_repeated_words_and_resume(package):
    from algoxray.v4_contracts import parse_stdin
    from algoxray.v4_intake import prepare_problem
    from algoxray.v4_preparation_structured import word_boundary_cases
    statement="Read a count 1 to 100, then that many lowercase words of length 1 to 100. Abbreviate words longer than 10."
    m={"schema_version":2,"id":"word_quality","title":"Word lengths","statement":statement,
       "fields":[{"name":"word","kind":"word","min":1,"max":100,"alphabet":"abcdefghijklmnopqrstuvwxyz"}],
       "lines":[["word"]],"repeat":{"min":1,"max":100},"output":"tokens"}
    source="n=int(input())\nfor _ in range(n):\n    w=input()\n    print(w if len(w)<=10 else w[0]+str(len(w)-2)+w[-1])\n"
    sample="4\nword\nlocalization\ninternationalization\nabcdefghijk\n"
    expected="word\nl10n\ni18n\na9k"
    intake=prepare_problem("text",text=statement,samples=[{"stdin":sample,"stdout":expected}])["intake"]
    intake.update(kind="codeforces",source_url="https://codeforces.com/problemset/problem/71/A")
    package.update(manifest=m,reference=source,intake=intake,controls=[
        {"case":parse_stdin(m,sample),"expected":expected,"origin":"owner_reviewed"},
        {"case":parse_stdin(m,"1\na\n"),"expected":"a","origin":"owner_reviewed"}],
        test_plan={"version":1,"patterns":{}})
    package["catalog"]["url"]=intake["source_url"]
    cases=word_boundary_cases(package,2026)
    sizes={len(body["word"]) for case in cases for body in case["case"]["cases"]}
    assert {1,2,9,10,11,99,100}<=sizes
    class WordPlanner:
        model="test-double"
        def propose(self, task, data, schema):
            assert task=="preparation_plan"
            assert "quality_gaps" in data
            return {"tool":"targeted_case","target":"general","reason":"repeat known case","case":parse_stdin(m,sample)}
    def worker(source_arg,stdin,**kwargs):
        words=stdin.split()[1:]
        result="\n".join(w if len(w)<=10 else w[0]+str(len(w)-2)+w[-1] for w in words)
        if source_arg!=source:result="wrong"
        return {"status":"ok","stdout":result,"source_sha256":sha(source_arg),"input_sha256":sha(stdin),
                "image_id":kwargs["image"],"cleanup_confirmed":True}
    opts=limits(worker_calls=256,cases=40,mutants=6,model_steps=3,matrix_calls=256)
    a=prepare(package,limits=opts,run=worker,image=IMAGE,provider=WordPlanner())
    q=a["quality"]
    assert a["status"]=="completed"
    assert all(q["coverage_levels"].values()),q
    assert q["levels"]["minimum"]==0 and q["coverage_levels"]["minimum"]>=1
    assert q["confirmed_wrong_answer_mutants"]==6
    assert q["matrix_unknown_pairs"]==0
    assert q["no_progress_model_actions"]==1
    assert q["model_errors"]==2 # Repeated stale tool choices are rejected after first no-progress action.
    assert q["productive_model_actions"]==0
    assert q["relation_candidates"]==1
    assert all(r["student_verdict_allowed"] is False for r in a["relations"])
    assert any(r["level"]=="published" and r["origin"]=="published" for r in a["tests"])
    assert len(a["workers"])<=opts.worker_calls
    b=prepare(package,limits=opts,run=worker,image=IMAGE,provider=WordPlanner(),resume=a)
    assert b["quality"]["matrix_unknown_pairs"]==0
    assert b["quality"]["duplicate"]-q["duplicate"]<=opts.model_steps
    assert len(b["relations"])==len(a["relations"])
    assert {r["id"] for r in a["tests"]}<={r["id"] for r in b["tests"]}


def binary_quality_package(package, order_sensitive=False):
    p=copy.deepcopy(package)
    fields=[{"name":x,"kind":"int","min":0,"max":1} for x in ("a","b","c")]
    m={"schema_version":2,"id":"binary_quality_order" if order_sensitive else "binary_quality_sum",
       "title":"Binary test","statement":"Read n triples of binary integers and compute a result.",
       "fields":fields,"lines":[["a","b","c"]],"repeat":{"min":1,"max":8},"output":"tokens"}
    source=("n=int(input())\na=0\nfor i in range(n):\n    votes=list(map(int,input().split()))\n"
            +("    if i==0:\n        a=sum(votes)\n" if order_sensitive else "    a += sum(votes)>=2\n")+"print(a)\n")
    from algoxray.v4_contracts import parse_stdin
    controls=[("1\n0 0 0\n","0"),("2\n0 0 0\n1 1 1\n","0" if order_sensitive else "1")]
    p.update(manifest=m,reference=source,controls=[{"case":parse_stdin(m,x),"expected":y,"origin":"owner_reviewed"} for x,y in controls],test_plan={"version":1,"patterns":{}})
    p["catalog"]["url"]=""
    def worker(src,stdin,**kwargs):
        rows=[list(map(int,line.split())) for line in stdin.strip().splitlines()[1:]]
        value=sum(rows[0]) if order_sensitive else sum(sum(r)>=2 for r in rows)
        # This explicitly artificial mutant result is not an evaluation of
        # real mutation effectiveness; it tests orchestration/evidence only.
        if src!=source:value+=1
        return {"status":"ok","stdout":str(value),"source_sha256":sha(src),"input_sha256":sha(stdin),
                "image_id":kwargs["image"],"cleanup_confirmed":True}
    return p,worker

def test_overlapping_boundary_coverage_finite_bodies_and_relation_evidence(package):
    from algoxray.v4_preparation import validate_artifact
    from algoxray.v4_preparation_quality import finite_coverage
    p,worker=binary_quality_package(package)
    class FinitePlanner:
        model="test-double"
        def propose(self,task,data,schema):
            assert "finite_body_coverage" in data and "current_run_observations" in data
            assert len(data["seen_input_ids"])==len(set(data["seen_input_ids"]))
            return {"tool":"boundary","target":"general","reason":"additional mixed cases","level":"varied"}
    opts=PreparationLimits(worker_calls=256,cases=32,mutants=4,model_steps=1,matrix_calls=220)
    a=prepare(p,limits=opts,run=worker,image=IMAGE,provider=FinitePlanner())
    q=a["quality"]
    assert a["status"]=="completed",a["stop_reason"]
    assert q["levels"]["minimum"]==0 and q["coverage_levels"]["minimum"]>=1
    assert q["finite_body_coverage"]["covered"]==q["finite_body_coverage"]["isolated"]==8
    assert not q["finite_body_coverage"]["missing"]
    assert q["relation_observations"]["supported_on_observed_pair"]==3
    assert {r["kind"] for r in a["relations"]}>={"reverse_rows_aggregate_invariant","swap_binary_columns_invariant","append_row_additive"}
    assert all(r["student_verdict_allowed"] is False for r in a["relations"])
    assert len(a["workers"])<=opts.worker_calls
    assert len({r["id"] for r in a["tests"]})==len(a["tests"])
    validate_artifact(p,a,IMAGE)
    corrupt=copy.deepcopy(a);corrupt["quality"]["coverage_levels"]["minimum"]=999
    with pytest.raises(ValueError,match="coverage"):validate_artifact(p,corrupt,IMAGE)
    corrupt=copy.deepcopy(a);corrupt["relations"][0]["reference_observation"]="rejected"
    with pytest.raises(ValueError,match="relation"):validate_artifact(p,corrupt,IMAGE)
    assert finite_coverage(p["manifest"],a["tests"])==q["finite_body_coverage"]

def test_aggregate_relation_can_be_falsified_and_never_becomes_verdict(package):
    from algoxray.v4_preparation import validate_artifact
    p,worker=binary_quality_package(package,order_sensitive=True)
    class FinitePlanner:
        model="test-double"
        def propose(self,task,data,schema):
            return {"tool":"boundary","target":"general","reason":"vary input","level":"varied"}
    a=prepare(p,limits=PreparationLimits(worker_calls=256,cases=32,mutants=4,model_steps=1,matrix_calls=220),
              run=worker,image=IMAGE,provider=FinitePlanner())
    relation=next(r for r in a["relations"] if r["kind"]=="reverse_rows_aggregate_invariant")
    assert relation["reference_observation"]=="rejected"
    assert relation["authority"]=="unreviewed_candidate" and relation["student_verdict_allowed"] is False
    assert a["quality"]["relation_observations"]["falsified_on_observed_pair"]>=1
    validate_artifact(p,a,IMAGE)

def test_finite_text_domain_coverage_is_distinct_from_sequence_exhaustiveness():
    from algoxray.v4_preparation_quality import finite_cases,finite_coverage,coverage
    m={"fields":[{"name":"op","kind":"word","min":3,"max":3,"choices":["++X","X++","--X","X--"]}],
       "repeat":{"min":1,"max":150},"output":"tokens"}
    rows=[{"level":"published","case":{"t":1,"cases":[{"op":"++X"}]}}]
    assert coverage(m,rows)["minimum"]==1
    cases=list(finite_cases(m,rows))
    rows.extend({"level":"varied","case":c} for c in cases)
    q=finite_coverage(m,rows)
    assert q["possible"]==q["covered"]==q["isolated"]==4
    assert "not complete sequences" in q["scope"]

def test_reviewed_knowledge_quality_is_bounded_and_does_not_forward_raw_values():
    from algoxray.v4_preparation_knowledge import sanitized_quality
    q=sanitized_quality({"quality_summary":{"finite_body":{"possible":8,"covered":8,"missing":[{"secret":"input"}]},
         "relations":{"supported_on_observed_pair":2,"falsified_on_observed_pair":1,"unexpected":"raw"},
         "mutation_families":{"initialization":{"proposed":1,"confirmed":1},"comparison":{"proposed":2,"confirmed":1},"raw_source":{"proposed":2,"confirmed":1}}}})
    assert q["finite_body"]=={"possible":8,"covered":8}
    assert q["relations"]=={"supported_on_observed_pair":2,"falsified_on_observed_pair":1}
    assert q["mutation_families"]=={"initialization":{"proposed":1,"confirmed":1},"comparison":{"proposed":2,"confirmed":1}}


def test_mutation_families_include_initialization_membership_and_omission():
    from algoxray.v4_preparation import mutation_candidates
    source="n=int(input())\na=0\nfor _ in range(n):\n    s=input()\n    a+=1 if '+' in s else -1\nprint(a)\n"
    candidates=mutation_candidates(source,12)
    assert {"initialization","membership_position"}<={m["family"] for m in candidates}
    assert any(m["family"]=="initialization" and "a = 1" in m["source"] for m in candidates)
    source="n=int(input())\na=0\nfor _ in range(n):\n    a+=sum(map(int,input().split()))>=2\nprint(a)\n"
    assert any(m["family"]=="aggregation_omission" for m in mutation_candidates(source,12))

def test_duplicate_resample_reuses_model_tool_without_reexecuting_known_oracle(package,monkeypatch):
    from algoxray import v4_preparation
    worker,calls=worker_for(package)
    invocations=[]
    def resample(p,decision,rng):
        invocations.append(decision["tool"])
        yield {"w":8 if len(invocations)==1 else 37},"varied",2026
    monkeypatch.setattr(v4_preparation,"_model_candidates",resample)
    class Boundary:
        model="test-double"
        def propose(self,task,context,schema):
            return {"tool":"boundary","level":"varied","target":"general","reason":"different case"}
    a=prepare(package,limits=PreparationLimits(worker_calls=100,cases=20,mutants=2,model_steps=1),
              run=worker,image=IMAGE,provider=Boundary())
    assert len(invocations)==2 and all(t=="boundary" for t in invocations)
    assert a["quality"]["dedup_recovered_actions"]==1
    assert a["quality"]["dedup_resamples"]==1
    assert a["quality"]["duplicate"]==1
    assert sum(src==package["reference"] and stdin.strip()=="8" for src,stdin in calls)==2
    assert len({r["id"] for r in a["tests"]})==len(a["tests"])


def test_legacy_replay_requires_exact_current_oracle_certificate(package,tmp_path,monkeypatch):
    from algoxray.v4_preparation import validate_artifact,LEVELS
    from algoxray.v4_preparation_compatibility import revalidate,certificate_path
    from algoxray.v4_preparation_suite import select_suite
    from algoxray.v4_preparation_jobs import PreparationJobs
    monkeypatch.setenv("ALGOXRAY_V4_PREPARATION_STORE",str(tmp_path))
    monkeypatch.setenv("ALGOXRAY_V4_IMAGE",IMAGE)
    worker,calls=worker_for(package)
    artifact=prepare(package,limits=limits(),run=worker,image=IMAGE,provider=Planner())
    artifact["engine_revision"]="a"*64
    artifact["quality"].pop("coverage_levels")
    artifact["quality"].pop("finite_body_coverage")
    selection=select_suite(artifact["tests"],artifact["mutants"],artifact["observations"],artifact["relations"],LEVELS)
    artifact.update(suite_selection=selection,core=selection["core"],extended=selection["extended"])
    before=copy.deepcopy(artifact)
    with pytest.raises(ValueError,match="revalidation"):
        validate_artifact(package,artifact,IMAGE,allow_legacy_replay=True)
    start=len(calls)
    c=revalidate(package,artifact,IMAGE,tmp_path,run=worker)
    assert artifact==before and len(c["observations"])==len(artifact["tests"])
    assert len(calls)-start==2*len(artifact["tests"])
    assert revalidate(package,artifact,IMAGE,tmp_path,run=lambda *a,**k:pytest.fail("unnecessary rerun"))==c
    assert validate_artifact(package,artifact,IMAGE,allow_legacy_replay=True)==artifact
    jobs=PreparationJobs(tmp_path,image_factory=lambda:IMAGE)
    key=jobs.store.save(artifact)
    assert jobs.artifact_for(package,key,allow_legacy_replay=True)==artifact
    with pytest.raises(ValueError,match="environment"):
        jobs.artifact_for(package,key)
    with pytest.raises(ValueError,match="environment"):
        validate_artifact(package,artifact,IMAGE,allow_partial=True,allow_legacy_replay=True)
    altered=copy.deepcopy(artifact)
    altered["tests"][0]["expected"]="forged"
    with pytest.raises(ValueError,match="revalidation"):
        validate_artifact(package,altered,IMAGE,allow_legacy_replay=True)
    path=certificate_path(package,artifact,IMAGE,tmp_path)
    path.write_text("{}",encoding="utf-8")
    with pytest.raises(ValueError,match="revalidation"):
        validate_artifact(package,artifact,IMAGE,allow_legacy_replay=True)
    def disagree(src,stdin,**kwargs):
        result=worker(src,stdin,**kwargs)
        result["stdout"]="different"
        return result
    with pytest.raises(ValueError,match="disagrees"):
        revalidate(package,artifact,IMAGE,tmp_path,run=disagree)
    with pytest.raises(ValueError,match="revalidation"):
        validate_artifact(package,artifact,IMAGE,allow_legacy_replay=True)
