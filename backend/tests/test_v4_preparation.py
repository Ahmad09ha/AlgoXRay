import copy
import json
from pathlib import Path
import threading

import pytest

from algoxray.v4_contracts import digest
from algoxray.v4_preparation import PreparationLimits, PreparationStore, prepare, replay, mutation_candidates
from algoxray.v4_provider import ProviderError
from algoxray.v4_run_report import sha

IMAGE = "sha256:" + "a" * 64
ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture
def package():
    return json.loads((ROOT / "fixtures/v4_catalog/cf4a.json").read_text(encoding="utf-8"))


class Planner:
    model = "test-double"
    def __init__(self):
        self.calls = []
    def propose(self, task, data, schema):
        self.calls.append(data)
        return {"tool": "targeted_case", "target": "general", "reason": "test parity near threshold", "case": {"w": 6}}


def worker_for(package, *, bad_student=False, unstable=False, fail=False):
    calls = []
    # Only a deterministic test double, no host evaluation of generated code.
    def run(source, stdin, **kwargs):
        calls.append(source)
        w = int(stdin)
        expected = "YES" if w % 2 == 0 and w >= 4 else "NO"
        if source == package["reference"]:
            output = expected
            if unstable and len(calls) == 2:
                output = "NO" if expected == "YES" else "YES"
        elif source == "student":
            output = "NO" if bad_student else expected
        else:
            output = "NO" if expected == "YES" else "YES"
        return {"status": "infrastructure_error" if fail else "ok", "stdout": output,
                "source_sha256": sha(source), "input_sha256": sha(stdin),
                "image_id": kwargs["image"], "cleanup_confirmed": True}
    return run, calls


def limits(**kwargs):
    return PreparationLimits(**{"wall_seconds": 60, "worker_calls": 100, "cases": 40,
                                "mutants": 3, "model_steps": 2, **kwargs})


def test_preparation_reuses_materialized_results(package, tmp_path):
    worker, calls = worker_for(package)
    model = Planner()
    artifact = prepare(package, provider=model, limits=limits(), run=worker, image=IMAGE)
    assert artifact["status"] == "completed"
    assert artifact["quality"]["mandatory_complete"]
    assert artifact["quality"]["confirmed_wrong_answer_mutants"] > 0
    assert len(model.calls) == 2
    assert len(model.calls[1]["survivors"]) <= len(model.calls[0]["survivors"])
    assert len({r["stdin"] for r in artifact["tests"]}) == len(artifact["tests"])
    store = PreparationStore(tmp_path)
    key = store.save(artifact)
    assert store.load(key) == artifact
    before = len(calls)
    report = replay(package, store.load(key), "student", suite="extended", run=worker, image=IMAGE)
    assert report["status"] == "passed_selected_suite"
    assert report["executed"] == len(artifact["extended"])
    assert calls[before:] == ["student"] * report["executed"]
    bad, _ = worker_for(package, bad_student=True)
    assert replay(package, artifact, "student", run=bad, image=IMAGE)["status"] == "observed_mismatch"


def test_wrong_revision_environment_and_tampering_rejected(package, tmp_path):
    worker, _ = worker_for(package)
    artifact = prepare(package, provider=Planner(), limits=limits(), run=worker, image=IMAGE)
    with pytest.raises(ValueError, match="environment"):
        replay(package, artifact, "student", run=worker, image="sha256:" + "b"*64)
    changed = copy.deepcopy(package)
    changed["reference"] += "# changed\n"
    with pytest.raises(ValueError, match="match package"):
        replay(changed, artifact, "student", run=worker, image=IMAGE)
    changed = copy.deepcopy(artifact)
    changed["tests"][0]["stdin"] = "1234"
    with pytest.raises(ValueError, match="identity"):
        replay(package, changed, "student", run=worker, image=IMAGE)
    store = PreparationStore(tmp_path)
    key = store.save(artifact)
    (tmp_path / (key + ".json")).write_text(json.dumps(changed), encoding="utf-8")
    with pytest.raises(ValueError, match="hash mismatch"):
        store.load(key)


@pytest.mark.parametrize("mode,reason", [("unstable","oracle_unavailable"), ("fail","worker_infrastructure_error")])
def test_reference_failures_never_publish(package, mode, reason):
    worker, _ = worker_for(package, **{mode: True})
    artifact = prepare(package, provider=Planner(), limits=limits(), run=worker, image=IMAGE)
    assert artifact["status"] == "partial"
    assert artifact["stop_reason"] == reason
    assert not artifact["tests"]
    with pytest.raises(ValueError, match="Partial"):
        replay(package, artifact, "student", run=worker, image=IMAGE)


def timing_out(package, above):
    base, calls = worker_for(package)
    # The trusted reference exceeds the worker time limit on large inputs only.
    def run(source, stdin, **kwargs):
        result = base(source, stdin, **kwargs)
        if source == package["reference"] and int(stdin) > above:
            result = {**result, "status": "timeout", "stdout": ""}
        return result
    return run


def test_reference_timeout_on_a_generated_case_is_capacity_not_a_broken_oracle(package):
    artifact = prepare(package, provider=Planner(), limits=limits(), run=timing_out(package, 99), image=IMAGE)
    assert artifact["stop_reason"] != "oracle_unavailable"
    skipped = artifact["quality"]["reference_time_capacity_cases"]
    assert skipped and artifact["tests"]
    assert all(int(t["stdin"]) <= 99 for t in artifact["tests"])  # w=99 is a fixed (mandatory) test
    assert not set(skipped) & {t["id"] for t in artifact["tests"]}


