"""Step 3.2: prefix-scan (running balance) guarantees."""
import itertools
import random

import pytest

from algoxray import v4_domain_scan
from algoxray.v4_contracts import validate_manifest, validate_case, parse_stdin, serialize
from algoxray.v4_domain_expr import ExprError, IntInfo, ListInfo, WordInfo, compile_expr, compile_pred, scan_value
from algoxray.v4_test_plan import construct, LEVELS

BRACKETS = {"(": 1, ")": -1}
REGULAR = {"all": [{"ge": [{"prefix_min": {"of": "s", "weights": BRACKETS}}, 0]},
                   {"eq": [{"weighted_sum": {"of": "s", "weights": BRACKETS}}, 0]}]}


def manifest(fields, lines, constraints):
    return validate_manifest({"schema_version": 2, "id": "dyn_scan", "title": "Scan", "statement": "Test statement.",
                              "fields": fields, "lines": lines, "output": "tokens", "constraints": constraints})


def brackets(max_n=200):
    return manifest([{"name": "n", "kind": "int", "min": 2, "max": max_n},
                     {"name": "s", "kind": "word", "min": 2, "max": max_n, "alphabet": "()", "length_from": "n"}],
                    [["n"], ["s"]], [REGULAR])


def regular(s):
    """Independent oracle: classic stack check."""
    depth = 0
    for c in s:
        depth += 1 if c == "(" else -1
        if depth < 0:
            return False
    return depth == 0


def test_scan_values_and_independent_brute_force():
    env = {"a": ListInfo(-3, 4, 0, 5), "s": WordInfo(0, 6, "(x)")}
    rng = random.Random(7)
    exprs = [compile_expr({op: {"of": "a"}}, env) for op in ("prefix_min", "prefix_max")]
    exprs += [compile_expr({op: {"of": "s", "weights": BRACKETS}}, env) for op in ("prefix_min", "prefix_max", "weighted_sum")]
    for _ in range(400):
        a = [rng.randint(-3, 4) for _ in range(rng.randint(0, 5))]
        s = "".join(rng.choice("(x)") for _ in range(rng.randint(0, 6)))
        steps = [BRACKETS.get(c, 0) for c in s]
        sums = list(itertools.accumulate(a))
        bal = list(itertools.accumulate(steps))
        want = [min(sums) if sums else 0, max(sums) if sums else 0,
                min(bal) if bal else 0, max(bal) if bal else 0, sum(steps)]
        got = [e.evaluate({"a": a, "s": s}) for e in exprs]  # evaluate() also checks the analysed interval
        assert got == want
    assert scan_value("prefix_min", []) == 0


def test_describe_round_trips_and_rejects_bad_forms():
    env = {"a": ListInfo(0, 9, 1, 5), "s": WordInfo(1, 6, "()"), "n": IntInfo(1, 5)}
    raw = {"ge": [{"prefix_min": {"of": "s", "weights": BRACKETS}}, 0]}
    assert compile_pred(raw, env).describe() == raw
    assert compile_expr({"prefix_max": {"of": "a"}}, env).describe() == {"prefix_max": {"of": "a"}}
    for bad, msg in (({"weighted_sum": {"of": "a"}}, "needs weights"),
                     ({"prefix_min": {"of": "s", "weights": {"[": 1}}}, "not in the word alphabet"),
                     ({"prefix_min": {"of": "s", "weights": {"(": 1.5}}}, "integers"),
                     ({"prefix_min": {"of": "n"}}, "Incompatible field type"),
                     ({"prefix_min": {"of": "a", "extra": 1}}, "Invalid prefix_min")):
        with pytest.raises(ExprError, match=msg):
            compile_expr(bad, env)


def test_regular_bracket_guarantee_on_parse():
    m = brackets()
    assert parse_stdin(m, "4\n(())\n")["s"] == "(())"
    for raw in ("2\n)(\n", "4\n(()(\n", "4\n())(\n"):
        with pytest.raises(ValueError, match="Input guarantee violated"):
            parse_stdin(m, raw)


def test_generation_produces_only_regular_sequences_at_every_level():
    m = brackets()
    lengths = set()
    for seed in range(12):
        for level in LEVELS:
            case = construct(m, seed, level)
            assert regular(case["s"]) and len(case["s"]) == case["n"]
            validate_case(m, case)
            lengths.add(case["n"])
    assert max(lengths) >= 150  # long sequences, not only tiny ones
    shapes = {construct(m, seed, "varied")["s"] for seed in range(12)}
    assert len(shapes) > 6  # not one canonical "((...))" answer


def test_shaping_is_what_makes_long_sequences_constructible(monkeypatch):
    m = manifest([{"name": "s", "kind": "word", "min": 300, "max": 300, "alphabet": "()"}], [["s"]], [REGULAR])
    assert regular(construct(m, 3, "maximum")["s"])
    monkeypatch.setattr(v4_domain_scan, "shape_word", lambda f, value, rules, scope: value)
    with pytest.raises(ValueError, match="bounded generation budget"):
        construct(m, 3, "maximum")


def test_one_shaping_pass_is_already_valid_and_keeps_variety():
    field = {"name": "s", "kind": "word", "min": 1, "max": 400, "alphabet": "()"}
    env = {"s": WordInfo(1, 400, "()")}
    rules = v4_domain_scan.scan_rules((compile_pred(REGULAR, env),))["s"]
    rng = random.Random(11)
    seen = set()
    for _ in range(300):
        n = rng.randint(1, 200)
        raw = "".join(rng.choice("()") for _ in range(n))
        out = v4_domain_scan.shape_word(field, raw, rules, {})
        assert len(out) == n
        assert regular(out) == (n % 2 == 0)  # odd lengths cannot balance and are left for the retry
        seen.add(out)
    assert len(seen) > 250


def test_nonnegative_prefix_sums_on_a_list():
    m = manifest([{"name": "n", "kind": "int", "min": 1, "max": 60},
                  {"name": "a", "kind": "ints", "min": -5, "max": 5, "length_from": "n"}],
                 [["n"], ["a"]], [{"ge": [{"prefix_min": {"of": "a"}}, 0]}, {"le": [{"prefix_max": {"of": "a"}}, 12]}])
    for seed in range(10):
        for level in LEVELS:
            case = construct(m, seed, level)
            sums = list(itertools.accumulate(case["a"]))
            assert min(sums) >= 0 and max(sums) <= 12
    with pytest.raises(ValueError, match="Input guarantee violated"):
        parse_stdin(m, "3\n1 -2 3\n")


def test_target_may_reference_an_earlier_field():
    m = manifest([{"name": "k", "kind": "int", "min": 0, "max": 10},
                  {"name": "s", "kind": "word", "min": 30, "max": 30, "alphabet": "+-"}],
                 [["k"], ["s"]], [{"ge": [{"prefix_min": {"of": "s", "weights": {"+": 1, "-": -1}}}, 0]},
                                  {"eq": [{"weighted_sum": {"of": "s", "weights": {"+": 1, "-": -1}}}, {"mul": [{"ref": "k"}, 2]}]}])
    for seed in range(8):
        case = construct(m, seed, "varied")
        steps = [1 if c == "+" else -1 for c in case["s"]]
        assert sum(steps) == 2 * case["k"] and min(itertools.accumulate(steps)) >= 0
    assert serialize(m, construct(m, 1, "middle"))
