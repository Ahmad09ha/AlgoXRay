"""R6: honest retries of worker start failures, revalidation of large archived tests,
and the journey harness label for a correct solution. All workers are test doubles."""
import json
import threading
from pathlib import Path

import pytest

from algoxray import v4_preparation
from algoxray.v4_isolation import transient_infrastructure
from algoxray.v4_preparation import PreparationLimits, Session, StopPreparation, prepare
from algoxray.v4_preparation_compatibility import revalidate, revalidation_seconds, require_certificate
from algoxray.v4_run_report import sha

IMAGE = "sha256:" + "b" * 64
ROOT = Path(__file__).resolve().parents[2]
STARTUP = {"status": "infrastructure_error", "detail": "benchmark_worker_startup_timeout"}


@pytest.fixture(autouse=True)
def no_retry_pause(monkeypatch):
    monkeypatch.setattr(v4_preparation, "INFRASTRUCTURE_RETRY_DELAYS", (0.0, 0.0))


@pytest.fixture
def package():
    return json.loads((ROOT / "fixtures/v4_catalog/cf4a.json").read_text(encoding="utf-8"))


def expected(stdin):
    w = int(stdin)
    return "YES" if w % 2 == 0 and w >= 4 else "NO"


def scripted(script=None, *, default=None):
    """A worker double: `script` maps the call number (1-based) to a status override."""
    calls = []
    def run(source, stdin, **kwargs):
        calls.append({"source": source, "stdin": stdin, **kwargs})
        override = (script or {}).get(len(calls), default)
        result = {"status": "ok", "stdout": expected(stdin) if source != "wrong" else "MAYBE", "events": [],
                  "source_sha256": sha(source), "input_sha256": sha(stdin),
                  "image_id": kwargs.get("image", IMAGE), "cleanup_confirmed": True,
                  "requested_mode": kwargs.get("mode")}
        if override is not None:
            result = {**result, **override}
            if result["status"] != "ok":
                result.pop("stdout", None)
        return result
    return run, calls


def session(run, **limits):
    return Session(PreparationLimits(**{"wall_seconds": 60, "worker_calls": 20, **limits}), IMAGE, run, None)


# 1. Which failures are infrastructure of the worker's own start ------------------------------

@pytest.mark.parametrize("result,transient", [
    (STARTUP, True),
    ({"status": "infrastructure_error", "exit_code": 125, "requested_mode": "benchmark_uninstrumented", "startup_ms": None}, True),
    # The guest announced itself, so the program ran: an exit 125 is then the program's own.
    ({"status": "infrastructure_error", "exit_code": 125, "requested_mode": "benchmark_uninstrumented", "startup_ms": 410.0}, False),
    ({"status": "infrastructure_error", "exit_code": 125, "requested_mode": "trace_profile"}, False),
    ({"status": "infrastructure_error", "exit_code": 137, "requested_mode": "benchmark_uninstrumented", "startup_ms": None}, False),
    ({"status": "infrastructure_error", "detail": "docker_unavailable"}, False),
    ({"status": "infrastructure_error", "detail": "dedicated_worker_unconfigured"}, False),
    ({"status": "infrastructure_error", "detail": "container_cleanup_unconfirmed"}, False),
    ({"status": "infrastructure_error", "detail": "invalid_guest_protocol"}, False),
    ({"status": "infrastructure_error", "detail": "benchmark_worker_ready_missing"}, False),
    ({"status": "timeout", "basis": "host_benchmark_wall_clock"}, False),
    ({"status": "exception", "detail": "ValueError"}, False),
    ({"status": "output_limit"}, False),
    ({"status": "ok", "stdout": "1"}, False),
    (None, False),
])
def test_only_worker_start_failures_are_transient(result, transient):
    assert transient_infrastructure(result) is transient


# 2. Session retries: bounded, recorded, and counted against the budgets ----------------------

