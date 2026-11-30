"""Step-by-step correct walkthrough and evidence-grounded repair hints for graphs.

Built only from the witness input and already verified path evidence:
an independent shortest-cost computation on the drawn graph, and the
student's own recorded writes to the distance vector that the evidence
bound (`replay_binding`). No reference source, reference trace, problem ID or
algorithm-name dispatch is used. Every hint states an observed fact or a
question; none claims a source-level root cause.

Snapshots are taken before a line runs, so a change first visible at a
snapshot was made by the previous event of the same frame. That event's
line is the reported write line.
"""
import ast
import heapq

from .v4_graph_paths import _adjacency

MAX_STEPS = 260


def _seeded_model(diagram, evidence, witness):
    """Return (adjacency, seeds) for the interpretation the evidence verified."""
    vertices = diagram["vertices"]
    if evidence.get("mode") == "vertex_costs":
        field, scale = evidence.get("seed_field"), evidence.get("reference_multiplier")
        seeds = (witness.get("case") or {}).get(field)
        if (type(scale) is not int or scale < 1 or type(seeds) is not list or len(seeds) != len(vertices)
                or any(type(s) is not int or s < 0 for s in seeds)):
            return None, None
        base = _adjacency(diagram)
        if base is None:
            return None, None
        adj = {u: {v: (w * scale, i) for v, (w, i) in nbrs.items()} for u, nbrs in base.items()}
        return adj, dict(zip(vertices, seeds))
    adj = _adjacency(diagram)
    source = evidence.get("source")
    if adj is None or source not in adj:
        return None, None
    return adj, {source: 0}


def _snapshot(vertices, dist):
    return [None if dist[v] is None else str(dist[v]) for v in vertices]


def reference_walkthrough(vertices, adj, seeds):
    """Independent Dijkstra with every settle and relaxation recorded."""
    dist = {v: seeds.get(v) for v in vertices}
    parents, settled, order = {}, set(), []
    queue = [(c, v) for v, c in seeds.items()]
    heapq.heapify(queue)
    steps = [{"kind": "init", "starts": [{"vertex": v, "cost": str(c)} for v, c in sorted(seeds.items())],
              "distances": _snapshot(vertices, dist), "settled": []}]
    truncated = False
    while queue:
        cost, u = heapq.heappop(queue)
        if u in settled or cost != dist[u]:
            continue
        settled.add(u)
        order.append(u)
        steps.append({"kind": "settle", "vertex": u, "distance": str(cost),
                      "distances": _snapshot(vertices, dist), "settled": list(order)})
        for v, (w, i) in sorted(adj[u].items()):
            if v in settled:
                continue
            candidate, before = cost + w, dist[v]
            improved = before is None or candidate < before
            if improved:
                dist[v] = candidate
                parents[v] = (u, i)
                heapq.heappush(queue, (candidate, v))
            steps.append({"kind": "relax", "from": u, "to": v, "edge_index": i, "weight": str(w),
                          "from_distance": str(cost), "candidate": str(candidate),
                          "before": None if before is None else str(before), "improved": improved,
                          "distances": _snapshot(vertices, dist), "settled": list(order)})
        if len(steps) > MAX_STEPS:
            truncated = True
            break
    return {"steps": steps[:MAX_STEPS], "truncated": truncated or len(steps) > MAX_STEPS,
            "order": order, "parents": parents, "final": dist}


def _upper_bound(adj, seeds):
    # Any real route costs at most the largest start cost plus every edge once.
    return max(seeds.values()) + sum(w for nbrs in adj.values() for w, _ in nbrs.values())


def _cell(value, bound):
    """A recorded cost, or None for an unset/infinite sentinel."""
    if type(value) is int and 0 <= value <= bound:
        return value
    return None


def _vector(value, vertices, bound):
    if type(value) is dict:
        if value.get("kind") not in ("list", "tuple") or value.get("truncated") is not False:
            return None
        value = value.get("items")
    if type(value) is not list:
        return None
    if len(value) == len(vertices):
        cells = dict(zip(vertices, value))
    elif vertices[0] == 1 and len(value) == len(vertices) + 1:
        cells = {v: value[v] for v in vertices}
    else:
        return None
    if any(not (c is None or type(c) in (int, float) or (type(c) is dict and c.get("kind") == "nonfinite_float"))
           for c in cells.values()):
        return None
    return {v: _cell(c, bound) for v, c in cells.items()}


