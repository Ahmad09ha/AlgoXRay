"""Constructive shaping for prefix-scan guarantees (step 3.2).

A guarantee such as "every prefix of s has at least as many '(' as ')'" and
"s is balanced" is a running-balance constraint. Random generation almost
never satisfies it for long inputs, so before the usual check a generated
value is reshaped by a bounded walk that keeps every prefix inside the
declared floor/ceiling and can still reach a declared final total.

Only simple, explicit forms are shaped:
  prefix_min(X) >= k, prefix_max(X) <= k (and the strict / mirrored forms),
  weighted_sum(s) == k for a word, sum(a) == k for a list,
where k may reference earlier integer fields. Everything else is left to the
existing retry loop, and every body is still checked against all predicates
afterwards, so shaping can only make a valid body more likely, never accept
an invalid one.
"""
from .v4_domain_expr import ExprError

_PLAIN_WORD_KEYS = ("choices", "separator", "required_groups", "exclude_repeated_token", "decimal_min")


def _conjuncts(predicates):
    for p in predicates:
        if p.op == "all":
            yield from _conjuncts(p.args)
        else:
            yield p


def scan_rules(predicates):
    """{field: [(kind, weights, bound_expr, adjust)]} for shapeable conjuncts."""
    rules = {}
    flip = {"ge": "le", "gt": "lt", "le": "ge", "lt": "gt", "eq": "eq"}
    for p in _conjuncts(predicates):
        if p.op not in ("ge", "gt", "le", "lt", "eq"):
            continue
        left, right = p.args
        op = p.op
        if left.op not in ("prefix_min", "prefix_max", "weighted_sum", "sum"):
            left, right, op = right, left, flip[op]
        kind = left.op
        if kind == "sum":
            weights, name = None, left.args[0]
        elif kind in ("prefix_min", "prefix_max", "weighted_sum"):
            name, weights = left.args
        else:
            continue
        if name in right.refs:
            continue
        if kind == "prefix_min" and op in ("ge", "gt"):
            rules.setdefault(name, []).append(("floor", weights, right, 1 if op == "gt" else 0))
        elif kind == "prefix_max" and op in ("le", "lt"):
            rules.setdefault(name, []).append(("ceil", weights, right, -1 if op == "lt" else 0))
        elif kind in ("weighted_sum", "sum") and op == "eq":
            rules.setdefault(name, []).append(("target", weights, right, 0))
    return rules


def _limits(rules, scope):
    floor = ceil = target = None
    weights = None
    for kind, w, bound, adjust in rules:
        try:
            value = bound.evaluate(scope) + adjust
        except (ExprError, KeyError, TypeError):
            continue
        if weights is not None and w is not None and w != weights:
            return None
        weights = w if w is not None else weights
        if kind == "floor":
            floor = value if floor is None else max(floor, value)
        elif kind == "ceil":
            ceil = value if ceil is None else min(ceil, value)
        elif target is None or target == value:
            target = value
        else:
            return None
    return floor, ceil, target, weights


def _reachable(h, r, lo, hi, floor, ceil, target, zero):
    """Can r more steps in [lo, hi] (all integers) keep prefixes in band and end at target?"""
    if floor is not None and h < floor:
        return False
    if ceil is not None and h > ceil:
        return False
    if target is None:
        if r == 0:
            return True
        # Some step keeps the next prefix in band.
        low = lo if floor is None else max(lo, floor - h)
        high = hi if ceil is None else min(hi, ceil - h)
        return low <= high
    if (floor is not None and target < floor) or (ceil is not None and target > ceil):
        return False
    gap = target - h
    if not r * lo <= gap <= r * hi:
        return False
    if lo == -1 and hi == 1 and not zero:
        return (gap - r) % 2 == 0
    return True


def shape_word(field, value, rules, scope):
    if type(value) is not str or any(k in field for k in _PLAIN_WORD_KEYS):
        return value
    limits = _limits(rules, scope)
    if limits is None or limits[3] is None:
        return value
    floor, ceil, target, weights = limits
    alphabet = field.get("alphabet") or ""
    table = dict(weights)
    by_weight = {}
    for c in alphabet:
        by_weight.setdefault(table.get(c, 0), []).append(c)
    steps = sorted(by_weight)
    if not steps or not set(steps) <= {-1, 0, 1}:
        return value
    lo, hi, zero = min(steps), max(steps), 0 in by_weight
    h, out, n = 0, [], len(value)
    for i, ch in enumerate(value):
        preferred = table.get(ch, 0) if ch in alphabet else steps[i % len(steps)]
        order = [preferred] + [w for w in (1, -1, 0) if w != preferred and w in by_weight]
        for w in order:
            if w in by_weight and _reachable(h + w, n - i - 1, lo, hi, floor, ceil, target, zero):
                pool = by_weight[w]
                out.append(ch if w == preferred and ch in pool else pool[i % len(pool)])
                h += w
                break
        else:
            return value
    return "".join(out)


def shape_list(field, value, rules, scope, lo, hi):
    if type(value) is not list or any(field.get(k) for k in ("sorted", "descending", "unique")):
        return value
    limits = _limits(rules, scope)
    if limits is None:
        return value
    floor, ceil, target, _ = limits
    h, out, n = 0, [], len(value)
    for i, x in enumerate(value):
        r = n - i - 1
        low = lo if floor is None else max(lo, floor - h)
        high = hi if ceil is None else min(hi, ceil - h)
        if target is not None:
            low, high = max(low, target - h - r * hi), min(high, target - h - r * lo)
        if low > high:
            return value
        y = min(max(x, low), high)
        out.append(y)
        h += y
    return out
