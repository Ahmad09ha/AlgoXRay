import json
import subprocess
import sys
import threading
from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient

from algoxray.v4_catalog import Catalog, student_analysis
from algoxray.v4_catalog_diagrams import diagram_choices, input_diagram
from algoxray.v4_checker import judge_output
from algoxray.v4_contracts import PackageStore, digest, parse_stdin, serialize, smaller, validate_package
from algoxray.v4_engine import analyze_package, review
from algoxray.v4_diagnostic_context import diagnose_execution
from algoxray.v4_isolation import GUEST
from algoxray.v4_provider import DEFAULT_LOCAL_MODEL, ProviderError
from algoxray.v4_test_plan import plan


DEFECT = """n, length = map(int, input().split())
a = sorted(map(int, input().split()))
gaps = [right - left for left, right in zip(a, a[1:])]
print(max(gaps, default=0) / 2)
"""
CORRECT = """n, length = map(int, input().split())
a = sorted(map(int, input().split()))
radius = max(a[0], length - a[-1])
for i in range(1, n):
    radius = max(radius, (a[i] - a[i - 1]) / 2)
print(radius)
"""


def local_guest(source, stdin, *, mode="trace_profile", trace_limit=0, cancel=None):
    """Tests run only authored fixtures using the worker entrypoint, without Docker."""
    if cancel is not None and cancel.is_set():
        return {"status": "cancelled"}
    return json.loads(subprocess.check_output(
        [sys.executable, "-I", "-B", "-c", GUEST],
        input=json.dumps({"source": source, "stdin": stdin, "seconds": 1,
                          "trace_limit": trace_limit, "mode": mode}).encode(),
        timeout=5,
    ))


@pytest.fixture
def lanterns(tmp_path):
    catalog = Catalog(PackageStore(tmp_path))
    entry = next(row for row in catalog.list() if row["id"] == "cf492b")
    return catalog.load(entry["id"], entry["key"])


def test_lantern_grammar_reaches_1000_and_round_trips(lanterns):
    manifest = lanterns["manifest"]
    case = {"n": 1000, "length": 10**9, "positions": [10**9, 0] * 500}
    stdin = serialize(manifest, case)
    assert parse_stdin(manifest, stdin) == case
    assert 10_000 < len(serialize(manifest, {**case, "positions": [10**9] * 1000})) < 16_384
    assert all(parse_stdin(manifest, serialize(manifest, item)) == item for item in list(smaller(manifest, case))[:10])
    for malformed in ("2 10\n1 3 4", "3 10\n1 3", "2 10\n1 11", "2 10\n1 3\n99"):
        with pytest.raises(ValueError):
            parse_stdin(manifest, malformed)


def test_numeric_policy_and_invalid_reference(lanterns):
    case = lanterns["controls"][0]["case"]
    def check(actual, expected):
        return judge_output(lanterns, case, actual, expected)["status"]
    assert check("2.5", "2.5000000000") == "accepted"
    assert check("1.000000001", "1") == "accepted"
    assert check("1.000000001000000001", "1") == "rejected"
    assert check("0", "NaN") == "unavailable"
    assert check("Infinity", "0") == "rejected"
    assert check("2 3", "2 3") == "unavailable"
    assert check("2.5 3", "2.5") == "rejected"


def test_catalog_generators_reproduce_and_cover_legal_boundaries(lanterns):
    proposals = list(plan(lanterns, 7, 12))
    assert proposals == list(plan(lanterns, 7, 12))
    assert {row["level"] for row in proposals} == {"published", "minimum", "maximum", "near_limits", "middle", "varied"}
    assert any(row["case"]["n"] == 1000 for row in proposals)
    random_proposals = list(plan(lanterns, 7, 12, "uniform_random"))
    fixed = len(lanterns["controls"]) + len(lanterns["test_plan"]["fixed"])
    assert proposals[:fixed] == random_proposals[:fixed]
    assert all(row["level"] == "varied" for row in random_proposals[fixed:])


