"""Student-facing story of one traced run: code with values, structure entered,
recursion calls and tables that fill up (DE-20).

Built only from the student's own source and recorded events (snapshots are
taken before a line runs). Nothing here reads the reference or the problem; it
describes what the student's program did, not why it is wrong.
"""
import ast

MAX_STEPS = 600
MAX_CALLS = 120
MAX_TABLES = 2


def show(value, width=48):
    """A short Python-like text for one recorded value."""
    if type(value) is dict:
        if value.get("unavailable"):
            return "?"
        kind = value.get("kind")
        if kind in ("list", "tuple", "set", "deque"):
            items = ", ".join(show(x, 12) for x in value.get("items", [])[:8])
            more = ", …" if value.get("truncated") or len(value.get("items", [])) > 8 else ""
            open_, close = {"list": "[]", "tuple": "()", "set": "{}", "deque": "[]"}[kind]
            return "%s%s%s%s (n=%d)" % (open_, items, more, close, value.get("size", 0)) if more else open_ + items + close
        if kind == "dict":
            entries = ", ".join("%s: %s" % (show(e["key"], 10), show(e["value"], 10)) for e in value.get("entries", [])[:6])
            return "{" + entries + (", …" if value.get("truncated") or len(value.get("entries", [])) > 6 else "") + "}"
        return "?"
    if type(value) is list:
        text = "[" + ", ".join(show(x, 12) for x in value[:12]) + (", …" if len(value) > 12 else "") + "]"
    elif type(value) is str:
        text = repr(value)
    else:
        text = repr(value)
    return text if len(text) <= width else text[:width - 1] + "…"


def _structure(source):
    """Compound statements of the source as a small tree (def/for/while/if/else/try/with)."""
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return []
    lines = source.splitlines()
    counter = [0]

    def header(node):
        text = lines[node.lineno - 1].strip() if 0 < node.lineno <= len(lines) else ""
        return text if len(text) <= 70 else text[:69] + "…"

    def walk(body, out):
        for node in body:
            kind = None
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                kind = "def"
            elif isinstance(node, (ast.For, ast.AsyncFor)):
                kind = "for"
            elif isinstance(node, ast.While):
                kind = "while"
            elif isinstance(node, ast.If):
                kind = "if"
            elif isinstance(node, ast.Try):
                kind = "try"
            elif isinstance(node, (ast.With, ast.AsyncWith)):
                kind = "with"
            if kind is None:
                continue
            counter[0] += 1
            item = {"id": "S%d" % counter[0], "kind": kind, "line": node.lineno, "end_line": node.end_lineno,
                    "label": header(node), "body_line": node.body[0].lineno if node.body else None, "children": []}
            if kind == "def":
                item["name"] = node.name
            walk(node.body, item["children"])
            orelse = getattr(node, "orelse", None) or []
            if orelse:
                item["else_line"] = orelse[0].lineno
                if kind == "if" and len(orelse) == 1 and isinstance(orelse[0], ast.If) and orelse[0].lineno == orelse[0].lineno:
                    walk(orelse, item["children"])  # elif: a nested if node
                else:
                    counter[0] += 1
                    other = {"id": "S%d" % counter[0], "kind": "else", "line": orelse[0].lineno, "end_line": orelse[-1].end_lineno,
                             "label": "else", "body_line": orelse[0].lineno, "children": []}
                    walk(orelse, other["children"])
                    item["children"].append(other)
            out.append(item)
            if kind == "try":
                for handler in node.handlers:
                    counter[0] += 1
                    h = {"id": "S%d" % counter[0], "kind": "except", "line": handler.lineno, "end_line": handler.end_lineno,
                         "label": header(handler), "body_line": handler.body[0].lineno if handler.body else None, "children": []}
                    walk(handler.body, h["children"])
                    out.append(h)
    out = []
    walk(tree.body, out)
    return out


def _flatten(nodes, parent=None, out=None):
    out = [] if out is None else out
    for n in nodes:
        out.append((n, parent))
        _flatten(n["children"], n["id"], out)
    return out