def test_worker_start_failure_is_retried_and_recorded():
    run, calls = scripted({1: STARTUP})
    s = session(run)
    result = s.execute("print(1)", "6\n")
    assert result["status"] == "ok" and result["stdout"] == "YES"
    assert result["infrastructure_retries"] == 1
    assert len(calls) == 2 and len(s.calls) == 2
    first, second = s.calls
    assert first["status"] == "infrastructure_error" and first["detail"] == "benchmark_worker_startup_timeout"
    assert first["retry"] == "retried" and "retry_attempt" not in first
    assert second["status"] == "ok" and second["retry_attempt"] == 1


def test_retries_are_bounded():
    run, calls = scripted(default=STARTUP)
    s = session(run)
    with pytest.raises(StopPreparation, match="worker_infrastructure_error"):
        s.execute("print(1)", "6\n")
    assert len(calls) == 1 + v4_preparation.INFRASTRUCTURE_RETRIES
    assert [c.get("retry_attempt") for c in s.calls] == [None, 1, 2]
    assert "retry" not in s.calls[-1]


@pytest.mark.parametrize("override", [
    {"status": "infrastructure_error", "exit_code": 137, "requested_mode": "benchmark_uninstrumented", "startup_ms": None},
    {"status": "infrastructure_error", "detail": "invalid_guest_protocol"},
    {"status": "infrastructure_error"},
])
def test_other_infrastructure_failures_stop_without_retry(override):
    run, calls = scripted(default=override)
    s = session(run)
    with pytest.raises(StopPreparation, match="worker_infrastructure_error"):
        s.execute("print(1)", "6\n")
    assert len(calls) == 1 and "retry" not in s.calls[0]


@pytest.mark.parametrize("override", [
    {"status": "timeout", "basis": "host_benchmark_wall_clock"},
    {"status": "exception", "detail": "ZeroDivisionError"},
    {"status": "output_limit"},
    {"stdout": "NO"},  # a finished run with a wrong output
])
def test_program_outcomes_are_never_retried(override):
    run, calls = scripted(default=override)
    s = session(run)
    result = s.execute("print(1)", "6\n")
    assert len(calls) == 1 and "infrastructure_retries" not in result
    assert result["status"] == override.get("status", "ok")


def test_retry_needs_worker_budget():
    run, calls = scripted(default=STARTUP)
    s = session(run, worker_calls=1)
    with pytest.raises(StopPreparation, match="worker_infrastructure_error"):
        s.execute("print(1)", "6\n")
    assert len(calls) == 1 and s.calls[0]["retry"] == "not_attempted_worker_budget"


def test_retry_needs_wall_budget(monkeypatch):
    monkeypatch.setattr(v4_preparation, "INFRASTRUCTURE_RETRY_DELAYS", (120.0,))
    run, calls = scripted(default=STARTUP)
    s = session(run)
    with pytest.raises(StopPreparation, match="worker_infrastructure_error"):
        s.execute("print(1)", "6\n")
    assert len(calls) == 1 and s.calls[0]["retry"] == "not_attempted_wall_budget"


def test_cancel_during_retry_pause_cancels():
    cancel = threading.Event()
    run, calls = scripted(default=STARTUP)
    def cancelling(source, stdin, **kwargs):
        cancel.set()
        return run(source, stdin, **kwargs)
    s = Session(PreparationLimits(wall_seconds=60, worker_calls=20), IMAGE, cancelling, cancel)
    with pytest.raises(StopPreparation, match="cancelled"):
        s.execute("print(1)", "6\n")
    assert len(calls) == 1


class Planner:
    model = "test-double"
    def propose(self, task, data, schema):
        if task == "preparation_case":
            return {"case": {"w": 6}}
        return {"tool": "targeted_case", "target": "general", "reason": "exercise equality and parity"}


def test_preparation_survives_one_worker_start_failure(package):
    # 1370A stopped at worker_infrastructure_error once and was fine on rerun.
    run, calls = scripted({1: STARTUP})
    artifact = prepare(package, provider=Planner(), run=run, image=IMAGE,
                       limits=PreparationLimits(wall_seconds=60, worker_calls=100, cases=40, mutants=3, model_steps=1))
    assert artifact["status"] == "completed", artifact["stop_reason"]
    retried = [w for w in artifact["workers"] if w.get("retry") == "retried"]
    assert len(retried) == 1 and retried[0]["detail"] == "benchmark_worker_startup_timeout"
    assert artifact["workers"][1]["retry_attempt"] == 1
    assert len(artifact["workers"]) == len(calls)