def test_witness_source_timing_and_catalog_projection(lanterns):
    result = analyze_package(lanterns, DEFECT, count=6, reduce_calls=5, case={"n": 2, "length": 10, "positions": [1, 3]},
                             run=local_guest, generator="catalog")
    report = student_analysis(lanterns, result)
    assert result["status"] == "observed_mismatch"
    assert result["original_witness"]["student"]["stdout"].strip() == "1.0"
    assert result["original_witness"]["reference"]["stdout"].strip() == "7.0"
    assert report["reduction"]["reduced_complexity"] < report["reduction"]["original_complexity"]
    assert report["replay_count"] == report["reduction"]["original_replay_count"] == 3
    assert any(event["snapshot_timing"] == "before_line" for event in report["witness"]["trace"]["events"])
    rendered = json.dumps(report)
    assert "reference_source" not in rendered and "reference_graph" not in rendered and "twice =" not in rendered
    assert {entry["requested_mode"] for entry in report["run_report"]["workers"]} == {"trace_profile", "benchmark_uninstrumented"}
    assert [item["level"] for item in report["hints"]] == [1, 2, 3, 4]


def test_catalog_publish_disable_and_legacy_routes_keep_reference_private(monkeypatch, tmp_path, lanterns):
    from algoxray.v4_api import router_for
    from fastapi import FastAPI

    monkeypatch.setenv("ALGOXRAY_V4_PACKAGE_STORE", str(tmp_path / "packages"))
    monkeypatch.setattr("algoxray.v4_api.review", lambda p: review(p, run=local_guest))
    app = FastAPI()
    app.include_router(router_for(lambda request: None, "operator"))
    client = TestClient(app)
    headers = {"x-algoxray-token": "operator"}
    initial = client.get("/api/v4/catalog").json()
    watermelon = next(row for row in initial if row["code"] == "4A")
    assert watermelon["id"] == "cf4a" and watermelon["tags"] == ["math"]
    package = {**lanterns, "catalog": {**lanterns["catalog"], "version": lanterns["catalog"]["version"] + 1,
                                      "url": "https://codeforces.com/contest/492/problem/B", "tags": ["sorting", "حساب"]}}
    approval = client.post("/api/v4/packages/approve", headers=headers, json={"package": package, "owner_reviewed": True})
    assert approval.status_code == 200 and approval.json()["review"]["passed"]
    key = approval.json()["key"]
    assert key == digest(package)
    assert client.post("/api/v4/catalog/publish", json={"package_key": key}).status_code == 403
    assert client.post("/api/v4/catalog/publish", headers=headers, json={"package_key": key}).json()["status"] == "published"
    legacy = {"package_key": key, "source": CORRECT, "trusted_local_source": True}
    assert client.post("/api/v4/analyze", headers=headers, json=legacy).status_code == 422
    assert client.post("/api/v4/profile", headers=headers, json=legacy).status_code == 422
    assert client.get("/api/v4/packages").json() == []
    published = next(row for row in client.get("/api/v4/catalog").json() if row["key"] == key)
    assert published["code"] == "492B" and published["tags"] == ["sorting", "حساب"]
    payload = {"package_key": key, "enabled": False}
    assert client.post("/api/v4/catalog/publish", headers=headers, json=payload).json()["status"] == "disabled"
    assert "cf492b" not in client.get("/api/v4/catalog").text
    assert (tmp_path / "packages" / f"{key}.json").is_file()


@pytest.mark.parametrize("tags", ["math", [" math"], ["math", "MATH"], ["a\nb"], ["t" * 41]])
def test_invalid_catalog_tags_are_rejected(lanterns, tags):
    with pytest.raises(ValueError, match="Tags"):
        validate_package({**lanterns, "catalog": {**lanterns["catalog"], "tags": tags}})