def code_story(source, events):
    """Steps with changes (and the function that made them), structure counts,
    a recursion call tree and filling tables. Returns None without line events."""
    if type(source) is not str or not events:
        return None
    structure = _structure(source)
    flat = _flatten(structure)
    by_id = {n["id"]: n for n, _ in flat}
    parent_of = {n["id"]: p for n, p in flat}
    line_events = [i for i, e in enumerate(events) if e.get("kind") == "line"]
    if not line_events:
        return None
    # The next recorded state of the same frame: its next line or its return.
    following = {}
    last_seen = {}
    for i in range(len(events) - 1, -1, -1):
        e = events[i]
        if e.get("kind") in ("line", "return"):
            following[i] = last_seen.get(e.get("frame_id"))
            last_seen[e.get("frame_id")] = i
    frames = {}
    for i, e in enumerate(events):
        if e.get("kind") == "call" and e.get("frame_id") not in frames:
            frames[e["frame_id"]] = {"function": e.get("function"), "parent": e.get("parent_frame_id"), "call": i}
        if e.get("kind") == "return" and e.get("frame_id") in frames:
            frames[e["frame_id"]]["return"] = i
    steps, counts, loop_iter, step_of_event = [], {}, {}, {}
    truncated = len(line_events) > MAX_STEPS
    for i in line_events[:MAX_STEPS]:
        e = events[i]
        frame, line = e.get("frame_id"), e.get("line")
        step_of_event[i] = len(steps)
        nxt = following.get(i)
        before = e.get("locals") or {}
        after = (events[nxt].get("locals") or {}) if nxt is not None else before
        callees = []
        if nxt is not None:
            for j in range(i + 1, nxt):
                c = events[j]
                if c.get("kind") == "call" and c.get("parent_frame_id") == frame and c.get("function") not in callees:
                    callees.append(c.get("function"))
        changes = []
        for name, value in after.items():
            if name not in before or before[name] != value:
                change = {"name": name, "after": show(value)}
                if name in before:
                    change["before"] = show(before[name])
                if callees:
                    change["by"] = callees[:3]
                changes.append(change)
        # Structure path: compound statements of this frame's function containing the line.
        path = [n["id"] for n, _ in flat if n["line"] <= line <= (n["end_line"] or n["line"])]
        path.sort(key=lambda x: by_id[x]["line"])
        for sid in path:
            n = by_id[sid]
            if line == n["line"]:
                counts.setdefault(sid, {"header": 0, "body": 0, "else": 0})["header"] += 1
            if line == n.get("body_line"):
                counts.setdefault(sid, {"header": 0, "body": 0, "else": 0})["body"] += 1
            if line == n.get("else_line"):
                counts.setdefault(sid, {"header": 0, "body": 0, "else": 0})["else"] += 1
        # Loop iteration within this frame: counted at the body's first line,
        # restarted when the frame runs a line outside the loop.
        active = []
        for sid in path:
            n = by_id[sid]
            entry = {"id": sid}
            if n["kind"] in ("for", "while"):
                key = (frame, sid)
                if line == n.get("body_line"):
                    loop_iter[key] = loop_iter.get(key, 0) + 1
                entry["iteration"] = loop_iter.get(key, 0)
            active.append(entry)
        for key in list(loop_iter):
            n = by_id[key[1]]
            if key[0] == frame and not (n["line"] <= line <= (n["end_line"] or n["line"])):
                del loop_iter[key]
        item = {"event_id": e.get("event_id"), "line": line, "function": e.get("function"),
                "frame_id": frame, "changes": changes[:8], "path": active}
        # DE-27: only a function returns a value; the main program just ends (its "return None"
        # on the last line, often a print, reads as a fault there).
        if (nxt is not None and events[nxt].get("kind") == "return" and "return_value" in events[nxt]
                and e.get("function") != "<module>"):
            item["returns"] = show(events[nxt]["return_value"])
        steps.append(item)
    calls = {}
    for f in frames.values():
        calls[f["function"]] = calls.get(f["function"], 0) + 1
    for n, _ in flat:
        if n["kind"] == "def":
            n["calls"] = calls.get(n.get("name"), 0)
        c = counts.get(n["id"], {"header": 0, "body": 0, "else": 0})
        n["runs"] = c["header"]
        n["body_runs"] = c["body"]
        if n["kind"] == "if":
            n["else_runs"] = c["else"]
    return {"steps": steps, "truncated": truncated, "structure": structure,
            "recursion": _recursion(events, frames, step_of_event, len(steps)),
            "tables": _tables(events, line_events[:MAX_STEPS])}


