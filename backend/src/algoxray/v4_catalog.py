"""Local, versioned catalog and the student-facing analysis projection."""
import json
import re
from pathlib import Path
from tempfile import NamedTemporaryFile
from unicodedata import normalize
from urllib.parse import urlsplit

from .paths import ROOT
from .v4_contracts import digest, validate_package
from .v4_catalog_diagrams import (FIELD_KINDS, array_index_observations, effective_visualization, graph_diagram_with_evidence, input_diagram, sample_diagram,
                                  trace_tables, validate_diagram,
                                  vertex_overlays)
from .v4_run_report import sha
from .codeforces_tags import source_tags


# Keep the original package digests used by the development inventory.
BUILTIN_TAGS = {"cf4a": ("math",), "cf492b": ("math", "sorting", "binary search")}
CODEFORCES_PROBLEM = re.compile(r"/(?:problemset/problem/(\d+)/(\w+)|contest/(\d+)/problem/(\w+))/?", re.ASCII)


def validate_catalog_metadata(package):
    value = package["catalog"]
    keys = {"version", "url", "reference_language", "reference_origin", "trust_basis", "visualization"}
    if type(value) is not dict or not keys <= value.keys() <= keys | {"tags", "visual_config"} or type(value["version"]) is not int or value["version"] < 1:
        raise ValueError("Invalid catalog metadata or version")
    tags = value.get("tags", [])
    if type(tags) is not list or len(tags) > 16 or any(
        type(tag) is not str or not 1 <= len(tag) <= 40 or tag != tag.strip() or not tag.isprintable()
        for tag in tags
    ):
        raise ValueError("Tags must be a list of up to 16 trimmed labels, 1 to 40 characters each")
    if len({normalize("NFC", tag).casefold() for tag in tags}) != len(tags):
        raise ValueError("Tags must be unique")
    if value["reference_language"] != "python":
        raise ValueError("Only Python catalog references are supported")
    if value["trust_basis"] not in ("development_reference", "curator_supplied_reference", "accepted_reported_by_curator"):
        raise ValueError("Unsupported reference trust basis")
    if type(value["visualization"]) is not str or value["visualization"] not in ("execution", "lanterns", *FIELD_KINDS):
        raise ValueError("Unsupported catalog visualization")
    validate_diagram(package["manifest"], value["visualization"], value.get("visual_config"))
    if value["visualization"] == "lanterns":
        fields = {field["name"]: field["kind"] for field in package["manifest"]["fields"]}
        if fields != {"n": "int", "length": "int", "positions": "ints"} or "repeat" in package["manifest"]:
            raise ValueError("Lanterns visualization requires one road and its positions")
    if type(value["reference_origin"]) is not str or not 1 <= len(value["reference_origin"]) <= 300:
        raise ValueError("Record the source of the reference")
    url = value["url"]
    if type(url) is not str or len(url) > 250:
        raise ValueError("Invalid problem URL")
    parsed = urlsplit(url)
    if url and (parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password):
        raise ValueError("Problem URL must use HTTPS")
    manifest = package["manifest"]
    optional_words = {field["name"] for field in manifest["fields"] if field["kind"] == "word" and field["min"] == 0}
    if any(len(line) != 1 and optional_words.intersection(line) for line in manifest["lines"]):
        raise ValueError("A catalog optional word requires its own input line")
    if "test_plan" not in package:
        raise ValueError("Catalog packages require a versioned test plan")


def public_problem(package):
    manifest, meta = package["manifest"], package["catalog"]
    url = urlsplit(meta["url"])
    parts = CODEFORCES_PROBLEM.fullmatch(url.path) if url.hostname in ("codeforces.com", "www.codeforces.com") else None
    code = "".join(part for part in parts.groups() if part).upper() if parts else None
    builtin_tags = BUILTIN_TAGS.get(manifest["id"], ()) if meta["trust_basis"] == "development_reference" else ()
    return {"id": manifest["id"], "code": code, "tags": list(meta.get("tags") or builtin_tags or source_tags(meta["url"])),
            "version": meta["version"], "key": digest(package),
            "title": manifest["title"], "statement": manifest["statement"], "url": meta["url"],
            "trust_basis": meta["trust_basis"], "language": "python", "input_layout": manifest["lines"],
            "limits": manifest["fields"], "output": {key: manifest[key] for key in
             ("output", "output_count", "tolerance", "relative_to") if key in manifest}}


