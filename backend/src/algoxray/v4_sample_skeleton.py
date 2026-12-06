"""R6: a deterministic skeleton of the published sample inputs (format hypotheses only).

Read from the published inputs alone: per line the number of tokens and the
token types seen, and every earlier integer token that equals, in EVERY
sample, the number of following lines, the number of tokens on a following
line, the length of a following word, or that number plus or minus one. A
first value that counts the following test bodies is reported with every body
shape that tiles all samples. Nothing here is a bound or a guarantee: a range
or an alphabet seen in samples is not a domain, a relation seen in samples is
not a source statement, and when several candidates fit, all are reported and
none is chosen. The compiler still requires the statement to cite whatever a
draft declares.
"""
import json
import re

_INT = re.compile(r"[-+]?\d+\Z")
_DEC = re.compile(r"[-+]?(?:\d+\.\d*|\.\d+|\d+)(?:[eE][-+]?\d+)?\Z")
HEAD = 6            # leading lines described one by one and searched for counts
WIDTH = 8           # leading tokens of a line that may hold a count
MAX_COUNT = 10**6   # a larger value is a value, not a count of sample lines or tokens
OFFSETS = (0, -1, 1)
MAX_LINES = 20000   # samples beyond this are not described (published samples are small)


def rows_of(stdin):
    """Token rows of one sample input; the line split matches the compiler's."""
    lines = stdin.replace("\r\n", "\n").replace("\r", "\n").strip("\n").split("\n")
    return [line.split() for line in lines]


def _count(token):
    return int(token) if _INT.match(token) and 0 <= int(token) <= MAX_COUNT else None


def token_kind(tokens):
    """The type seen: int (with the values seen), decimal, or word (characters and lengths seen)."""
    if not tokens:
        return {"type": "none"}
    if all(_INT.match(t) for t in tokens):
        values = [int(t) for t in tokens]
        return {"type": "int", "seen": [min(values), max(values)]}
    if all(_DEC.match(t) for t in tokens):
        return {"type": "decimal"}
    chars = sorted(set("".join(tokens)))
    return {"type": "word", "chars": "".join(chars[:40]) + ("..." if len(chars) > 40 else ""),
            "length": [min(map(len, tokens)), max(map(len, tokens))]}


def line_shape(lines):
    """One line position over all samples: its token count and the types per position (or pooled)."""
    counts = sorted({len(t) for t in lines})
    if len(counts) == 1 and counts[0] <= WIDTH:
        return {"tokens": counts[0], "types": [token_kind([t[j] for t in lines]) for j in range(counts[0])]}
    return {"tokens": [counts[0], counts[-1]], "items": token_kind([x for t in lines for x in t])}


def _holds(inputs, i, j, test):
    """test(v, rows) holds for the count v at line i, token j of every input."""
    for rows in inputs:
        if i >= len(rows) or j >= len(rows[i]):
            return False
        v = _count(rows[i][j])
        if v is None or not test(v, rows):
            return False
    return True


def _block(rows, s, v):
    """v >= 1 lines from line s exist and have one token count."""
    return v >= 1 and s + v <= len(rows) and len({len(r) for r in rows[s:s + v]}) == 1


def relations(inputs):
    """Every count relation that holds in all inputs, for the counts on the leading lines."""
    found = []
    if not inputs:
        return found
    head = min(len(r) for r in inputs)
    for i in range(min(head, HEAD)):
        for j in range(min(min(len(r[i]) for r in inputs), WIDTH)):
            if not _holds(inputs, i, j, lambda v, rows: True):
                continue
            at = [i, j]
            for d in OFFSETS:
                if _holds(inputs, i, j, lambda v, rows: v + d == len(rows) - i - 1):
                    found.append({"at": at, "is": "lines_after", "offset": d})
                for k in range(i + 1, min(head, i + 4)):
                    if _holds(inputs, i, j, lambda v, rows: v + d == len(rows[k])):
                        found.append({"at": at, "is": "tokens", "line": k, "offset": d})
                    if _holds(inputs, i, j, lambda v, rows: len(rows[k]) == 1 and v + d == len(rows[k][0])):
                        found.append({"at": at, "is": "length", "line": k, "offset": d})
            if _holds(inputs, i, j, lambda v, rows: len(rows) > i + 1 and all(len(r) == v for r in rows[i + 1:])):
                found.append({"at": at, "is": "tokens_each", "offset": 0})
            if _holds(inputs, i, j, lambda v, rows: len(rows) > i + 1 and all(len(r) == 1 and len(r[0]) == v for r in rows[i + 1:])):
                found.append({"at": at, "is": "length_each", "offset": 0})
            for s in (i + 1, i + 2):
                if not _holds(inputs, i, j, lambda v, rows: _block(rows, s, v)):
                    continue
                ends = {s + _count(rows[i][j]) == len(rows) for rows in inputs}
                # A block that always runs to the end right after its count is lines_after.
                if len(ends) == 1 and not (s == i + 1 and ends == {True}):
                    found.append({"at": at, "is": "block", "line": s, "offset": 0})
    return found