def _step_at(index, step_of_event, total):
    """The first step at or after event `index` (or the last step)."""
    for i in range(index, index + 4000):
        if i in step_of_event:
            return step_of_event[i]
    return max(0, total - 1)


def _recursion(events, frames, step_of_event, total):
    """The call tree of user functions when some function calls itself (directly or not)."""
    def chain(fid):
        seen = []
        while fid in frames:
            seen.append(frames[fid]["function"])
            fid = frames[fid]["parent"]
        return seen
    user = {fid: f for fid, f in frames.items() if f["function"] != "<module>"}
    recursive = {f["function"] for fid, f in user.items() if f["function"] in chain(f["parent"])}
    if not recursive:
        return None
    # Only the calls of recursive functions; a helper called on the side is not part of the tree.
    user = {fid: f for fid, f in user.items() if f["function"] in recursive}
    nodes = []
    for fid, f in sorted(user.items(), key=lambda kv: kv[1]["call"])[:MAX_CALLS]:
        call = events[f["call"]]
        node = {"id": fid, "parent": f["parent"] if f["parent"] in user else None, "function": f["function"],
                "args": ", ".join("%s=%s" % (k, show(v, 14)) for k, v in list((call.get("locals") or {}).items())[:4]),
                "call_step": _step_at(f["call"], step_of_event, total)}
        if "return" in f:
            ret = events[f["return"]]
            node["return_step"] = _step_at(f["return"], step_of_event, total)
            if "return_value" in ret:
                node["returned"] = show(ret["return_value"], 20)
        nodes.append(node)
    return {"functions": sorted(recursive), "calls": nodes, "truncated": len(user) > MAX_CALLS}


def _grid(value):
    """A recorded list (or list of lists) of scalars as rows, else None."""
    scalar = (int, float, str, bool, type(None))
    if type(value) is list and value and all(type(x) in scalar for x in value):
        return [value]
    if type(value) is list and value and all(type(r) is list and all(type(x) in scalar for x in r) for r in value):
        return value
    return None


def _tables(events, line_indices):
    """Lists written cell by cell over the run (DP tables, prefix arrays, visited marks)."""
    history = {}
    for step, i in enumerate(line_indices):
        e = events[i]
        for name, value in (e.get("locals") or {}).items():
            grid = _grid(value)
            if grid is None:
                continue
            key = (e.get("function"), name)
            h = history.setdefault(key, {"snapshots": [], "writes": 0})
            last = h["snapshots"][-1]["values"] if h["snapshots"] else None
            if last == grid:
                continue
            changed = []
            if last is not None and len(last) == len(grid) and all(len(a) == len(b) for a, b in zip(last, grid)):
                changed = [[r, c] for r, (a, b) in enumerate(zip(last, grid)) for c, (x, y) in enumerate(zip(a, b)) if x != y]
                if changed and len(changed) <= 2:
                    h["writes"] += 1
            h["snapshots"].append({"step": step, "values": grid, "changed": changed})
    found = []
    for (function, name), h in history.items():
        rows = h["snapshots"][-1]["values"]
        if h["writes"] >= 3 and len(rows) * max(len(r) for r in rows) >= 3:
            found.append({"name": name, "function": function, "rows": len(rows), "cols": max(len(r) for r in rows),
                          "writes": h["writes"], "snapshots": h["snapshots"][-80:]})
    found.sort(key=lambda t: -t["writes"])
    return found[:MAX_TABLES]