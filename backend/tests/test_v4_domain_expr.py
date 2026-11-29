import itertools
import random
from pathlib import Path

import pytest

from algoxray import v4_domain_expr as dx
from algoxray.v4_domain_expr import ExprError, IntInfo, ListInfo, WordInfo, compile_expr, compile_pred

ENV = {
    "n": IntInfo(0, 7),
    "m": IntInfo(-3, 4),
    "a": ListInfo(-2, 3, 0, 3),
    "b": ListInfo(1, 5, 1, 2),
    "s": WordInfo(0, 3, "ab"),
}


def scopes():
    """Every legal assignment of the small environment (independent enumeration)."""
    lists_a = [list(p) for k in range(4) for p in itertools.product(range(-2, 4), repeat=k)]
    lists_b = [list(p) for k in (1, 2) for p in itertools.product(range(1, 6), repeat=k)]
    words = ["".join(p) for k in range(4) for p in itertools.product("ab", repeat=k)]
    for n in range(0, 8):
        for m in range(-3, 5):
            yield {"n": n, "m": m, "a": lists_a[(n * 7 + m) % len(lists_a)], "b": lists_b[(n + m) % len(lists_b)], "s": words[(n * 3 - m) % len(words)]}
    rng = random.Random(7)
    for _ in range(1500):
        yield {"n": rng.randint(0, 7), "m": rng.randint(-3, 4), "a": rng.choice(lists_a), "b": rng.choice(lists_b), "s": rng.choice(words)}


SCOPES = list(scopes())


def random_expr(rng, depth=0):
    leaves = [lambda: rng.randint(-6, 6), lambda: {"ref": rng.choice("nm")}, lambda: {"len": rng.choice("abs")},
              lambda: {rng.choice(["sum", "distinct"]): "a"}, lambda: {rng.choice(["sum", "min_of", "max_of", "distinct"]): "b"},
              lambda: {"count": {"of": "s", "chars": rng.choice(["a", "b", "ab", "c"])}},
              lambda: {"count": {"of": "a", "equals": rng.randint(-3, 4)}}]
    leaves.append(lambda: (lambda k: {"count": {"of": rng.choice("ab"), "mod": [k, rng.randrange(k)]}})(rng.randint(1, 7)))
    if depth >= 3 or rng.random() < 0.35:
        return rng.choice(leaves)()
    op = rng.choice(["add", "min", "max", "sub", "mul", "div", "mod", "digit_sum", "digit_count"])
    if op in ("add", "min", "max"):
        return {op: [random_expr(rng, depth + 1) for _ in range(rng.randint(2, 3))]}
    if op in ("sub", "mul"):
        return {op: [random_expr(rng, depth + 1), random_expr(rng, depth + 1)]}
    if op in ("div", "mod"):
        return {op: [random_expr(rng, depth + 1), rng.randint(1, 5)]}
    return {op: random_expr(rng, depth + 1)}


def compiled_samples(count=400, seed=11):
    rng = random.Random(seed)
    out = []
    while len(out) < count:
        raw = random_expr(rng)
        try:
            out.append((raw, compile_expr(raw, ENV)))
        except ExprError:
            continue
    return out


def test_interval_is_sound_for_every_assignment():
    for raw, e in compiled_samples():
        for scope in SCOPES:
            assert e.lo <= dx._eval(e, scope) <= e.hi, raw


def test_describe_roundtrips_canonically():
    for raw, e in compiled_samples(200, seed=3):
        assert e.describe() == raw
        assert compile_expr(e.describe(), ENV) == e


def test_affine_form_agrees_with_evaluation():
    rng = random.Random(5)
    checked = 0
    for _ in range(3000):
        raw = random_expr(rng)
        try:
            e = compile_expr(raw, ENV)
        except ExprError:
            continue
        form = e.affine()
        if form is None:
            continue
        checked += 1
        constant, terms = form
        for scope in SCOPES[:200]:
            assert constant + sum(c * scope[k] for k, c in terms) == e.evaluate(scope)
    assert checked >= 50


