import importlib
import json

import pytest

from algoxray.paths import ROOT

CORRECT = """n = int(input())
print('YES' if any(n - x in range(2, 100, 2) for x in range(2, n, 2)) else 'NO')
"""
DEFECTIVE = "print('YES')\n"
IMAGE = "sha256:" + "a" * 64


@pytest.fixture
def experiment(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(ROOT / "benchmarks" / "mvp_research"))
    evaluation = importlib.import_module("run_catalog_evaluation")
    monkeypatch.setattr(evaluation, "ensure_engine", lambda commit: None)
    fixture = json.loads((ROOT / "fixtures" / "v4_catalog" / "cf4a.json").read_bytes())
    package = tmp_path / "package.json"
    package.write_text(json.dumps(fixture), encoding="utf-8")
    programs = []
    for label, source in (("defective", DEFECTIVE), ("correct", CORRECT)):
        path = tmp_path / f"{label}.py"
        path.write_bytes(source.encode("utf-8"))
        programs.append({"id": label, "label": label, "file": path.name,
                         "sha256": evaluation.fingerprint(path.read_bytes()), "provenance": "authored"})
    config = {
        "schema_version": 1, "split": "development", "experiment_id": "rehearsal",
        "engine_commit": "a" * 40, "worker_image": IMAGE,
        "budget": {"seeds": [7], "generated_proposals": 1, "shrink_probes": 0,
                   "worker_calls": 24, "session_seconds": 30, "execution_seconds": .5},
        "problems": [{"family": "watermelon-parity", "version": "1", "package_file": package.name,
                      "package_file_sha256": evaluation.fingerprint(package.read_bytes()), "programs": programs}],
    }

    def worker(source, stdin, *, image, seconds, trace_limit, mode="trace_profile"):
        assert image == IMAGE and seconds == .5
        if not stdin:
            stdout = "42\n"
        else:
            n = int(stdin)
            stdout = "YES" if source == DEFECTIVE or (n >= 4 and n % 2 == 0) else "NO"
        return {"status": "ok", "stdout": stdout, "image_id": image, "cleanup_confirmed": True,
                "trace_status": "complete" if trace_limit else "disabled", "events": []}

    monkeypatch.setattr(evaluation, "execute_stdio", worker)
    return evaluation, config, tmp_path


def seal(evaluation, config, root):
    manifest = root / "manifest.json"
    manifest.write_text(json.dumps(config), encoding="utf-8")
    frozen = root / "freeze.json"
    return frozen, evaluation.freeze(manifest, frozen)