def test_a_generated_case_without_time_headroom_is_capacity(package):
    base, _ = worker_for(package)
    # The reference finishes, but large inputs use most of the 1 s limit.
    def run(source, stdin, **kwargs):
        result = base(source, stdin, **kwargs)
        if source == package["reference"]:
            wall = 900_000_000 if int(stdin) == 100 else 1_000_000
            result = {**result, "profile": {"method": "uninstrumented_execution", "execution_wall_ns": wall, "execution_cpu_ns": wall}}
        return result
    artifact = prepare(package, provider=Planner(), limits=limits(), run=run, image=IMAGE)
    assert artifact["stop_reason"] != "oracle_unavailable"
    assert artifact["quality"]["reference_time_capacity_cases"]
    assert all(int(t["stdin"]) != 100 for t in artifact["tests"])


def test_a_generated_case_whose_output_exceeds_the_worker_cap_is_capacity(package):
    base, _ = worker_for(package)
    def run(source, stdin, **kwargs):
        result = base(source, stdin, **kwargs)
        if source == package["reference"] and int(stdin) == 100:
            result = {**result, "status": "output_limit", "stdout": ""}
        return result
    artifact = prepare(package, provider=Planner(), limits=limits(), run=run, image=IMAGE)
    assert artifact["stop_reason"] != "oracle_unavailable"
    assert artifact["quality"]["reference_time_capacity_cases"]
    assert all(int(t["stdin"]) != 100 for t in artifact["tests"])


def test_reference_timeout_on_a_published_example_still_stops(package):
    artifact = prepare(package, provider=Planner(), limits=limits(), run=timing_out(package, -1), image=IMAGE)
    assert artifact["status"] == "partial" and artifact["stop_reason"] == "oracle_unavailable"
    assert not artifact["tests"]


def test_budget_and_cancellation(package):
    worker, calls = worker_for(package)
    artifact = prepare(package, provider=Planner(), limits=limits(worker_calls=1), run=worker, image=IMAGE)
    assert artifact["status"] == "partial"
    assert artifact["stop_reason"] == "worker_budget"
    assert len(calls) == 1
    cancel = threading.Event()
    cancel.set()
    assert prepare(package, provider=Planner(), limits=limits(), run=worker, image=IMAGE, cancel=cancel)["stop_reason"] == "cancelled"


def test_invalid_model_decision_not_executed(package):
    class Invalid:
        def propose(self, *args):
            return {"tool": "shell", "target": "general", "reason": "not allowed"}
    worker, _ = worker_for(package)
    artifact = prepare(package, provider=Invalid(), limits=limits(), run=worker, image=IMAGE)
    assert artifact["status"] == "partial"
    assert artifact["quality"]["model_errors"] == 2
    assert not any(r["origin"] == "model_guided" for r in artifact["tests"])


def test_mutation_candidates_are_single_edits_and_unresolved(package):
    mutants = mutation_candidates(package["reference"], 3)
    assert mutants and len(mutants) <= 3
    assert all(m["status"] == "UNRESOLVED" and m["witness"] is None for m in mutants)
    assert len({m["id"] for m in mutants}) == len(mutants)


def test_replay_budget_cannot_report_pass(package):
    worker, _ = worker_for(package)
    artifact = prepare(package, provider=Planner(), limits=limits(), run=worker, image=IMAGE)
    result = replay(package, artifact, "student", limits=limits(worker_calls=1), run=worker, image=IMAGE)
    assert result["status"] == "inconclusive"
    assert result["executed"] == 1 < result["planned"]


def test_mutation_errors_timeouts_and_matching_cases_do_not_count_as_logic_defects(package):
    candidates = mutation_candidates(package["reference"], 3)
    outcomes = dict(zip((row["source"] for row in candidates), ("ok", "timeout", "exception"), strict=True))
    worker, calls = worker_for(package)

    def run(source, stdin, **options):
        result = worker(source, stdin, **options)
        if source in outcomes:
            result.update(status=outcomes[source], stdout="YES" if int(stdin) >= 4 and int(stdin) % 2 == 0 else "NO")
        return result

    class PlannerWithInvalidEdit(Planner):
        def propose(self, task, data, schema):
            if task == "preparation_mutant":
                return {"line": 2, "replacement": "if :", "reason": "An invalid edit fixture"}
            if not self.calls:
                self.calls.append(data)
                return {"tool": "semantic_mutation", "target": "general", "reason": "Exercise validation"}
            return super().propose(task, data, schema)

    artifact = prepare(package, provider=PlannerWithInvalidEdit(), limits=limits(mutants=5), run=run, image=IMAGE)
    assert artifact["status"] == "completed"
    assert artifact["quality"]["confirmed_wrong_answer_mutants"] == 0
    assert artifact["quality"]["unresolved_mutants"] == 3
    assert {row["outcome"] for row in artifact["observations"]} == {"match", "timeout", "exception"}
    assert artifact["decisions"][0]["status"] == "rejected_or_unavailable"
    assert "invalid syntax" in artifact["decisions"][0]["detail"]
    assert not any("if :" in source for source in calls)