def test_decide_is_sound():
    rng = random.Random(9)
    decided = 0
    for _ in range(600):
        op = rng.choice(dx.COMPARISONS)
        raw = {op: [random_expr(rng, 2), random_expr(rng, 2)]}
        if rng.random() < 0.3:
            raw = {"not": raw}
        try:
            p = compile_pred(raw, ENV)
        except ExprError:
            continue
        verdict = p.decide()
        results = {p.holds(scope) for scope in SCOPES[:300]}
        if verdict == "always":
            decided += 1
            assert results == {True}
        elif verdict == "never":
            decided += 1
            assert results == {False}
    assert decided >= 20


def test_each_operator_exact_values():
    scope = {"n": 6, "m": -2, "a": [3, -1, 3], "b": [5], "s": "aba"}
    cases = [
        (5, 5), ({"ref": "m"}, -2), ({"len": "s"}, 3), ({"len": "a"}, 3), ({"sum": "a"}, 5), ({"distinct": "a"}, 2),
        ({"min_of": "b"}, 5), ({"max_of": "b"}, 5), ({"count": {"of": "s", "chars": "a"}}, 2),
        ({"count": {"of": "a", "equals": 3}}, 2), ({"add": [{"ref": "n"}, {"ref": "m"}, 1]}, 5),
        ({"count": {"of": "a", "mod": [2, 1]}}, 3), ({"count": {"of": "a", "mod": [3, 0]}}, 2),
        ({"sub": [{"ref": "m"}, {"ref": "n"}]}, -8), ({"mul": [{"ref": "m"}, 3]}, -6),
        ({"min": [{"ref": "n"}, {"ref": "m"}]}, -2), ({"max": [{"ref": "n"}, {"ref": "m"}]}, 6),
        ({"div": [{"ref": "m"}, 4]}, -1), ({"mod": [{"ref": "m"}, 4]}, 2),
        ({"digit_sum": {"mul": [{"ref": "n"}, 7]}}, 6), ({"digit_count": {"mul": [{"ref": "n"}, 7]}}, 2),
    ]
    for raw, expected in cases:
        assert compile_expr(raw, ENV).evaluate(scope) == expected, raw


def tanya_steps_to_zero(n):
    steps = 0
    while n:
        n = n - 1 if n % 10 else n // 10
        steps += 1
    return steps


def test_wrong_subtraction_bound_matches_independent_simulation():
    """The positive_steps_from special case is one ordinary expression."""
    env = {"n": IntInfo(2, 10**9), "k": IntInfo(1, 50)}
    bound = compile_pred({"le": [{"ref": "k"}, {"sub": [{"add": [{"digit_sum": {"ref": "n"}}, {"digit_count": {"ref": "n"}}]}, 2]}]}, env)
    for n in range(2, 5000):
        legal_max = tanya_steps_to_zero(n) - 1
        for k in (1, legal_max, legal_max + 1):
            if 1 <= k <= 50:
                assert bound.holds({"n": n, "k": k}) == (k <= legal_max)
    assert bound.holds({"n": 10**9, "k": 9}) and not bound.holds({"n": 10**9, "k": 10})


def test_former_special_attributes_are_ordinary_expressions():
    # max_from_factor: a_i <= 2*h is affine
    scaled = compile_expr({"mul": [2, {"ref": "h"}]}, {"h": IntInfo(1, 1000)})
    assert scaled.affine() == (0, (("h", 2),)) and (scaled.lo, scaled.hi) == (2, 2000)
    # required_groups ["0","1"]: at least one character from each group
    env = {"s": WordInfo(1, 100, "01")}
    groups = compile_pred({"all": [{"ge": [{"count": {"of": "s", "chars": g}}, 1]} for g in ("0", "1")]}, env)
    assert groups.decide() == "unknown"
    assert groups.holds({"s": "0101"}) and not groups.holds({"s": "000"}) and not groups.holds({"s": "1"})
    # sum ceiling and derived count: sum(a) <= 10^6 and q <= sum(a)
    total = compile_expr({"sum": "a"}, {"a": ListInfo(1, 1000, 1, 10**5)})
    assert (total.lo, total.hi) == (1, 10**8)
    # exact cardinality: exactly one 1 in a 25-cell 0/1 matrix row-major list
    ones = compile_pred({"eq": [{"count": {"of": "cells", "equals": 1}}, 1]}, {"cells": ListInfo(0, 1, 25, 25)})
    assert ones.holds({"cells": [0] * 12 + [1] + [0] * 12}) and not ones.holds({"cells": [0] * 25})


