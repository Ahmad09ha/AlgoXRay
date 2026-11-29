"""Versioned input strategies for catalog packages."""
import random

from .v4_contracts import dimension, parse_stdin, serialize
from .v4_run_report import sha
from .v4_spec_v2 import bounds, element_bounds, word_bounds
from .v4_domain_shapes import matrix_binary,flow_fields,flow_rows,decimal_bounds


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


def _position(lo, hi, level, rng):
    if level == "minimum":
        return lo
    if level == "maximum":
        return hi
    if level == "near_limits":
        return rng.choice((lo + 1, hi - 1)) if hi - lo >= 2 else rng.randint(lo, hi)
    if level == "middle":
        return (lo + hi) // 2
    return rng.randint(lo, hi)


def _list_values(n, lo, hi, level, rng, field, pattern):
    if field.get("unique"):
        if level == "minimum":
            values = list(range(lo, lo + n))
        elif level == "maximum":
            values = list(range(hi - n + 1, hi + 1))
        else:
            values = rng.sample(range(lo, hi + 1), n)
    else:
        start, end = lo, hi
        span = (hi - lo) // 8
        if pattern == "left_cluster":
            end = lo + span
        elif pattern == "right_cluster":
            start = hi - span
        elif pattern == "interior_cluster":
            start, end = (lo + hi) // 2 - span, (lo + hi) // 2 + span
        if pattern == "duplicate":
            values = [rng.randint(lo, hi)] * n
        elif pattern == "dominant_inner_gap":
            values = [rng.randint(lo, lo + span) if i % 2 == 0 else rng.randint(hi - span, hi) for i in range(n)]
        else:
            values = [_position(start, end, level, rng) for _ in range(n)]
    if field.get("descending"):
        values.sort(reverse=True)
    elif field.get("sorted") or pattern == "ascending":
        values.sort()
    elif pattern == "descending":
        values.sort(reverse=True)
    return values


def construct(manifest, seed, level, patterns=None):
    """Uniform conditional sampling when level is varied and patterns are empty."""
    rng = random.Random(seed)
    patterns = patterns or {}

    def body():
        case = {}
        for field in manifest["fields"]:
            name, kind = field["name"], field["kind"]
            lo, hi = field["min"], field["max"]
            if kind == "int":
                value = _position(*bounds(manifest, field, case), level, rng)
            elif kind == "word":
                size = _position(*word_bounds(field,case), level, rng)
                from .v4_contracts import word_value
                if "decimal_min" in field:value=str(_position(*decimal_bounds(field),level,rng))
                elif "choices" in field:
                    choices=sorted(field["choices"],key=lambda v:(len(v),v))
                    value=choices[0] if level=="minimum" else choices[-1] if level=="maximum" else rng.choice(choices)
                else:value=word_value(field,rng,size)
            elif kind == "matrix":
                value = matrix_binary(field,rng,level) if "ones" in field else [[_position(lo, hi, level, rng) for _ in range(dimension(field, "cols", case))]
                         for _ in range(dimension(field, "rows", case))]
            else:
                n = dimension(field, "length", case)
                lo, hi = element_bounds(field, case)
                choices = patterns.get(name, [])
                pattern = rng.choice(choices) if level == "varied" and choices else None
                value = _list_values(n, lo, hi, level, rng, field, pattern)
            case[name] = value
        return case

    if "repeat" in manifest:
        repeat = manifest["repeat"]
        t = _position(repeat["min"], repeat["max"], level, rng)
        return {"t": t, "cases":flow_rows(manifest,t,rng.randint,level) if flow_fields(manifest) else [body() for _ in range(t)]}
    return body()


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
