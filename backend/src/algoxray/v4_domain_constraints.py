"""Declarative input guarantees for version 2 manifests (DE-02).

A manifest may carry ``"constraints": [predicate, ...]`` written in the closed
expression language of :mod:`v4_domain_expr`. Each predicate refers to fields
of one input body (one test case of a repeated input). Validation evaluates
every predicate on every concrete body; generation keeps the existing
constructive policy and retries a body within a fixed budget until all
predicates hold, otherwise it fails explicitly. Nothing here executes source
text, model output or user code, and no declared bound is clipped.

Manifests without ``constraints`` follow their previous code paths unchanged.
"""
import json

from .v4_domain_expr import ExprError, IntInfo, ListInfo, WordInfo, compile_pred

MAX_CONSTRAINTS = 16
GENERATION_ATTEMPTS = 200


def _info(f, prior):
    kind = f["kind"]
    if kind == "int":
        return IntInfo(f["min"], f["max"])
    if kind == "word":
        if "decimal_min" in f:
            return IntInfo(int(f["decimal_min"]), int(f["decimal_max"]))
        alphabet = f.get("alphabet") or "".join(sorted({c for x in f.get("choices", []) for c in x}))
        return WordInfo(f["min"], f["max"], alphabet) if alphabet else None
    if kind == "ints":
        if "length" in f:
            low = high = f["length"]
        else:
            p = prior[f["length_from"]]
            off = f.get("length_offset", 0)
            low, high = max(0, p["min"] + off), p["max"] + off
        return ListInfo(f["min"], f["max"], low, high)
    if kind == "matrix":
        dims = [(f[a], f[a]) if a in f else (prior[f[a + "_from"]]["min"], prior[f[a + "_from"]]["max"]) for a in ("rows", "cols")]
        return ListInfo(f["min"], f["max"], dims[0][0] * dims[1][0], dims[0][1] * dims[1][1])
    return None


def field_env(fields):
    """Field domains visible to body constraints (matrices as row-major cell lists)."""
    env, prior = {}, {}
    for f in fields:
        info = _info(f, prior)
        if info is not None:
            env[f["name"]] = info
        prior[f["name"]] = f
    return env


def scope_of(fields, body):
    scope = {}
    for f in fields:
        value = body[f["name"]]
        if f["kind"] == "word" and "decimal_min" in f:
            value = int(value)
        elif f["kind"] == "matrix":
            value = [x for row in value for x in row]
        scope[f["name"]] = value
    return scope


def compile_constraints(manifest):
    """Compiled predicates of a manifest; () when it declares none."""
    raw = manifest.get("constraints")
    if raw is None:
        return ()
    if type(raw) is not list or not 1 <= len(raw) <= MAX_CONSTRAINTS:
        raise ValueError("constraints must be a list of 1..16 predicates")
    if len({json.dumps(p, sort_keys=True) for p in raw}) != len(raw):
        raise ValueError("Duplicate constraint")
    env = field_env(manifest["fields"])
    compiled = []
    for i, p in enumerate(raw):
        try:
            pred = compile_pred(p, env)
        except ExprError as exc:
            raise ValueError("Constraint %d: %s" % (i + 1, exc)) from None
        if pred.decide() == "never":
            raise ValueError("Constraint %d can never hold for the declared field domains" % (i + 1))
        compiled.append(pred)
    return tuple(compiled)


def satisfied(predicates, fields, body):
    if not predicates:
        return True
    scope = scope_of(fields, body)
    try:
        return all(p.holds(scope) for p in predicates)
    except ExprError:
        return False


def check(predicates, fields, body):
    if not predicates:
        return body
    scope = scope_of(fields, body)
    for i, p in enumerate(predicates):
        try:
            ok = p.holds(scope)
        except ExprError as exc:
            raise ValueError("Input guarantee %d cannot be evaluated: %s" % (i + 1, exc)) from None
        if not ok:
            raise ValueError("Input guarantee violated: constraint %d" % (i + 1))
    return body


def describe(manifest):
    """Data-only projection for model prompts and review pages."""
    return [{"index": i + 1, "predicate": p} for i, p in enumerate(manifest.get("constraints", []))]