def student_writes(diagram, witness, binding, bound):
    """Changes to the bound per-vertex vector, attributed to the writing line."""
    student = witness.get("student", {})
    if not binding or student.get("trace_status") != "complete":
        return None
    vertices = diagram["vertices"]
    frame, name = binding.get("frame_id"), binding.get("name")
    previous, last_event, writes, initial = None, None, [], None
    for event in student.get("events", []):
        if event.get("frame_id") != frame:
            continue
        locals_ = event.get("locals") or {}
        cells = _vector(locals_.get(name), vertices, bound) if name in locals_ else None
        if cells is not None:
            if previous is None:
                initial = cells
            else:
                for v in vertices:
                    if previous[v] != cells[v] and last_event is not None:
                        writes.append({"vertex": v, "before": None if previous[v] is None else str(previous[v]),
                                       "after": None if cells[v] is None else str(cells[v]),
                                       "event_id": last_event.get("event_id"), "line": last_event.get("line"),
                                       "observed_at": event.get("event_id"),
                                       "_prior": dict(previous)})
            previous = cells
        last_event = event
    if previous is None:
        return None
    return {"initial": initial, "final": previous, "writes": writes}


def _public_write(write):
    return {k: v for k, v in write.items() if not k.startswith("_")}


def guard_line(source, line):
    """Line of the innermost if/while condition whose body holds `line`.

    Structural only: it says which condition decides whether the write runs,
    not that the condition is wrong.
    """
    if not source or type(line) is not int:
        return None
    try:
        tree = ast.parse(source)
    except (SyntaxError, ValueError, RecursionError):
        return None
    best = None
    for node in ast.walk(tree):
        if not isinstance(node, (ast.If, ast.While)):
            continue
        for branch in (node.body, node.orelse):
            if any(stmt.lineno <= line <= (stmt.end_lineno or stmt.lineno) for stmt in branch):
                if best is None or node.lineno > best.lineno:
                    best = node
    return best.test.lineno if best is not None and best.test.lineno != line else None


def _divergence(adj, seeds, ref, recorded, reported):
    """The earliest provable disagreement, from writes when recorded."""
    true = ref["final"]
    if recorded:
        for index, write in enumerate(recorded["writes"]):
            v, after = write["vertex"], write["after"]
            if after is None:
                continue
            after = int(after)
            if true[v] is not None and after >= true[v]:
                continue
            # No route reaches v this cheaply (or at all): an impossible value.
            result = {"kind": "underestimate", "vertex": v, "written": str(after),
                      "minimum_possible": None if true[v] is None else str(true[v]),
                      "write": _public_write(write), "write_index": index}
            prior = write["_prior"]
            vias = [(u, adj[u][v]) for u in adj if v in adj[u] and prior.get(u) is not None
                    and after - prior[u] >= 0]
            # Only one recorded neighbour value can explain the written cost.
            if len(vias) == 1:
                u, (w, i) = vias[0]
                used = after - prior[u]
                if used != w:
                    result["via"] = {"from": u, "edge_index": i, "from_value": str(prior[u]),
                                     "used_weight": str(used), "correct_weight": str(w)}
            return result
    final = recorded["final"] if recorded else reported
    if final is None:
        return None
    wrong = [v for v in ref["order"] if final.get(v) != true[v]]
    wrong += [v for v in true if v not in ref["order"] and final.get(v) is not None]
    if not wrong:
        return None
    v = wrong[0]
    # Walk the correct route back to the first vertex whose predecessor is right.
    chain = [v]
    while chain[-1] in ref["parents"]:
        chain.append(ref["parents"][chain[-1]][0])
    chain.reverse()
    for prev, cur in zip(chain, chain[1:]):
        if final.get(prev) == true[prev] and final.get(cur) != true[cur]:
            u = prev
            w, i = adj[u][cur]
            result = {"kind": "missed_update" if (final.get(cur) is None or final[cur] > true[cur]) else "wrong_value",
                      "vertex": cur, "student_value": None if final.get(cur) is None else str(final[cur]),
                      "correct_value": str(true[cur]), "from": u, "edge_index": i, "weight": str(w),
                      "from_value": str(true[u]), "candidate": str(true[u] + w)}
            if recorded:
                kept = [x for x in recorded["writes"] if x["vertex"] == cur]
                settled = [x for x in recorded["writes"] if x["vertex"] == u]
                if kept:
                    result["kept_write"] = _public_write(kept[-1])
                if settled:
                    result["from_write"] = _public_write(settled[-1])
            return result
    return {"kind": "output_only", "vertex": v,
            "student_value": None if final.get(v) is None else str(final[v]),
            "correct_value": None if true[v] is None else str(true[v])}