@pytest.mark.parametrize("raw,env,message", [
    ({"pow": [2, 3]}, ENV, "Unknown expression operator"),
    ({"ref": "z"}, ENV, "Unknown or not yet visible"),
    ({"ref": "a"}, ENV, "Incompatible field type"),
    ({"sum": "n"}, ENV, "Incompatible field type"),
    ({"min_of": "a"}, ENV, "never empty"),
    (True, ENV, "exactly one expression operator"),
    ("5", ENV, "exactly one expression operator"),
    ({"ref": "n", "len": "a"}, ENV, "exactly one expression operator"),
    ({"add": [1]}, ENV, "2..8 operands"),
    ({"div": [{"ref": "n"}, 0]}, ENV, "positive integer literal"),
    ({"div": [{"ref": "n"}, {"ref": "n"}]}, ENV, "positive integer literal"),
    ({"digit_sum": {"ref": "m"}}, ENV, "never negative"),
    ({"count": {"of": "s", "chars": "aa"}}, ENV, "Invalid character set"),
    ({"count": {"of": "s"}}, ENV, "Invalid count"),
    ({"count": {"of": "a", "mod": [0, 0]}}, ENV, "Count modulus"),
    ({"count": {"of": "a", "mod": [2, 2]}}, ENV, "Count modulus"),
    (10**41, ENV, "exact integer bound"),
    ({"mul": [{"ref": "x"}, {"ref": "x"}]}, {"x": IntInfo(0, 10**30)}, "exceed the exact integer bound"),
    ({"ref": "Bad"}, ENV, "Invalid field reference"),
])
def test_rejects_unrepresentable_input(raw, env, message):
    with pytest.raises(ExprError, match=message):
        compile_expr(raw, env)


def test_budgets_are_enforced():
    deep = {"ref": "n"}
    for _ in range(dx.MAX_DEPTH + 1):
        deep = {"add": [deep, 1]}
    with pytest.raises(ExprError, match="too deep"):
        compile_expr(deep, ENV)
    wide = {"add": [{"add": [1] * 8} for _ in range(8)]}
    with pytest.raises(ExprError, match="node budget"):
        compile_expr(wide, ENV)
    with pytest.raises(ExprError, match="Expected 1..16"):
        compile_pred({"all": []}, ENV)
    with pytest.raises(ExprError, match="Unknown predicate"):
        compile_pred({"implies": []}, ENV)


def test_scope_must_match_declared_types_and_domains():
    e = compile_expr({"add": [{"ref": "n"}, {"len": "a"}]}, ENV)
    with pytest.raises(ExprError, match="integer value"):
        e.evaluate({"n": "3", "a": []})
    with pytest.raises(ExprError, match="sequence value"):
        e.evaluate({"n": 3})
    with pytest.raises(ExprError, match="outside the analysed domain"):
        e.evaluate({"n": 99, "a": []})
    with pytest.raises(ExprError, match="Invalid field info"):
        compile_expr(1, {"n": (0, 1)})
    with pytest.raises(ExprError, match="Invalid integer field domain"):
        compile_expr(1, {"n": IntInfo(3, 1)})


def test_no_dynamic_code_execution_in_module():
    source = Path(dx.__file__).read_text(encoding="utf-8")
    for forbidden in ("eval(", "exec(", "__import__", "getattr(", "import os", "subprocess", "pickle"):
        assert forbidden not in source.replace("_eval(", "")
