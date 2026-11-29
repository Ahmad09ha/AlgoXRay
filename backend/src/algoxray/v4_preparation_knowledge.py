"""Local reviewed, content-addressed retrieval for preparation planning.

Only bounded categorical observations are retrieved. No raw code, problem text,
model reasoning, inputs/outputs, student data, or hidden-evaluation data enter
the retrieval context. Retrieval is advice, never oracle authority.
"""
import json
import re
from pathlib import Path
from tempfile import NamedTemporaryFile
import threading

from .v4_contracts import digest

HASH = re.compile(r"[a-f0-9]{64}")
STRATEGIES = {"targeted_case", "boundary", "hypothesis", "pattern", "literal_boundaries",
              "semantic_mutation", "hypothesis_target", "symbolic_predicate", "metamorphic_probe", "structured_cases"}
KINDS = {"int", "word", "ints", "matrix", "edges", "graph"}
MUTATION_FAMILIES={"comparison","initialization","membership_position","aggregation_omission","loop_bound","index","arithmetic","aggregation","boolean","condition","literal","model_semantic"}
RELATION_COUNTS={"supported_on_observed_pair","falsified_on_observed_pair","inconclusive"}

def sanitized_quality(evidence):
    q=evidence.get("quality_summary",{})
    finite=q.get("finite_body",{})
    relation=q.get("relations",{})
    families=q.get("mutation_families",{})
    def count(x):return type(x) is int and 0<=x<=2000
    finite={k:v for k,v in finite.items() if k in ("possible","covered","isolated") and count(v)}
    relation={k:v for k,v in relation.items() if k in RELATION_COUNTS and count(v)}
    families={k:v for k,v in families.items() if k in MUTATION_FAMILIES and isinstance(v,dict) and set(v)=={"proposed","confirmed"} and all(count(n) for n in v.values()) and v["confirmed"]<=v["proposed"]}
    return {"finite_body":finite,"relations":relation,"mutation_families":families}
GUIDANCE = (
    "Preserve reviewed constraints and controls; validate every proposed input and run the reviewed oracle.",
    "Prefer distinct tests that expose a surviving mutation or a missing boundary or branch; do not infer correctness from coverage alone.",
    "For dependent lengths, use structured generators for large inputs. A metamorphic relation needs independent review before it has authority.",
)


def shape(package):
    manifest = package["manifest"]
    fields = manifest["fields"]
    return {"schema_version": manifest.get("schema_version", 1),
            "kinds": sorted({f["kind"] for f in fields if f["kind"] in KINDS}),
            "dependent": any(any(k.endswith("_from") for k in f) for f in fields),
            "repeated": "repeat" in manifest}


def context(package, observations=()):
    return {"scope": "advisory only; no new oracle or commands", "guidance": list(GUIDANCE),
            "shape": shape(package), "reviewed_observations": list(observations)}


def summary(package, artifact):
    actions = {}
    for r in artifact["decisions"]:
        tool = r.get("decision", {}).get("tool")
        if tool not in STRATEGIES or r.get("status") not in ("executed", "rejected_or_unavailable"):
            continue
        s = actions.setdefault(tool, {"attempts": 0, "executed": 0, "new_tests": 0, "new_kills": 0})
        s["attempts"] += 1
        s["executed"] += int(r["status"] == "executed")
        s["new_tests"] += max(0, int(r.get("new_tests", 0)))
        s["new_kills"] += max(0, int(r.get("new_kills", 0)))
    q=artifact["quality"]
    extra=sanitized_quality({"quality_summary":{"finite_body":q.get("finite_body_coverage",{}),
                               "relations":q.get("relation_observations",{}),"mutation_families":q.get("mutation_families",{})}})
    return {"package_sha256": digest(package), "artifact_sha256": digest(artifact),
            "shape": shape(package), "actions": actions, "quality_summary":extra, "scope": "reviewed development observation",
            "training_approved": False}