def test_rehearsal_runs_both_arms_in_alternating_order(experiment):
    evaluation, config, root = experiment
    frozen, checksum = seal(evaluation, config, root)
    output = root / "results.jsonl"
    evaluation.run(frozen, checksum, output)
    rows = [json.loads(line) for line in output.read_text(encoding="utf-8").splitlines()]
    assert rows[0]["split"] == "development"
    assert all(row["passed"] for row in rows[1:3])
    trials = rows[3:-1]
    assert [r["arm"] for r in trials] == ["catalog", "uniform_random", "uniform_random", "catalog"]
    assert [r["status"] for r in trials] == ["observed_mismatch"] * 2 + ["no_witness_found"] * 2
    assert trials[0]["first_mismatch_ms"] <= trials[0]["first_verified_ms"]
    assert trials[0]["reduction"]["reduced_replay_count"] == 3
    assert trials[0]["worker_roles"]["student"] > 0
    assert trials[0]["worker_seconds"] == [.5]
    assert trials[0]["witness"]["original_stdin"]
    assert rows[-1]["arms"]["catalog"]["defective"]["programs_with_witness"] == 1
    report = evaluation.summarize_log(output)
    assert report["log_complete"] and report["planned_pairs"] == 2
    assert report["paired"] == rows[-1]["paired"]
    assert report["paired"]["outcomes_by_label"] == {
        "correct": {"neither_witness": 1}, "defective": {"both_witnesses": 1},
    }

    # Retain the already written arm of an interrupted comparison.
    truncated = root / "truncated.jsonl"
    truncated.write_text("\n".join(json.dumps(row) for row in rows[:4]) + '\n{"kind":', encoding="utf-8")
    pending = evaluation.summarize_log(truncated)
    assert not pending["log_complete"]
    assert pending["planned_pairs"] == 2
    assert pending["paired"]["pairs_with_both_arms"] == 0
    assert pending["paired"]["outcomes_by_label"]["defective"] == {"incomplete": 1}
    truncated.write_text("\n".join(json.dumps(row) for row in [*rows[:4], rows[-1]]) + "\n", encoding="utf-8")
    with pytest.raises(ValueError, match="incomplete set"):
        evaluation.summarize_log(truncated)
    one_sided = evaluation.summarize_pairs([trials[0], {**trials[1], "status": "no_witness_found"}])
    assert one_sided["outcomes_by_label"]["defective"] == {"catalog_only": 1}

    with pytest.raises(ValueError, match="duplicate arm"):
        evaluation.summarize_pairs([trials[0], trials[0]])
    with pytest.raises(ValueError, match="source"):
        evaluation.summarize_pairs([trials[0], {**trials[1], "source_sha256": "f" * 64}])
    with pytest.raises(FileExistsError):
        evaluation.run(frozen, checksum, output)


def test_exact_frozen_inputs_are_enforced(experiment):
    evaluation, config, root = experiment
    frozen, checksum = seal(evaluation, config, root)
    with pytest.raises(ValueError, match="Freeze fingerprint"):
        evaluation.run(frozen, "f" * 64, root / "results.jsonl")
    (root / "defective.py").write_text("print('NO')\n")
    with pytest.raises(ValueError, match="Fingerprint changed"):
        evaluation.run(frozen, checksum, root / "results.jsonl")
    assert not (root / "results.jsonl").exists()


def test_holdout_requires_review_and_refuses_development_families(experiment):
    evaluation, config, root = experiment
    config["split"] = "heldout"
    config["review"] = {}
    with pytest.raises(ValueError, match="reviewer"):
        evaluation.load_bundle(config, root)
    config["review"] = {"reviewer": "reviewer-1", "approval_record": "review-1"}
    config["problems"][0]["reference_review"] = "oracle-review"
    with pytest.raises(ValueError, match="overlaps development"):
        evaluation.load_bundle(config, root)


def test_worker_limit_records_inconclusive_trials(experiment):
    evaluation, config, root = experiment
    config["budget"]["worker_calls"] = 1
    frozen, checksum = seal(evaluation, config, root)
    output = root / "budget.jsonl"
    evaluation.run(frozen, checksum, output)
    rows = [json.loads(line) for line in output.read_text(encoding="utf-8").splitlines()]
    assert rows[-1]["paired"]["outcomes_by_label"] == {
        "correct": {"unresolved": 1}, "defective": {"unresolved": 1},
    }
    for result in rows[3:-1]:
        assert result["worker_calls"] == 1
        assert result["status"] == "inconclusive"
        assert result["stop_reason"] == "physical_execution_budget_exhausted"


def test_failed_probe_does_not_open_trials(experiment, monkeypatch):
    evaluation, config, root = experiment
    frozen, checksum = seal(evaluation, config, root)
    monkeypatch.setattr(evaluation, "execute_stdio",
                        lambda *a, **kw: {"status": "infrastructure_error", "stdout": ""})
    output = root / "failed.jsonl"
    with pytest.raises(ValueError, match="Worker probe failed"):
        evaluation.run(frozen, checksum, output)
    rows = [json.loads(line) for line in output.read_text(encoding="utf-8").splitlines()]
    assert [row["kind"] for row in rows] == ["protocol", "worker_probe"]
    assert rows[-1]["passed"] is False