def _segment(rows, shape):
    """The test bodies of one input under one shape, or None if the shape does not tile it."""
    t = _count(rows[0][0]) if len(rows[0]) == 1 else None
    if not t:
        return None
    if "lines" in shape:
        size = shape["lines"]
        return [rows[1 + k * size:1 + (k + 1) * size] for k in range(t)] if len(rows) - 1 == t * size else None
    c, (r, j) = shape["head"], shape["count_at"]
    bodies, p = [], 1
    for _ in range(t):
        if p + c > len(rows) or j >= len(rows[p + r]):
            return None
        v = _count(rows[p + r][j])
        if v is None:
            return None
        bodies.append(rows[p:p + c + v])
        p += c + v
    return bodies if p == len(rows) else None


def body_shapes(inputs):
    """Every reading of a lone first value t as the number of following test bodies that tiles all inputs."""
    if not inputs or any(len(r[0]) != 1 or not _count(r[0][0]) for r in inputs):
        return []
    shapes = []
    sizes = {(len(r) - 1) // _count(r[0][0]) if (len(r) - 1) % _count(r[0][0]) == 0 else -1 for r in inputs}
    if len(sizes) == 1 and min(sizes) >= 1:
        shapes.append({"lines": sizes.pop()})
    for c in (1, 2, 3):
        for r in range(c):
            for j in range(WIDTH):
                shape = {"head": c, "count_at": [r, j]}
                if all(_segment(rows, shape) is not None for rows in inputs):
                    shapes.append(shape)
    return shapes


def _describe(inputs):
    head = min(len(r) for r in inputs)
    return {"inputs": len(inputs), "lines": [line_shape([r[i] for r in inputs]) for i in range(min(head, HEAD))],
            "line_counts": [head, max(len(r) for r in inputs)], "relations": relations(inputs)}


def sample_skeleton(samples):
    """The skeleton of the published sample inputs, or None without samples."""
    inputs = [rows_of(s["stdin"]) for s in samples or () if type(s) is dict and type(s.get("stdin")) is str and s["stdin"].strip()]
    inputs = [rows for rows in inputs if len(rows) <= MAX_LINES]
    if not inputs:
        return None
    skeleton = _describe(inputs)
    shapes = body_shapes(inputs)
    if shapes:
        skeleton["tests"] = shapes
        cuts = [[_segment(rows, shape) for rows in inputs] for shape in shapes]
        # The body is described only when every shape cuts every input the same way.
        if all(c == cuts[0] for c in cuts):
            bodies = [b for per in cuts[0] for b in per if b]
            if bodies:
                skeleton["body"] = _describe(bodies)
    return skeleton


def frame(skeleton, repeated):
    """The skeleton of one input body: the test body under a repeat, else the whole input."""
    if not skeleton:
        return None
    return skeleton.get("body") if repeated else skeleton


def holds(view, at, kind, line=None, offset=0):
    """The relation was seen in every sample (a hypothesis, never a guarantee)."""
    return any(r["at"] == list(at) and r["is"] == kind and r.get("offset", 0) == offset and r.get("line") == line
               for r in (view or {}).get("relations", []))


def seen_values(view, at):
    """The integer values seen at a leading position, as [min, max], or None."""
    i, j = at
    lines = (view or {}).get("lines", [])
    if i >= len(lines) or "types" not in lines[i] or j >= len(lines[i]["types"]):
        return None
    kind = lines[i]["types"][j]
    return kind.get("seen") if kind.get("type") == "int" else None


# ---------------------------------------------------------------- model hint

def _show_kind(kind):
    return {"int": "int", "decimal": "decimal", "word": "word"}.get(kind.get("type"), "empty")


def _show_line(shape):
    if "types" in shape:
        return " ".join(_show_kind(k) for k in shape["types"]) or "empty line"
    low, high = shape["tokens"]
    return "%d to %d values (%s)" % (low, high, _show_kind(shape["items"]))


def header_relations(view):
    """Relations whose count sits on a header line: a leading line not itself counted by an
    earlier header (a line whose length is counted, or lines counted with offset 0).
    Counts inside counted data are not searched (they are the data)."""
    data, out = set(), []
    count = view["line_counts"][0]
    for i in range(len(view["lines"])):
        if i in data:
            continue
        here = [r for r in view["relations"] if r["at"][0] == i]
        out += here
        for r in here:
            if r["is"] in ("tokens", "length"):
                data.add(r["line"])
            elif r.get("offset", 0):
                continue
            elif r["is"] == "block":
                data.update(range(r["line"], count))
            else:
                data.update(range(i + 1, count))
    return out


def _show_lines(view):
    shown = []
    for i, shape in enumerate(view["lines"]):
        text = _show_line(shape)
        if shown and shown[-1][0] == text:
            shown[-1][2] = i + 1
        else:
            shown.append([text, i + 1, i + 1])
    return ["line %d: %s" % (a, text) if a == b else "lines %d-%d: %s" % (a, b, text) for text, a, b in shown]


_SHOW = {"lines_after": "number of lines after line %(i)d",
         "tokens": "number of values on line %(k)d",
         "length": "length of the word on line %(k)d",
         "tokens_each": "number of values on every later line",
         "length_each": "length of every later line",
         "block": "number of lines from line %(k)d on, all with the same number of values"}


def _show_relation(r):
    i, j = r["at"]
    d = r.get("offset", 0)
    value = "line %d value %d%s" % (i + 1, j + 1, " minus 1" if d == -1 else " plus 1" if d == 1 else "")
    return "%s = %s" % (value, _SHOW[r["is"]] % {"i": i + 1, "k": (r.get("line") or 0) + 1})


def _show_test(shape):
    if "lines" in shape:
        return "line 1 = number of test cases; every test has %d line(s)" % shape["lines"]
    r, j = shape["count_at"]
    return "line 1 = number of test cases; a test is %d line(s), then as many lines as value %d of its line %d" % (shape["head"], j + 1, r + 1)


def _part(view, relations_cap):
    out = {"lines": _show_lines(view)}
    low, high = view["line_counts"]
    if high > len(view["lines"]):
        out["lines"].append("... %d to %d lines in all" % (low, high) if low != high else "... %d lines in all" % high)
    shown, seen = [], set()
    header = header_relations(view)
    exact = {tuple(r["at"]) for r in header if not r.get("offset", 0)}
    for r in header:
        # One target line per count and kind is enough to show the layout.
        # A count off by one is shown only for a value with no exact relation.
        key = (tuple(r["at"]), r["is"]) if not r.get("offset", 0) else tuple(r["at"])
        if (not r.get("offset", 0) or tuple(r["at"]) not in exact) and key not in seen:
            seen.add(key)
            shown.append(_show_relation(r))
    if shown:
        out["counts"] = shown[:relations_cap]
    return out


def skeleton_hint(skeleton, limit=1500):
    """A compact, bounded JSON-able description of the skeleton for the model request, or None."""
    if not skeleton:
        return None
    for cap in (8, 4, 2, 0):
        hint = {"read": "measured from the published sample inputs only: use it for rows, line breaks and which earlier value counts what; "
                        "take every bound, alphabet and guarantee from the statement",
                "input": _part(skeleton, cap)}
        if skeleton.get("tests"):
            hint["tests"] = [_show_test(s) for s in skeleton["tests"][:3]]
            if "body" in skeleton:
                hint["one_test"] = _part(skeleton["body"], cap)
        if len(json.dumps(hint, ensure_ascii=False)) <= limit:
            return hint
    return None