def test_catalog_requests_local_model_and_preserves_witness_when_inference_fails(monkeypatch, tmp_path, lanterns):
    from fastapi import FastAPI
    from algoxray.v4_api import router_for
    from algoxray.v4_gemini import provider_for

    class LocalDiagnosis:
        model = DEFAULT_LOCAL_MODEL
        fail = False

        def propose(self, task, context, schema):
            assert task == "diagnosis"
            assert json.dumps(lanterns["reference"]) not in json.dumps(context)
            if self.fail:
                raise ProviderError("local_model_unavailable")
            event = context["events"][-1]
            return {"hypotheses": [
                {"text": "افحص القيم قبل الطباعة", "line": event["line"], "event_ids": [event["event_id"]]},
                {"text": "unsupported", "line": 999, "event_ids": ["invented"]},
            ]}

    diagnosis = LocalDiagnosis()
    monkeypatch.setenv("ALGOXRAY_V4_PACKAGE_STORE", str(tmp_path / "packages"))
    monkeypatch.setattr("algoxray.v4_api.analyze_package", lambda *args, **kwargs: analyze_package(*args, run=local_guest, **kwargs))
    monkeypatch.setattr("algoxray.v4_api.provider_for", lambda model, consent: diagnosis if model == DEFAULT_LOCAL_MODEL else provider_for(model, consent))
    app = FastAPI()
    app.include_router(router_for(lambda request: None, "operator"))
    client = TestClient(app)
    request = {"problem_id": "cf492b", "package_key": digest(lanterns), "source": DEFECT, "analysis_id": "a" * 32,
               "mode": "trace", "stdin": "2 10\n1 3\n"}
    path = "/api/v4/catalog/analyze"
    assert client.post(path, json={**request, "model": "qwen-cloud"}).status_code == 403
    result = client.post(path, json=request).json()
    assert result["status"] == "observed_mismatch"
    assert result["ai"]["model"] == DEFAULT_LOCAL_MODEL and result["ai"]["status"] == "ok"
    assert [item["text"] for item in result["ai"]["suggestions"]] == ["افحص القيم قبل الطباعة"]
    assert "ai_context" not in result
    diagnosis.fail = True
    fallback = client.post(path, json=request).json()
    assert fallback["status"] == "observed_mismatch" and fallback["hints"] == result["hints"]
    assert fallback["ai"]["status"] == "unavailable_or_invalid" and fallback["ai"]["suggestions"] == []


def test_deferred_explanation_leaves_catalog_execution_available(monkeypatch, tmp_path, lanterns):
    from fastapi import FastAPI
    from algoxray.v4_api import router_for
    from algoxray.v4_gemini import provider_for

    started = threading.Event()
    release = threading.Event()

    class SlowDiagnosis:
        model = DEFAULT_LOCAL_MODEL

        def propose(self, task, context, schema):
            started.set()
            assert release.wait(10)
            event = context["events"][-1]
            return {"hypotheses": [{"text": "افحص حساب المسافة", "line": event["line"], "event_ids": [event["event_id"]]}]}

    monkeypatch.setenv("ALGOXRAY_V4_PACKAGE_STORE", str(tmp_path / "packages"))
    monkeypatch.setattr("algoxray.v4_api.analyze_package", lambda *args, **kwargs: analyze_package(*args, run=local_guest, **kwargs))
    monkeypatch.setattr("algoxray.v4_api.provider_for", lambda model, consent: SlowDiagnosis() if model == DEFAULT_LOCAL_MODEL else provider_for(model, consent))
    app = FastAPI()
    app.include_router(router_for(lambda request: None, "operator"))
    client = TestClient(app)
    payload = {"problem_id": "cf492b", "package_key": digest(lanterns), "source": DEFECT, "analysis_id": "a" * 32,
               "mode": "trace", "stdin": "2 10\n1 3\n", "defer_ai": True}
    endpoint = "/api/v4/catalog/analyze"
    explain = "/api/v4/catalog/explain"
    report = client.post(endpoint, json=payload).json()
    assert report["status"] == "observed_mismatch" and report["hints"]
    assert report["ai"]["status"] == "pending" and not started.is_set()
    assert report["run_report"]["parameters"]["ai_requested"] is False
    expected = {name: report["witness"][name] for name in ("stdin", "judgment", "student", "reference")}
    evidence = {"key": report["explanation_key"]}
    with ThreadPoolExecutor() as executor:
        future = executor.submit(client.post, explain, json=evidence)
        try:
            assert started.wait(5)
            second = client.post(endpoint, json={**payload, "analysis_id": "b" * 32, "use_ai": False})
            assert second.status_code == 200 and second.json()["status"] == "observed_mismatch"
            assert {name: second.json()["witness"][name] for name in expected} == expected
        finally:
            release.set()
        supplement = future.result(timeout=5).json()
    assert supplement["status"] == "ok" and len(supplement["suggestions"]) == 1
    assert set(supplement) == {"model", "status", "suggestions"}
    assert client.post(explain, json=evidence).status_code == 404
    no_consent = client.post(endpoint, json={**payload, "model": "qwen-cloud"}).json()
    assert {name: no_consent["witness"][name] for name in expected} == expected
    response = client.post(explain, json={"key": no_consent["explanation_key"]}).json()
    assert response["status"] == "consent_required" and response["suggestions"] == []


