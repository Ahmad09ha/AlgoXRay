"""Owner-reviewed declarative checks, never arbitrary executable predicates.

Checks supplement the existing reference/checker; any disagreement between
authorities is an oracle conflict, not a student accusation.
"""
import re
from collections import Counter
from decimal import Decimal, InvalidOperation

PROPERTY_KINDS = {"integer_sum", "integer_multiset", "sorted_integer_multiset", "integer_count", "nonnegative_scalar"}
RELATION_KINDS = {"reverse_list_same_output", "scale_list_integer_output"}
INTEGER = re.compile(r"[+-]?[0-9]{1,80}")


def _tokens(output):
    if type(output) is not str or len(output.encode("utf-8")) > 8192:
        return None
    return output.split()


def _ints(output):
    values = _tokens(output)
    if values is None or any(not INTEGER.fullmatch(v) for v in values):
        return None
    return [int(v) for v in values]


def validate_contract(package):
    contract = package["logic_contract"]
    if (type(contract) is not dict or set(contract) != {"version", "source_basis", "properties", "relations"}
            or type(contract["version"]) is not int or contract["version"] != 1
            or type(contract["source_basis"]) is not str or not 12 <= len(contract["source_basis"].strip()) <= 1000):
        raise ValueError("Invalid reviewed logic contract")
    m = package["manifest"]
    if "catalog" not in package or "repeat" in m:
        raise ValueError("Logic contracts require an owner-reviewed single-body catalog package")
    fields = {f["name"]: f["kind"] for f in m["fields"]}
    ids = set()
    for key, kinds in (("properties", PROPERTY_KINDS), ("relations", RELATION_KINDS)):
        rules = contract[key]
        if type(rules) is not list or len(rules) > 8:
            raise ValueError("Invalid logic rule list")
        for rule in rules:
            if type(rule) is not dict or not {"id", "kind"} <= set(rule):
                raise ValueError("Invalid logic rule")
            name, kind = rule["id"], rule["kind"]
            if type(name) is not str or not re.fullmatch(r"[a-z][a-z0-9_]{0,39}", name) or name in ids or type(kind) is not str or kind not in kinds:
                raise ValueError("Invalid or duplicate logic rule ID")
            ids.add(name)
            expected = {"id", "kind"} if kind == "nonnegative_scalar" else {"id", "kind", "field"}
            if kind == "scale_list_integer_output":
                expected.add("factor")
            if set(rule) != expected:
                raise ValueError("Unexpected logic rule arguments")
            if "field" in rule and (type(rule["field"]) is not str or fields.get(rule["field"]) != "ints"):
                raise ValueError("Rule requires a declared integer-list field")
            if kind == "scale_list_integer_output" and (type(rule["factor"]) is not int or not 2 <= rule["factor"] <= 8):
                raise ValueError("Unsupported positive scale")
            if key == "relations" and "checker" in package:
                raise ValueError("Output equality/scaling is not valid for arbitrary semantic checker outputs")
            if kind != "nonnegative_scalar" and kind != "reverse_list_same_output" and m["output"] not in ("tokens", "exact"):
                raise ValueError("Integer rule requires exact integer output semantics")
    return contract


def property_observations(package, case, output):
    rules = package.get("logic_contract", {}).get("properties", ())
    results = []
    for rule in rules:
        kind = rule["kind"]
        values = _ints(output)
        ok = False
        if kind == "nonnegative_scalar":
            tokens = _tokens(output)
            if tokens and len(tokens) == 1 and len(tokens[0]) <= 80:
                try:
                    number = Decimal(tokens[0])
                    ok = number.is_finite() and number >= 0
                except InvalidOperation:
                    pass
        elif values is not None:
            inputs = case[rule["field"]]
            if kind == "integer_sum":
                ok = values == [sum(inputs)]
            elif kind == "integer_multiset":
                ok = Counter(values) == Counter(inputs)
            elif kind == "sorted_integer_multiset":
                ok = values == sorted(inputs)
            elif kind == "integer_count":
                ok = len(values) == len(inputs)
        results.append({"rule_id": rule["id"], "kind": kind, "status": "satisfied" if ok else "violated",
                        "authority": "owner_reviewed_logic_contract"})
    return results


def transform(rule, case):
    field = rule["field"]
    values = case[field]
    updated = list(reversed(values)) if rule["kind"] == "reverse_list_same_output" else [rule["factor"] * v for v in values]
    return {**case, field: updated}


def relation_observation(package, rule, base, follow):
    from .v4_checker import judge_output
    if rule["kind"] == "reverse_list_same_output":
        status = judge_output(package, follow["case"], follow["expected"], base["expected"])["status"]
    else:
        left, right = _ints(base["expected"]), _ints(follow["expected"])
        status = "accepted" if left is not None and right == [rule["factor"] * v for v in left] else "rejected"
    return {"kind": rule["kind"], "rule_id": rule["id"], "field": rule["field"], "source_test": base["id"],
            "followup_test": follow["id"], "reference_observation": status,
            "authority": "owner_reviewed_logic_contract", "student_verdict_allowed": False}