class KnowledgeStore:
    def __init__(self, root):
        self.root = Path(root)
        self.lock = threading.RLock()

    def approve(self, package, artifact, *, image, rights_basis, eligible_development, owner_reviewed):
        # Imports avoid a dependency cycle. Validation binds to current engine and
        # pinned environment; a reviewed report is not an arbitrary uploaded file.
        from .v4_preparation import validate_artifact
        if owner_reviewed is not True or eligible_development is not True:
            raise ValueError("Explicit retrieval review and development-only eligibility required")
        if type(rights_basis) is not str or not 12 <= len(rights_basis.strip()) <= 1000:
            raise ValueError("Document source rights before review")
        validate_artifact(package, artifact, image)
        record = {"evidence": summary(package, artifact), "rights_basis": rights_basis.strip(),
                  "retrieval_approved": True, "group": package["manifest"]["id"]}
        identity = digest(record)
        self.root.mkdir(parents=True, exist_ok=True)
        target = self.root / (identity + ".json")
        if (self.root / "revoked" / (identity + ".json")).is_file() or (self.root / "revoked-artifacts" / (record["evidence"]["artifact_sha256"] + ".json")).is_file():
            raise ValueError("This evidence was revoked; retain withdrawal history")
        if target.is_file():
            if json.loads(target.read_text(encoding="utf-8")) != record:
                raise ValueError("Existing review differs; retain original provenance")
            return identity
        if sum(1 for _ in self.root.glob("*.json")) >= 2000:
            raise ValueError("Local knowledge store limit reached")
        with NamedTemporaryFile(mode="w", encoding="utf-8", dir=self.root, delete=False) as f:
            temporary = Path(f.name)
            try:
                json.dump(record, f, ensure_ascii=True, allow_nan=False)
                f.close()
                temporary.replace(target)
            finally:
                temporary.unlink(missing_ok=True)
        return identity

    def revoke(self, evidence_id):
        if type(evidence_id) is not str or not HASH.fullmatch(evidence_id):
            raise ValueError("Invalid evidence identity")
        target = self.root / (evidence_id + ".json")
        if not target.is_file():
            raise ValueError("Unknown evidence")
        record = json.loads(target.read_text(encoding="utf-8"))
        if digest(record) != evidence_id:
            raise ValueError("Knowledge evidence integrity mismatch")
        artifact_key = record["evidence"]["artifact_sha256"]
        if not HASH.fullmatch(artifact_key):
            raise ValueError("Invalid artifact identity")
        blocked = self.root / "revoked-artifacts"
        blocked.mkdir(parents=True, exist_ok=True)
        blocked_marker = blocked / (artifact_key + ".json")
        if not blocked_marker.exists():
            blocked_marker.touch(exist_ok=True)
        directory = self.root / "revoked"
        directory.mkdir(parents=True, exist_ok=True)
        marker = directory / (evidence_id + ".json")
        if not marker.exists():
            from datetime import datetime, timezone
            # Existence alone is a deny marker, including interrupted writes.
            with marker.open("x", encoding="utf-8") as f:
                json.dump({"evidence_id": evidence_id, "revoked_at": datetime.now(timezone.utc).isoformat()}, f)
        return evidence_id

    def retrieve(self, package, *, limit=4):
        if type(limit) is not int or not 0 <= limit <= 8:
            raise ValueError("Invalid retrieval limit")
        target = shape(package)
        candidates = []
        for path in sorted(self.root.glob("*.json"))[:2000]:
            if not HASH.fullmatch(path.stem) or (self.root / "revoked" / path.name).exists():
                continue
            try:
                if path.stat().st_size > 32000:
                    continue
                record = json.loads(path.read_text(encoding="utf-8"))
                e = record["evidence"]
                if not HASH.fullmatch(e["artifact_sha256"]) or (self.root / "revoked-artifacts" / (e["artifact_sha256"] + ".json")).exists():
                    continue
                if (record.get("retrieval_approved") is not True or e.get("training_approved") is not False
                        or digest(record) != path.stem or record["group"] == package["manifest"]["id"]
                        or not HASH.fullmatch(e["package_sha256"]) or not HASH.fullmatch(e["artifact_sha256"])):
                    continue
                source = e["shape"]
                shared = len(set(target["kinds"]) & set(source["kinds"]))
                if not shared or target["repeated"] != source["repeated"]:
                    continue
                score = 3 * shared + 2 * int(target["kinds"] == source["kinds"]) + int(target["dependent"] == source["dependent"]) + int(target["schema_version"] == source["schema_version"])
                # Reconstruct a constrained payload; never forward arbitrary text.
                actions = {}
                for tool, counts in e["actions"].items():
                    keys = {"attempts", "executed", "new_tests", "new_kills"}
                    if tool in STRATEGIES and set(counts) == keys and all(type(v) is int and 0 <= v <= 2000 for v in counts.values()):
                        actions[tool] = counts
                if actions:
                    candidates.append((score, path.stem, record["group"], {"evidence_id": path.stem, "match_score": score,
                        "shape": {"kinds": [k for k in source["kinds"] if k in KINDS],
                                  "dependent": bool(source["dependent"]), "repeated": bool(source["repeated"]),
                                  "schema_version": 2 if source["schema_version"] == 2 else 1},
                        "actions": actions, "quality_summary":sanitized_quality(e), "scope": "historical development evidence; not proof of transfer"}))
            except (ValueError, KeyError, TypeError, OSError, AttributeError):
                continue
        # Prevent multiple revisions of one package from dominating the prompt.
        candidates.sort(key=lambda r: (-r[0], r[1]))
        selected = []
        groups = set()
        for _, _, group, observation in candidates:
            if len(selected) >= limit:
                break
            if group not in groups:
                groups.add(group)
                selected.append(observation)
        return context(package, selected)