def test_preparation_still_stops_on_persistent_start_failure(package):
    run, calls = scripted(default=STARTUP)
    artifact = prepare(package, provider=Planner(), run=run, image=IMAGE,
                       limits=PreparationLimits(wall_seconds=60, worker_calls=100, cases=40, mutants=3, model_steps=1))
    assert artifact["status"] == "partial" and artifact["stop_reason"] == "worker_infrastructure_error"
    assert len(calls) == 1 + v4_preparation.INFRASTRUCTURE_RETRIES and not artifact["tests"]


# 3. Revalidation: "did not finish" is not "disagrees" -------------------------------------------

@pytest.fixture
def legacy(package):
    run, _ = scripted()
    artifact = prepare(package, provider=Planner(), run=run, image=IMAGE,
                       limits=PreparationLimits(wall_seconds=60, worker_calls=100, cases=40, mutants=3, model_steps=1))
    assert artifact["status"] == "completed"
    artifact["engine_revision"] = "a" * 64
    return artifact


def reference_calls(calls, package):
    return [c for c in calls if c["source"] == package["reference"]]


def test_revalidation_limit_returns_the_admission_headroom(legacy):
    assert v4_preparation.TIME_HEADROOM == 0.5
    assert revalidation_seconds(legacy) == 2.0
    assert revalidation_seconds({"limits": {"worker_seconds": 2.5}}) == 3.0
    assert revalidation_seconds({"limits": {"worker_seconds": 0.2}}) == 0.4
    with pytest.raises(ValueError, match="worker limit"):
        revalidation_seconds({"limits": {"worker_seconds": "1"}})


def test_revalidation_repeats_an_unfinished_run(package, legacy, tmp_path):
    timeout = {"status": "timeout", "basis": "host_benchmark_wall_clock"}
    run, calls = scripted({1: timeout, 2: timeout})
    events = []
    certificate = revalidate(package, legacy, IMAGE, tmp_path, run=run, log=events.append)
    assert len(certificate["observations"]) == len(legacy["tests"])
    assert require_certificate(package, legacy, IMAGE, tmp_path) == certificate
    assert len(calls) == 2 * len(legacy["tests"]) + 2
    assert {c["seconds"] for c in calls} == {2.0}
    label = legacy["tests"][0]["id"][:12]
    assert events == [
        {"test_id": label, "event": "unfinished_run", "attempt": 1, "status": "timeout (host_benchmark_wall_clock)"},
        {"test_id": label, "event": "unfinished_run", "attempt": 2, "status": "timeout (host_benchmark_wall_clock)"},
        {"test_id": label, "event": "finished_after_unfinished_runs", "attempts": 3}]


def test_revalidation_reports_a_run_that_never_finishes(package, legacy, tmp_path):
    run, calls = scripted(default={"status": "timeout", "basis": "guest_execution_wall_clock"})
    with pytest.raises(ValueError, match="did not finish archived test .*timeout \\(guest_execution_wall_clock\\) in 3 attempts") as info:
        revalidate(package, legacy, IMAGE, tmp_path, run=run)
    assert "disagrees" not in str(info.value)
    assert len(calls) == 3


def test_revalidation_output_difference_fails_at_once(package, legacy, tmp_path):
    controls = [c["case"] for c in package["controls"]]
    target = next(r for r in legacy["tests"] if r["case"] not in controls)
    base, calls = scripted()
    def run(source, stdin, **kwargs):
        result = base(source, stdin, **kwargs)
        return {**result, "stdout": "different"} if stdin == target["stdin"] else result
    with pytest.raises(ValueError, match="disagrees with archived test " + target["id"][:12] + ": output differs"):
        revalidate(package, legacy, IMAGE, tmp_path, run=run)
    assert [c["stdin"] for c in calls].count(target["stdin"]) == 1


def test_revalidation_control_disagreement_fails_at_once(package, legacy, tmp_path):
    # The current oracle's own check against a known control output: never repeated.
    run, calls = scripted(default={"stdout": "different"})
    with pytest.raises(ValueError, match="disagrees with archived test .*: status oracle_disagreement"):
        revalidate(package, legacy, IMAGE, tmp_path, run=run)
    assert len(calls) == 1