class Catalog:
    def __init__(self, store, fixtures=ROOT / "fixtures" / "v4_catalog"):
        self.store = store
        self.fixtures = Path(fixtures)
        self.index = store.root / ".catalog.json"

    def _builtins(self):
        for path in sorted(self.fixtures.glob("*.json")):
            yield validate_package(json.loads(path.read_text(encoding="utf-8")))

    def _entries(self):
        if not self.index.exists():
            return {}
        return json.loads(self.index.read_text(encoding="utf-8"))

    def _write(self, entries):
        self.index.parent.mkdir(parents=True, exist_ok=True)
        with NamedTemporaryFile(mode="w", encoding="utf-8", dir=self.index.parent, delete=False) as file:
            path = Path(file.name)
            try:
                json.dump(entries, file, indent=2)
                file.close()
                path.replace(self.index)
            finally:
                path.unlink(missing_ok=True)

    def _identity_checked(self, problem_id, package):
        if package["manifest"]["id"] != problem_id:
            raise ValueError("Catalog package identity mismatch. Refresh the catalog.")
        return package

    def list(self):
        entries = self._entries()
        packages = {p["manifest"]["id"]: p for p in self._builtins()}
        for problem_id, entry in entries.items():
            if entry["enabled"]:
                packages[problem_id] = self._identity_checked(problem_id, self.store.load(entry["key"]))
            else:
                packages.pop(problem_id, None)
        return [public_problem(p) for p in packages.values()]

    def load(self, problem_id, key):
        package, _ = self.resolve(problem_id, key)
        return package

    def resolve(self, problem_id, key, *, prepared_key=None):
        """Resolve the source and saved suite from the same catalog snapshot."""
        entry = self._entries().get(problem_id)
        if entry:
            if entry["enabled"] and entry["key"] == key and prepared_key in (None, entry.get("prepared_key")):
                return self._identity_checked(problem_id, self.store.load(key)), entry.get("prepared_key")
            if entry["enabled"] and prepared_key and any(
                edition["key"] == key and edition.get("prepared_key") == prepared_key
                for edition in entry.get("history", [])
            ):
                return self._identity_checked(problem_id, self.package_for_key(key)), prepared_key
        else:
            for package in self._builtins():
                if package["manifest"]["id"] == problem_id and digest(package) == key:
                    return package, None
        raise ValueError("Catalog version unavailable. Refresh the catalog.")

    def package_for_key(self, key):
        builtin = next((p for p in self._builtins() if digest(p) == key), None)
        return builtin or self.store.load(key)

    def prepared_key(self, problem_id, key):
        entry = self._entries().get(problem_id, {})
        if entry.get("enabled") and entry.get("key") == key:
            return entry.get("prepared_key")
        return None

    def publication(self, problem_id):
        entry = self._entries().get(problem_id, {})
        history = entry.get("history", [])
        return {"revision": entry.get("revision", 0),
                "current": self._edition(entry) if entry else None,
                "history": history}

    @staticmethod
    def _edition(entry):
        return {key: entry[key] for key in ("key", "version", "enabled", "prepared_key") if key in entry}

    def _commit_edition(self, entries, identity, old, edition):
        current = self._edition(old) if old else None
        revision = old.get("revision", 0) if old else 0
        if current == edition:
            return revision
        history = list(old.get("history", [])) if old else []
        if current is not None and current["enabled"] and current not in history:
            history.append(current)
        entries[identity] = {**edition, "revision": revision + 1, "history": history}
        self._write(entries)
        return revision + 1

    def publish(self, key, enabled, *, prepared_key=None, expected_revision=None):
        entries = self._entries()
        builtin = next((p for p in self._builtins() if digest(p) == key), None)
        package = builtin or self.store.load(key)
        meta = package.get("catalog")
        if meta is None:
            raise ValueError("This approved package has no catalog metadata")
        identity, version = package["manifest"]["id"], meta["version"]
        old = entries.get(identity)
        if old is None:
            existing = next((p for p in self._builtins() if p["manifest"]["id"] == identity), None)
            if existing:
                old = {"key": digest(existing), "version": existing["catalog"]["version"], "enabled": True}
        revision = old.get("revision", 0) if old else 0
        if expected_revision is not None and expected_revision != revision:
            if old and old["enabled"] and old["key"] == key and old.get("prepared_key") == prepared_key:
                return {"status": "published", "problem": public_problem(package), "prepared_key": prepared_key,
                        "publication_revision": revision}
            raise ValueError("Catalog publication changed after preparation started. Refresh and prepare again.")
        highest_version = max([old["version"], *(e["version"] for e in old.get("history", []))]) if old else 0
        if old and old["key"] != key and (not enabled or version <= highest_version):
            raise ValueError("Publish a newer version or disable the currently published version")
        if not old and not enabled:
            raise ValueError("Catalog version is not published")
        # Legacy callers retain the current prepared pointer on the same
        # immutable package. A new revision never inherits stale oracle results.
        if prepared_key is None and old and old["key"] == key:
            prepared_key = old.get("prepared_key")
        if builtin:
            self.store.save(package)
        edition = {"key": key, "version": version, "enabled": enabled}
        if prepared_key:
            edition["prepared_key"] = prepared_key
        revision = self._commit_edition(entries, identity, old, edition)
        return {"status": "published" if enabled else "disabled", "problem": public_problem(package),
                "publication_revision": revision, **({"prepared_key": prepared_key} if prepared_key else {})}

    def rollback(self, problem_id, key, prepared_key, expected_revision, validate_prepared):
        entries = self._entries()
        old = entries.get(problem_id)
        if not old or old.get("revision", 0) != expected_revision:
            raise ValueError("Catalog publication changed. Refresh the revision history.")
        target = next((e for e in old.get("history", []) if e["key"] == key and
                       e.get("prepared_key") == prepared_key), None)
        if target is None:
            raise ValueError("Edition was not previously published")
        package = self.package_for_key(key)
        if package["manifest"]["id"] != problem_id:
            raise ValueError("Edition belongs to a different problem")
        if prepared_key:
            validate_prepared(package, prepared_key)
        revision = self._commit_edition(entries, problem_id, old, target)
        return {"status": "published", "problem": public_problem(package), "publication_revision": revision}