def _hints(divergence, evidence, source=None):
    """Progressive hints: observation, location, then a question to check."""
    if not divergence:
        return []
    d, v = divergence, divergence["vertex"]
    hints = []
    if d["kind"] == "underestimate":
        hints.append({"level": 1, "kind": "observation", "vertex": v, "student_value": d["written"],
                      "correct_value": d["minimum_possible"]})
        w = d["write"]
        hints.append({"level": 2, "kind": "location", "line": w["line"], "event_id": w["event_id"],
                      "vertex": v, "student_value": d["written"], "correct_value": d["minimum_possible"]})
        if "via" in d:
            hint = {"level": 3, "kind": "edge_cost", "line": w["line"], **d["via"], "to": v}
            t = evidence.get("transition") or {}
            # A recorded push of the same edge is the earlier place the cost entered.
            if t.get("kind") == "edge_cost_mismatch" and t.get("edge_index") == d["via"]["edge_index"]:
                hint["push_line"], hint["push_event_id"] = t.get("line"), t.get("event_id")
            hints.append(hint)
        else:
            hints.append({"level": 3, "kind": "impossible_value", "line": w["line"], "vertex": v})
        return hints
    if d["kind"] in ("missed_update", "wrong_value"):
        hints.append({"level": 1, "kind": "observation", "vertex": v, "student_value": d["student_value"],
                      "correct_value": d["correct_value"]})
        kept = d.get("kept_write")
        if kept:
            hints.append({"level": 2, "kind": "location", "line": kept["line"], "event_id": kept["event_id"],
                          "vertex": v, "student_value": d["student_value"], "correct_value": d["correct_value"]})
        hints.append({"level": 3, "kind": "missed_relaxation", "from": d["from"], "to": v,
                      "edge_index": d["edge_index"], "from_value": d["from_value"], "weight": d["weight"],
                      "candidate": d["candidate"], "student_value": d["student_value"],
                      "line": kept["line"] if kept else None,
                      "from_line": d["from_write"]["line"] if d.get("from_write") else None,
                      "guard_line": guard_line(source, kept["line"]) if kept else None})
        return hints
    hints.append({"level": 1, "kind": "observation", "vertex": v, "student_value": d["student_value"],
                  "correct_value": d["correct_value"]})
    t = evidence.get("transition")
    if t and type(t.get("line")) is int:
        hints.append({"level": 2, "kind": "location", "line": t["line"], "event_id": t.get("event_id"),
                      "vertex": t.get("to"), "student_value": None, "correct_value": None})
    return hints


def graph_walkthrough(diagram, evidence, witness, student_source=None):
    """Correct steps, the student's recorded writes, first divergence and hints."""
    if (not diagram or diagram.get("kind") != "graph" or diagram.get("too_large") or not evidence
            or evidence.get("status") != "verified" or not witness):
        return None
    vertices = diagram["vertices"]
    adj, seeds = _seeded_model(diagram, evidence, witness)
    if adj is None:
        return None
    ref = reference_walkthrough(vertices, adj, seeds)
    # Abstain unless the independent run reproduces the verified costs.
    if evidence.get("mode") == "vertex_costs":
        expected = {r["target"]: r["reference"]["cost"] for r in evidence.get("targets", [])}
        if any(str(ref["final"][v]) != expected.get(v) for v in vertices):
            return None
    else:
        cost = evidence.get("reference", {}).get("cost")
        target = evidence.get("target")
        got = ref["final"].get(target)
        if (cost is None) != (got is None) or (cost is not None and str(got) != cost):
            return None
    bound = _upper_bound(adj, seeds)
    recorded = student_writes(diagram, witness, evidence.get("replay_binding"), bound)
    reported = None
    if evidence.get("mode") == "vertex_costs":
        reported = {r["target"]: int(r["student"]["reported_cost"]) for r in evidence.get("targets", [])}
    divergence = _divergence(adj, seeds, ref, recorded, reported)
    return {"status": "verified", "basis": "independent_walkthrough_on_witness",
            "reference_steps": ref["steps"], "truncated": ref["truncated"],
            "settle_order": ref["order"],
            "correct_parents": {str(v): {"from": u, "edge_index": i} for v, (u, i) in ref["parents"].items()},
            "student_writes": [_public_write(w) for w in recorded["writes"]] if recorded else None,
            "student_initial": ([None if recorded["initial"][v] is None else str(recorded["initial"][v])
                                 for v in vertices] if recorded else None),
            "divergence": divergence, "hints": _hints(divergence, evidence, student_source)}
