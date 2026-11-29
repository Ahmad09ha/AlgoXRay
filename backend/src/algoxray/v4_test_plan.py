"""Versioned input strategies for catalog packages."""
import random

from .v4_contracts import parse_stdin, serialize, GrammarPlan
from .v4_run_report import sha
from .v4_domain_runtime import DomainRuntime,construct as construct_domain


VERSION = 1
LEVELS = ("published", "minimum", "maximum", "near_limits", "middle", "varied")
PATTERNS = {"duplicate", "ascending", "descending", "left_cluster", "right_cluster",
            "interior_cluster", "dominant_inner_gap"}


def validate_test_plan(package):
    config = package["test_plan"]
    if type(config) is not dict or not {"version", "patterns"} <= set(config) <= {"version", "patterns", "fixed"} or type(config["version"]) is not int or config["version"] != VERSION:
        raise ValueError("Unsupported test plan")
    patterns = config["patterns"]
    if type(patterns) is not dict:
        raise ValueError("Expected patterns indexed by field name")
    manifest = package["manifest"]
    fixed = config.get("fixed", [])
    if type(fixed) is not list or len(fixed) > 8:
        raise ValueError("Test plans allow up to eight saved generated inputs")
    identities = set()
    for row in fixed:
        if type(row) is not dict or set(row) != {"case", "level"} or row["level"] not in LEVELS[1:]:
            raise ValueError("Invalid saved generated input")
        stdin = serialize(manifest, row["case"])
        if parse_stdin(manifest, stdin) != row["case"] or stdin in identities:
            raise ValueError("Invalid or duplicate saved generated input")
        identities.add(stdin)
    if type(manifest) is GrammarPlan:
        if patterns:raise ValueError("Flat list patterns require an explicit native projection")
        return
    fields = {f["name"]: f for f in manifest["fields"]}
    for field, strategies in patterns.items():
        spec = fields.get(field, {})
        if spec.get("kind") != "ints" or type(strategies) is not list or len(strategies) > len(PATTERNS):
            raise ValueError("Patterns require an integer list")
        if any(type(strategy) is not str or strategy not in PATTERNS for strategy in strategies):
            raise ValueError("Unsupported list pattern")
        if spec.get("unique") and set(strategies) - {"ascending", "descending"}:
            raise ValueError("Cluster and duplicate patterns require non-unique elements")
        if spec.get("sorted") and "descending" in strategies:
            raise ValueError("Descending pattern conflicts with sorted input")
        if spec.get("descending") and "ascending" in strategies:
            raise ValueError("Ascending pattern conflicts with descending input")


def construct(manifest, seed, level, patterns=None):
    """Uniform conditional sampling when level is varied and patterns are empty."""
    if type(manifest) is GrammarPlan:
        if patterns:raise ValueError("Flat list patterns require an explicit native projection")
        return manifest.construct(seed,level)
    return construct_domain(DomainRuntime(manifest),random.Random(seed),level,patterns)


def plan(package, seed, count, generator="catalog"):
    """Yield saved tests first, then seed-derived proposals in declared order."""
    manifest = package["manifest"]
    for control in package["controls"]:
        origin = control.get("origin", "owner_reviewed")
        yield {"case": control["case"], "level": "published" if origin == "published" else "varied",
               "origin": origin, "strategy": "saved_control"}
    for row in package["test_plan"].get("fixed", []):
        yield {**row, "origin": "reference_derived", "strategy": "saved_generated"}
    rng = random.Random(seed)
    for index in range(count):
        level = "varied" if generator == "uniform_random" else LEVELS[1 + index % (len(LEVELS) - 1)]
        case_seed = rng.getrandbits(32)
        patterns = package["test_plan"]["patterns"] if generator == "catalog" else None
        case = construct(manifest, case_seed, level, patterns)
        yield {"case": case, "level": level, "seed": case_seed,
               "origin": "reference_derived", "strategy": generator}


def unique_proposals(manifest, proposals, stats):
    """Deduplicate canonical stdin and record proposal losses before execution."""
    seen = {}
    for row in proposals:
        stats["proposed"] += 1
        try:
            stdin = serialize(manifest, row["case"])
            if parse_stdin(manifest, stdin) != row["case"]:
                raise ValueError("Input did not round trip")
        except ValueError:
            stats["rejected_invalid"] += 1
            continue
        identity = sha(stdin)
        if identity in seen:
            stats["duplicate"] += 1
            first_level = seen[identity]
            if first_level != row["level"]:
                stats.setdefault("cross_level_duplicates", []).append({
                    "input_sha256": identity, "first_level": first_level, "also_level": row["level"],
                })
            continue
        seen[identity] = row["level"]
        yield row, identity
