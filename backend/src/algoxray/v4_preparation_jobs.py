"""Single-process local operator jobs, private checkpoints and explicit publication."""
import copy
import json
import re
import threading
import time
import uuid
from pathlib import Path
from tempfile import NamedTemporaryFile

from .v4_contracts import digest
from .v4_preparation import PreparationStore, prepare, validate_artifact
from .v4_provider import OllamaProvider
from .v4_isolation import configured_image
from .v4_preparation_knowledge import KnowledgeStore


def atomic_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as file:
        temporary = Path(file.name)
        try:
            json.dump(value, file, ensure_ascii=True, allow_nan=False)
            file.close()
            temporary.replace(path)
        finally:
            temporary.unlink(missing_ok=True)


class PreparationJobs:
    def __init__(self, root, *, runner=prepare, provider_factory=OllamaProvider, image_factory=configured_image):
        self.root = Path(root)
        self.store = PreparationStore(self.root / "artifacts")
        self.knowledge = KnowledgeStore(self.root / "knowledge")
        self.runner = runner
        self.provider_factory = provider_factory
        self.image_factory = image_factory
        self.lock = threading.RLock()
        self.active = {}

    def _path(self, job_id, checkpoint=False):
        if type(job_id) is not str or not re.fullmatch(r"[a-f0-9]{32}", job_id):
            raise ValueError("Invalid preparation job")
        return self.root / "jobs" / (job_id + (".checkpoint.json" if checkpoint else ".json"))

    def _read(self, job_id):
        path = self._path(job_id)
        if not path.is_file():
            raise ValueError("Unknown preparation job")
        return json.loads(path.read_text(encoding="utf-8"))

    def status(self, job_id):
        with self.lock:
            row = self._read(job_id)
            if row["status"] in ("queued", "running", "cancelling") and job_id not in self.active:
                row.update(status="partial", stop_reason="process_interrupted", resumable=True)
                atomic_json(self._path(job_id), row)
            return row

    def start(self, package, limits, seed, *, resume_job=None, publication_revision=0):
        limits.validate()
        key = digest(package)
        image = self.image_factory()
        prior = None
        with self.lock:
            if self.active:
                active_id = next(iter(self.active))
                active = self._read(active_id)
                if (active["package_key"], active["seed"], active.get("resume_job"), active.get("limits"),
                        active.get("publication_revision")) == (key, seed, resume_job, vars(limits), publication_revision):
                    return active
                raise ValueError("Another preparation job is active")
            if resume_job:
                old = self.status(resume_job)
                if old["package_key"] != key or old["seed"] != seed or not old.get("resumable"):
                    raise ValueError("Job cannot resume with this package or seed")
                checkpoint_path = self._path(resume_job, True)
                if checkpoint_path.is_file():
                    prior = json.loads(checkpoint_path.read_text(encoding="utf-8"))
                    validate_artifact(package, prior, image, allow_partial=True)
            job_id = uuid.uuid4().hex
            cancel = threading.Event()
            row = {"job_id": job_id, "package_key": key, "problem_id": package["manifest"]["id"],
                   "seed": seed, "status": "queued", "resumable": False, "resume_job": resume_job,
                   "limits": vars(limits), "publication_revision": publication_revision,
                   "tests": 0, "core": 0, "workers": 0, "model_steps": 0}
            atomic_json(self._path(job_id), row)
            self.active[job_id] = cancel
        started = time.monotonic()

        def progress(artifact):
            with self.lock:
                atomic_json(self._path(job_id, True), artifact)
                row.update(tests=len(artifact["tests"]), core=len(artifact["core"]),
                           workers=len(artifact["workers"]), model_steps=len(artifact["decisions"]),
                           quality=artifact["quality"], phase=artifact.get("phase"), resumable=True,
                           elapsed_seconds=round(time.monotonic() - started, 1))
                atomic_json(self._path(job_id), row)

        def work():
            try:
                with self.lock:
                    row["status"] = "cancelling" if cancel.is_set() else "running"
                    atomic_json(self._path(job_id), row)
                artifact = self.runner(copy.deepcopy(package), limits=limits, seed=seed, image=image,
                                       provider=self.provider_factory(), cancel=cancel, resume=prior,
                                       checkpoint=progress, knowledge_context=self.knowledge.retrieve(package))
                artifact_key = self.store.save(artifact)
                progress(artifact)
                with self.lock:
                    was_cancelled = cancel.is_set()
                    row.update(status="cancelled" if was_cancelled else artifact["status"],
                               stop_reason="cancelled" if was_cancelled else artifact["stop_reason"],
                               artifact_key=artifact_key,
                               resumable=artifact["stop_reason"] not in ("oracle_unavailable", "reference_not_stable", "environment_changed", "reviewed_relation_conflict"),
                               readiness=publication_readiness(package, artifact, cancelled=was_cancelled))
                    atomic_json(self._path(job_id), row)
                    self.active.pop(job_id, None)
            except Exception as exc:
                with self.lock:
                    row.update(status="failed", stop_reason=type(exc).__name__,
                               resumable=self._path(job_id, True).is_file())
                    atomic_json(self._path(job_id), row)
            finally:
                with self.lock:
                    self.active.pop(job_id, None)
        thread = threading.Thread(target=work, name="algoxray-preparation", daemon=True)
        with self.lock:
            thread.start()
            return dict(row)

    def cancel(self, job_id):
        with self.lock:
            row = self._read(job_id)
            event = self.active.get(job_id)
            if event is None or row["status"] not in ("queued", "running", "cancelling"):
                return self.status(job_id)
            event.set()
            row["status"] = "cancelling"
            atomic_json(self._path(job_id), row)
            return row

    def artifact_for(self, package, key, *, allow_legacy_replay=False):
        artifact = self.store.load(key)
        return validate_artifact(package, artifact, self.image_factory(), allow_legacy_replay=allow_legacy_replay)


def publication_readiness(package, artifact, *, cancelled=False):
    """Report per-package evidence separately from research release gates."""
    quality = artifact["quality"]
    blockers = []
    if cancelled or artifact["status"] != "completed":
        blockers.append("preparation_incomplete")
    if not quality["mandatory_complete"]:
        blockers.append("mandatory_tests_missing")
    if not quality["model_successes"] or artifact.get("policy") not in (None, "model"):
        blockers.append("local_planning_incomplete")
    manifest = package["manifest"]
    fields = manifest["fields"]
    exhaustive_scalar = ("repeat" not in manifest and len(fields) == 1 and fields[0]["kind"] == "int"
                         and len(artifact["tests"]) == fields[0]["max"] - fields[0]["min"] + 1)
    if not exhaustive_scalar and not any(not row["mandatory"] for row in artifact["tests"]):
        blockers.append("no_additional_legal_tests")
    gaps = []
    if "reference_alt" not in package and "checker" not in package:
        gaps.append("single_reference")
    if not quality["confirmed_wrong_answer_mutants"]:
        gaps.append("no_confirmed_logic_mutants")
    if quality["possible_pairs"] > quality["resolved_pairs"]:
        gaps.append("incomplete_mutation_matrix")
    if any(not count for count in quality.get("coverage_levels",quality["levels"]).values()):
        gaps.append("unobserved_test_levels")
    gaps.append("independent_quality_evaluation_required")
    return {"status": "review_required" if blockers else "ready_for_pilot",
            "blocking": blockers, "limitations": gaps}
