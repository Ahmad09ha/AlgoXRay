import pytest

from algoxray.v4_contracts import validate_manifest, validate_case, parse_stdin, serialize, generate, smaller
from algoxray.v4_test_plan import construct, LEVELS


def manifest(fields, lines, constraints, **extra):
    m = {"schema_version": 2, "id": "dyn_test", "title": "Dynamic test", "statement": "Test statement.",
         "fields": fields, "lines": lines, "output": "tokens", **extra}
    if constraints is not None:
        m["constraints"] = constraints
    return validate_manifest(m)


ONE_PARITY_DIFFERS = {"any": [{"eq": [{"count": {"of": "a", "mod": [2, 0]}}, 1]},
                              {"eq": [{"count": {"of": "a", "mod": [2, 1]}}, 1]}]}


def iq_test():
    return manifest([{"name": "n", "kind": "int", "min": 3, "max": 5},
                     {"name": "a", "kind": "ints", "min": 1, "max": 100, "length_from": "n"}],
                    [["n"], ["a"]], [ONE_PARITY_DIFFERS])


def independent_iq_legal(case):
    even = sum(x % 2 == 0 for x in case["a"])
    return len(case["a"]) == case["n"] and (even == 1 or even == case["n"] - 1)


def test_guarantee_is_enforced_on_parse_and_validate():
    m = iq_test()
    assert parse_stdin(m, "3\n2 4 7\n") == {"n": 3, "a": [2, 4, 7]}
    assert parse_stdin(m, "4\n1 3 5 8\n")["a"] == [1, 3, 5, 8]
    for raw in ("3\n2 4 6\n", "3\n1 3 5\n", "4\n2 4 3 5\n"):
        with pytest.raises(ValueError, match="Input guarantee violated"):
            parse_stdin(m, raw)
    with pytest.raises(ValueError, match="Input guarantee violated"):
        validate_case(m, {"n": 3, "a": [2, 4, 6]})


def test_every_generation_path_respects_guarantees():
    m = iq_test()
    produced = list(generate(m, 2026, 40)) + [construct(m, seed, level) for seed in range(12) for level in LEVELS]
    assert produced and all(independent_iq_legal(c) for c in produced)
    assert all(validate_case(m, c) == c for c in produced)
    assert len({serialize(m, c) for c in produced}) > 10


def test_shrinking_never_leaves_the_guaranteed_domain():
    m = iq_test()
    big = {"n": 5, "a": [99, 97, 95, 93, 100]}
    validate_case(m, big)
    candidates = list(smaller(m, big))
    assert candidates and all(independent_iq_legal(c) for c in candidates)


def test_repeated_bodies_check_each_case():
    m = manifest([{"name": "a", "kind": "int", "min": 1, "max": 9}, {"name": "b", "kind": "int", "min": 1, "max": 9}],
                 [["a", "b"]], [{"ne": [{"ref": "a"}, {"ref": "b"}]}], repeat={"min": 1, "max": 20})
    assert parse_stdin(m, "2\n1 2\n3 4\n")["t"] == 2
    with pytest.raises(ValueError, match="Input guarantee violated"):
        parse_stdin(m, "2\n1 2\n3 3\n")
    for level in LEVELS:
        c = construct(m, 5, level)
        assert all(row["a"] != row["b"] for row in c["cases"])


def test_matrix_and_decimal_fields_are_visible_to_constraints():
    beautiful = manifest([{"name": "g", "kind": "matrix", "min": 0, "max": 1, "rows": 3, "cols": 3}], [["g"]],
                         [{"eq": [{"count": {"of": "g", "equals": 1}}, 1]}])
    assert parse_stdin(beautiful, "0 0 0\n0 1 0\n0 0 0\n")
    with pytest.raises(ValueError, match="Input guarantee violated"):
        parse_stdin(beautiful, "0 0 0\n0 1 1\n0 0 0\n")
    for level in LEVELS:
        cells = [x for row in construct(beautiful, 3, level)["g"] for x in row]
        assert cells.count(1) == 1
    big = manifest([{"name": "n", "kind": "word", "min": 1, "max": 19, "alphabet": "0123456789",
                     "decimal_min": "1", "decimal_max": "1000000000000000000"}], [["n"]],
                   [{"eq": [{"mod": [{"ref": "n"}, 2]}, 0]}])
    assert parse_stdin(big, "1000000000000000000\n")
    with pytest.raises(ValueError, match="Input guarantee violated"):
        parse_stdin(big, "999999999999999999\n")


def test_word_character_guarantees():
    m = manifest([{"name": "s", "kind": "word", "min": 1, "max": 30, "alphabet": "01"}], [["s"]],
                 [{"ge": [{"count": {"of": "s", "chars": "0"}}, 1]}, {"ge": [{"count": {"of": "s", "chars": "1"}}, 1]}])
    assert parse_stdin(m, "0110\n")
    with pytest.raises(ValueError, match="constraint 2"):
        parse_stdin(m, "000\n")
    assert all(set(construct(m, seed, level)["s"]) == {"0", "1"} for seed in range(5) for level in LEVELS)


def test_admission_rejects_bad_constraints():
    fields = [{"name": "n", "kind": "int", "min": 1, "max": 10}]
    with pytest.raises(ValueError, match="can never hold"):
        manifest(fields, [["n"]], [{"gt": [{"ref": "n"}, 10]}])
    with pytest.raises(ValueError, match="Unknown or not yet visible"):
        manifest(fields, [["n"]], [{"gt": [{"ref": "m"}, 1]}])
    with pytest.raises(ValueError, match="Duplicate constraint"):
        manifest(fields, [["n"]], [{"ge": [{"ref": "n"}, 2]}, {"ge": [{"ref": "n"}, 2]}])
    with pytest.raises(ValueError, match="1..16"):
        manifest(fields, [["n"]], [])


def test_unsatisfiable_within_budget_fails_explicitly():
    m = manifest([{"name": "n", "kind": "int", "min": 1, "max": 10**15}], [["n"]], [{"eq": [{"ref": "n"}, 123456789012]}])
    assert parse_stdin(m, "123456789012\n")
    with pytest.raises(ValueError, match="bounded generation budget"):
        construct(m, 1, "varied")


def test_manifests_without_constraints_keep_their_exact_generation():
    plain = manifest([{"name": "n", "kind": "int", "min": 1, "max": 100},
                      {"name": "a", "kind": "ints", "min": -5, "max": 5, "length_from": "n"}], [["n"], ["a"]], None)
    first = [serialize(plain, construct(plain, s, level)) for s in range(3) for level in LEVELS]
    again = [serialize(plain, construct(plain, s, level)) for s in range(3) for level in LEVELS]
    assert first == again
    assert "constraints" not in plain