def test_catalog_cancellation_keeps_worker_counts(lanterns):
    cancel = threading.Event()
    cancel.set()
    result = analyze_package(lanterns, DEFECT, generator="catalog", run=local_guest, cancel=cancel)
    assert result["status"] == "cancelled"
    assert result["run_report"]["physical_executions"] == 0


def test_catalog_graph_from_input_and_replayed_deque(tmp_path, lanterns):
    catalog = Catalog(PackageStore(tmp_path))
    entry = next(row for row in catalog.list() if row["id"] == "graph_bfs_demo")
    package = catalog.load(entry["id"], entry["key"])
    assert review(package, run=local_guest)["passed"]
    case = package["controls"][0]["case"]
    source = "from collections import deque\n" + package["reference"].replace("queue=[0]", "queue=deque([0])").replace(".pop(0)", ".popleft()").replace("for v in range(n):", "for v in range(n-1):")
    result = analyze_package(package, source, case=case, reduce_calls=0, run=local_guest, generator="catalog")
    report = student_analysis(package, result)
    assert report["status"] == "observed_mismatch"
    assert report["diagram"]["vertices"] == [0, 1, 2] and report["diagram"]["edges"] == [[0, 1], [1, 2]]
    assert any(event["locals"].get("queue", {}).get("kind") == "deque" for event in report["witness"]["trace"]["events"])
    choices = diagram_choices(report["diagram"], result["witness"])
    assert choices == ["graph", "numeric"]

    class DiagramChoice:
        def __init__(self, choice):
            self.choice = choice

        def propose(self, task, context, schema):
            assert schema["properties"]["diagram"]["enum"] == choices
            return {"hypotheses": [], "diagram": self.choice}

    assert diagnose_execution(package, source, result["witness"], DiagramChoice("graph"), diagrams=choices)["diagram"] == "graph"
    assert "diagram" not in diagnose_execution(package, source, result["witness"], DiagramChoice("grid"), diagrams=choices)

    class ConflictingChoice(DiagramChoice):
        def propose(self, task, context, schema):
            proposal = super().propose(task, context, schema)
            event = next(item for item in context["events"] if "n" in item["locals"])
            proposal["facts"] = [{"event_id": event["event_id"], "variable": "n", "value": 999}]
            return proposal

    independent = diagnose_execution(package, source, result["witness"], ConflictingChoice("graph"), diagrams=choices)
    assert independent["ai_conflicting_claims"] == 1 and independent["diagram"] == "graph"

    for original, kind, field in [(lanterns, "array", "positions"), (package, "grid", "a")]:
        custom = {**original, "catalog": {**original["catalog"], "visualization": kind, "visual_config": {"field": field}}}
        validate_package(custom)
        control_case = custom["controls"][0]["case"]
        assert input_diagram(custom, {"case": control_case})["values"] == control_case[field]

    invalid = {**package, "catalog": {**package["catalog"], "visual_config": {"field": "n"}}}
    with pytest.raises(ValueError, match="matching field"):
        validate_package(invalid)