def test_revalidation_output_difference_after_a_timeout_still_fails(package, legacy, tmp_path):
    run, calls = scripted({1: {"status": "timeout", "basis": "host_benchmark_wall_clock"}, 2: {"stdout": "different"}})
    with pytest.raises(ValueError, match="disagrees"):
        revalidate(package, legacy, IMAGE, tmp_path, run=run)
    assert len(calls) == 2


@pytest.mark.parametrize("override,label", [
    ({"status": "exception", "detail": "RecursionError"}, "status exception \\(RecursionError\\)"),
    ({"status": "output_limit"}, "status output_limit"),
])
def test_revalidation_program_failure_is_a_disagreement(package, legacy, tmp_path, override, label):
    run, calls = scripted(default=override)
    with pytest.raises(ValueError, match="disagrees with archived test .*: " + label):
        revalidate(package, legacy, IMAGE, tmp_path, run=run)
    assert len(calls) == 1


def test_revalidation_retries_a_worker_start_failure(package, legacy, tmp_path):
    run, calls = scripted({3: STARTUP})
    events = []
    certificate = revalidate(package, legacy, IMAGE, tmp_path, run=run, log=events.append)
    assert len(certificate["observations"]) == len(legacy["tests"])
    assert len(calls) == 2 * len(legacy["tests"]) + 1
    assert events == [{"event": "worker_start_retries", "count": 1}]


def test_revalidation_persistent_infrastructure_failure_is_named(package, legacy, tmp_path):
    run, _ = scripted(default={"status": "infrastructure_error", "detail": "invalid_guest_protocol"})
    with pytest.raises(ValueError, match="stopped before archived test .* finished: worker_infrastructure_error"):
        revalidate(package, legacy, IMAGE, tmp_path, run=run)


def test_revalidation_repeats_count_against_the_worker_budget(package, legacy, tmp_path):
    # Every test times out twice: the repeat allowance is for the suite, not per test.
    n = len(legacy["tests"])
    budget = 2 * n + min(2 * n, 16)
    counts = {}
    base, calls = scripted()
    def run(source, stdin, **kwargs):
        counts[stdin] = counts.get(stdin, 0) + 1
        result = base(source, stdin, **kwargs)
        if counts[stdin] in (1, 2):
            result = {**result, "status": "timeout"}
            result.pop("stdout")
        return result
    assert 4 * n > budget  # two repeats of every test exceed the suite allowance
    with pytest.raises(ValueError, match="stopped before archived test .* finished: worker_budget"):
        revalidate(package, legacy, IMAGE, tmp_path, run=run)
    assert len(calls) == budget


# 4. Journey harness: inconclusive is not a false accusation ---------------------------------------

@pytest.fixture
def journey(monkeypatch):
    monkeypatch.syspath_prepend(str(ROOT / "tools"))
    import verify_dynamic_journey
    return verify_dynamic_journey


@pytest.mark.parametrize("status,label", [
    ("no_witness_found", None),
    ("observed_mismatch", "false_accusation"),
    ("inconclusive", "correct_inconclusive"),
    ("unstable", "correct_unstable"),
    ("oracle_unavailable", "correct_oracle_unavailable"),
])
def test_correct_solution_labels(journey, status, label):
    assert journey.correct_solution_status(status) == label


def test_correct_check_summary_says_what_ended_it(journey):
    result = {"status": "inconclusive", "stop_reason": "session_wall_budget_exhausted",
              "inconclusive_student_outcomes": {"timeout": 1},
              "search": {"prepared_planned": 14, "unique_executed": 9},
              "run_report": {"physical_executions": 9, "elapsed_ms": 70012.5, "stop_reason": "session_wall_budget_exhausted"}}
    assert journey.correct_check_summary(result) == {
        "status": "inconclusive", "stop_reason": "session_wall_budget_exhausted",
        "inconclusive_student_outcomes": {"timeout": 1}, "physical_executions": 9, "elapsed_ms": 70012.5,
        "prepared_planned": 14, "prepared_executed": 9}