def _fields(data, keys):
    return {key: data[key] for key in keys if key in data}


def _witness(raw, *, show_trace=False):
    out = _fields(raw, ("case", "stdin", "kind"))
    student, reference = raw.get("student", {}), raw.get("reference", {})
    out["student"] = _fields(student, ("status", "stdout", "detail", "failure_location"))
    out["reference"] = _fields(reference, ("status", "stdout", "known_expected"))
    if show_trace:
        out["trace"] = _fields(student, ("events", "trace_status", "event_count", "profile"))
    judgment = raw.get("judgment")
    if judgment:
        out["judgment"] = _fields(judgment, ("status", "authority", "policy", "reason", "reference_output_is_example", "reviewed_properties"))
    return out


def public_explanation(model, result, *, default="not_needed"):
    suggestions = [
        _fields(item, ("text", "line", "event_ids"))
        for item in result.get("hypotheses", [])
        if item["status"] == "hypothesis" and not item.get("conflicting_claims")
    ]
    return {"model": model, "status": result.get("ai_status", default), "suggestions": suggestions,
            **_fields(result, ("diagram",))}


def student_analysis(package, result):
    """Build the wire response explicitly so future operator fields stay private."""
    report = result["run_report"]
    public = _fields(result, ("status", "analysis_id", "student_source", "attempts", "stop_reason", "replay_count",
                              "kind", "search", "reduction", "original_case", "inconclusive_student_outcomes"))
    public["problem"] = public_problem(package)
    public["run_report"] = _fields(report, ("version", "operation", "run_id", "source_sha256", "package_sha256",
                                       "manifest_sha256", "spec_version", "elapsed_ms", "physical_executions",
                                       "distinct_worker_inputs", "pair_attempts", "limits", "stages",
                                       "stop_reason", "image_ids", "engine_source_files_sha256", "host_python",
                                       "host_system", "parameters"))
    public["run_report"]["workers"] = [
        _fields(worker, ("number", "stage", "role", "input_sha256", "status", "call_ms", "trace_limit",
                         "requested_mode", "timeout_basis", "cleanup_confirmed"))
        for worker in report["workers"]
    ]
    public["reference_sha256"] = sha(package["reference"])
    raw = result.get("witness") or result.get("example_observation", {}).get("witness")
    if raw:
        public["witness"] = _witness(raw, show_trace=True)
        events = raw["student"].get("events", [])
        public["trace_tables"] = trace_tables(events)
        indices = array_index_observations(result.get("student_source", ""), events)
        if indices:
            public["array_indices"] = indices
        # DE-20: the student's own run told as code with values, structure, recursion and tables.
        from .v4_code_story import code_story
        story = code_story(result.get("student_source", ""), events)
        if story:
            public["code_story"] = story
    if result.get("original_witness"):
        public["original_witness"] = _witness(result["original_witness"])
    if result.get("partial_observation", {}).get("witness"):
        partial = result["partial_observation"]
        public["partial_observation"] = {**_fields(partial, ("replay_verified", "reduction", "original_case")),
                                         "witness": _witness(partial["witness"], show_trace=partial.get("replay_verified", False))}
    if result.get("detail", {}).get("case") is not None:
        public["detail"] = _witness(result["detail"])
    graph = result.get("student_graph") or result.get("example_observation", {}).get("student_graph")
    if graph:
        public["observed_flow"] = _fields(graph, ("nodes", "edges"))
    if result.get("evidence_localization"):
        public["localization"] = result["evidence_localization"]
    if raw and result["status"] == "observed_mismatch":
        public["hints"] = _hints(package, public["witness"])
    if report["parameters"].get("ai_requested"):
        public["ai"] = public_explanation(report["parameters"]["model"], result)
    if raw or public.get("partial_observation") or public.get("detail"):
        public["visualization"] = effective_visualization(package)[0]
        drawn = graph_diagram_with_evidence(package, raw or result.get("partial_observation", {}).get("witness") or result.get("detail"), result.get("student_source"))
        if drawn:
            public["diagram"] = drawn
            overlays = vertex_overlays(drawn, raw["student"].get("events", [])) if raw else []
            if overlays:
                public["vertex_overlays"] = overlays
        original = result.get("original_witness")
        if raw and original and original.get("stdin") != raw.get("stdin") and result.get("reduction", {}).get("original_replay_status") == "verified":
            original_diagram = graph_diagram_with_evidence(package, original, result.get("student_source"))
            if original_diagram and original_diagram.get("kind") == "graph":
                public["original_diagram"] = original_diagram
    elif result.get("status") == "inconclusive":
        # No failing input: show the problem's own example instead of nothing (AX-R3-009).
        sample = sample_diagram(package)
        if sample:
            public["visualization"] = effective_visualization(package)[0]
            public["diagram"] = sample
    return public


def _hints(package, witness):
    if witness["kind"] == "exception":
        location = witness["student"].get("failure_location") or {}
        return [{"level": 1, "key": "student_exception", "line": location.get("line")}]
    hints = [{"level": 1, "key": "output_mismatch", "evidence": "witness"}]
    if package["catalog"]["visualization"] == "lanterns":
        case = witness["case"]
        positions = sorted(case["positions"])
        components = (positions[0], case["length"] - positions[-1],
                      max((b - a for a, b in zip(positions, positions[1:])), default=0) / 2)
        dominant = ("left_end", "right_end", "inner_gap")
        hints.append({"level": 2, "key": "largest_gap", "evidence": "witness.case",
                      "components": dict(zip(dominant, components)),
                      "largest": [name for name, value in zip(dominant, components) if value == max(components)]})
        hints.append({"level": 3, "key": "compare_coverages", "evidence": "witness.case"})
    else:
        hints.append({"level": 2, "key": "inspect_before_output", "evidence": "witness.trace"})
    hints.append({"level": 4, "key": "verify_patch", "evidence": "witness"})
    return hints