def test_valid_catalog_candidate_and_truncated_observation(lanterns):
    result = analyze_package(lanterns, CORRECT, case={"n": 1000, "length": 10, "positions": [10, 0] * 500},
                             run=local_guest, generator="catalog", capture_example=True)
    report = student_analysis(lanterns, result)
    assert report["status"] == "no_witness_found"
    assert report["witness"]["trace"]["trace_status"] == "truncated"
    assert report["witness"]["judgment"]["status"] == "accepted"


def test_catalog_timeout_keeps_its_status(lanterns):
    def worker(source, stdin, **options):
        if source == DEFECT:
            return {"status": "timeout", "stdout": "", "trace_status": "disabled", "events": []}
        return local_guest(source, stdin, **options)

    result = analyze_package(lanterns, DEFECT, case=lanterns["controls"][0]["case"], run=worker,
                             generator="catalog", capture_example=True)
    report = student_analysis(lanterns, result)
    assert report["status"] == "inconclusive"
    assert report["inconclusive_student_outcomes"] == {"timeout": 1}
    assert report["detail"]["student"]["status"] == "timeout"
    assert report["run_report"]["physical_executions"] == 2


def test_source_tags_backfill_preserves_package_digest(lanterns):
    from algoxray.v4_catalog import public_problem
    from algoxray.v4_contracts import digest
    for url in ("https://codeforces.com/problemset/problem/112/A","https://codeforces.com/contest/112/problem/A"):
        package={**lanterns,"catalog":{**lanterns["catalog"],"url":url,"tags":[]}}
        # Use a non-builtin id to exercise official source fallback.
        package["manifest"]={**lanterns["manifest"],"id":"reviewed_112a"}
        before=digest(package)
        row=public_problem(package)
        assert row["tags"]==["implementation","strings"] and row["key"]==before
        assert package["catalog"]["tags"]==[] and digest(package)==before
        package["catalog"]["tags"]=["curator label"]
        assert public_problem(package)["tags"]==["curator label"]
    package["catalog"].update(url="https://example.com/contest/112/problem/A",tags=[])
    assert public_problem(package)["tags"]==[]


def test_catalog_request_waits_for_running_operation(monkeypatch, tmp_path, lanterns):
    """A second student request waits for the running one (for example a hint probe), not 409."""
    from fastapi import FastAPI
    from algoxray.v4_api import router_for

    started = threading.Event()
    release = threading.Event()
    calls = []

    def slow_first(*args, **kwargs):
        calls.append(1)
        if len(calls) == 1:
            started.set()
            assert release.wait(10)
        return analyze_package(*args, run=local_guest, **kwargs)

    monkeypatch.setenv("ALGOXRAY_V4_PACKAGE_STORE", str(tmp_path / "packages"))
    monkeypatch.setattr("algoxray.v4_api.analyze_package", slow_first)
    app = FastAPI()
    app.include_router(router_for(lambda request: None, "operator"))
    client = TestClient(app)
    payload = {"problem_id": "cf492b", "package_key": digest(lanterns), "source": DEFECT, "analysis_id": "a" * 32,
               "mode": "trace", "stdin": "2 10\n1 3\n", "use_ai": False}
    endpoint = "/api/v4/catalog/analyze"
    with ThreadPoolExecutor() as executor:
        first = executor.submit(client.post, endpoint, json=payload)
        assert started.wait(5)
        second = executor.submit(client.post, endpoint, json={**payload, "analysis_id": "b" * 32})
        threading.Timer(0.5, release.set).start()
        assert first.result(timeout=30).status_code == 200
        response = second.result(timeout=30)
    assert response.status_code == 200 and response.json()["status"] == "observed_mismatch"
    monkeypatch.setattr("algoxray.v4_api.CATALOG_WAIT_SECONDS", 0.2)
    calls.clear(); started.clear(); release.clear()
    with ThreadPoolExecutor() as executor:
        first = executor.submit(client.post, endpoint, json=payload)
        assert started.wait(5)
        assert client.post(endpoint, json={**payload, "analysis_id": "c" * 32}).status_code == 409
        release.set()
        assert first.result(timeout=30).status_code == 200

