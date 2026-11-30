"""Evidence for graphs whose output gives one seeded shortest cost per vertex.

The input seed-cost vector and edge multiplier are inferred only when the
whole reference output uniquely agrees with an independent calculation.
This is a display interpretation, not a judge or problem-ID dispatch.
"""
import ast
import heapq
from .v4_graph_paths import _tokens, _cells


def _seeded(diagram, seeds, multiplier):
    adj = {v: [] for v in diagram["vertices"]}
    for i, ((u, v), w) in enumerate(zip(diagram["edges"], diagram["weights"])):
        adj[u].append((v, w * multiplier, i))
        if not diagram.get("directed", True):
            adj[v].append((u, w * multiplier, i))
    distances = dict(zip(diagram["vertices"], seeds))
    parents = {}
    queue = [(cost, v) for v, cost in distances.items()]
    heapq.heapify(queue)
    while queue:
        cost, u = heapq.heappop(queue)
        if cost != distances[u]:
            continue
        for v, weight, edge in adj[u]:
            new = cost + weight
            if new < distances[v]:
                distances[v] = new
                parents[v] = (u, edge)
                heapq.heappush(queue, (new, v))
    return distances, parents


def _path(vertices, distances, parents, seeds, target):
    nodes, edges = [target], []
    while nodes[-1] in parents:
        parent, edge = parents[nodes[-1]]
        if parent in nodes:
            return None
        nodes.append(parent)
        edges.append(edge)
    return {"vertices": nodes[::-1], "edge_indices": edges[::-1],
            "cost": str(distances[target]), "seed_cost": str(seeds[vertices.index(nodes[-1])])}


def _push_evidence(source, execution):
    """Recognize heap pushes from an adjacency iteration via AST, not names.

    A before-line event records the values fed to a push statement. A
    completed trace and a final output are required by the caller.
    """
    if not source or execution.get("trace_status") != "complete":
        return {}
    try:
        tree = ast.parse(source)
    except (SyntaxError, ValueError, RecursionError):
        return {}
    bindings = {}
    for loop in ast.walk(tree):
        if not (isinstance(loop, ast.For) and isinstance(loop.target, (ast.Tuple, ast.List))
                and len(loop.target.elts) == 2 and all(isinstance(x, ast.Name) for x in loop.target.elts)
                and isinstance(loop.iter, ast.Subscript) and isinstance(loop.iter.slice, ast.Name)):
            continue
        neighbor, weight = (x.id for x in loop.target.elts)
        current = loop.iter.slice.id
        for stmt in ast.walk(loop):
            if not isinstance(stmt, ast.Expr) or not isinstance(stmt.value, ast.Call):
                continue
            call = stmt.value
            func = call.func
            if not ((isinstance(func, ast.Attribute) and func.attr == "heappush")
                    or (isinstance(func, ast.Name) and func.id == "heappush")) or len(call.args) != 2:
                continue
            pair = call.args[1]
            if not (isinstance(pair, ast.Tuple) and len(pair.elts) == 2
                    and isinstance(pair.elts[1], ast.Name) and pair.elts[1].id == neighbor):
                continue
            expr = pair.elts[0]
            if not (isinstance(expr, ast.BinOp) and isinstance(expr.op, ast.Add)
                    and isinstance(expr.left, ast.Name) and isinstance(expr.right, ast.Name)):
                continue
            names = (expr.left.id, expr.right.id)
            if weight not in names or names[0] == names[1]:
                continue
            cost = names[1] if names[0] == weight else names[0]
            bindings[stmt.lineno] = (current, neighbor, weight, cost)
    found = {}
    for event in execution.get("events", []):
        roles = bindings.get(event.get("line"))
        if not roles or event.get("snapshot_timing") != "before_line":
            continue
        values = [event.get("locals", {}).get(name) for name in roles]
        if all(type(x) is int for x in values):
            u, v, weight, cost = values
            found[(u, v, weight, cost)] = {"event_id": event["event_id"], "line": event["line"],
                                            "from": u, "to": v, "weight": str(weight), "from_distance": str(cost)}
    return found


def _recorded_route(path, actual, model, observed, multiplier):
    if not path or len(path["vertices"]) < 2:
        return []
    evidence = []
    for u, v, i in zip(path["vertices"], path["vertices"][1:], path["edge_indices"]):
        weight = model["weights"][i] * multiplier
        row = observed.get((u, v, weight, actual[u]))
        if row is None or actual[u] + weight != actual[v]:
            return []
        evidence.append({**row, "edge_index": i})
    return evidence


def _vector_binding(diagram, execution, actual):
    if execution.get("trace_status") != "complete":
        return None
    latest, changed = {}, set()
    for event in execution.get("events", []):
        frame = event.get("frame_id")
        if type(frame) is not str:
            continue
        for name, value in event.get("locals", {}).items():
            cells = _cells(value, diagram["vertices"])
            if cells is None or any(v is not None and type(v) is not int for v in cells.values()):
                continue
            key = (frame, name)
            if key in latest and latest[key][0] != cells:
                changed.add(key)
            latest[key] = (cells, event)
    candidates = [(key, e) for key, (cells, e) in latest.items()
                  if key in changed and list(cells.values()) == actual]
    if len(candidates) != 1:
        return None
    (frame, name), event = candidates[0]
    return {"frame_id": frame, "name": name, "function": event.get("function"),
            "event_id": event["event_id"], "basis": "inferred_vector"}


def vector_path_evidence(diagram, witness, manifest, student_source=None):
    if (not diagram or diagram.get("kind") != "graph" or diagram.get("too_large")
            or not diagram.get("weights") or not witness
            or witness.get("reference", {}).get("status") != "ok"):
        return None
    vertices = diagram["vertices"]
    n = len(vertices)
    expected = _tokens(witness["reference"].get("stdout"))
    actual = _tokens(witness.get("student", {}).get("stdout"))
    if n < 2 or not expected or len(expected) != n or any(v < 0 for v in expected):
        return None
    if actual is None or len(actual) != n or witness.get("student", {}).get("status") != "ok":
        return None
    if any(type(w) is not int or w < 0 for w in diagram["weights"]):
        return None
    # Match the entire vector, not a single coincidental target. Multiple
    # possible fields/scales are intentionally left unresolved.
    case = witness.get("case", {})
    models = []
    for field in manifest.get("fields", []):
        seeds = case.get(field["name"])
        if (field.get("kind") != "ints" or type(seeds) is not list or len(seeds) != n
                or any(type(v) is not int or v < 0 for v in seeds)):
            continue
        for scale in range(1, 5):
            costs, parents = _seeded(diagram, seeds, scale)
            if list(costs.values()) == expected:
                models.append((field["name"], seeds, scale, costs, parents))
    # Even without a unique shortest-cost interpretation, show the raw
    # per-vertex output comparison explicitly as a positional hypothesis.
    if len(models) != 1:
        return None
    field, seeds, scale, ref_costs, ref_parents = models[0]
    student_models = []
    for candidate in range(1, 5):
        costs, parents = _seeded(diagram, seeds, candidate)
        if list(costs.values()) == actual:
            student_models.append((candidate, costs, parents))
    observed = _push_evidence(student_source, witness.get("student", {}))
    student_costs = dict(zip(vertices, actual))
    rows = []
    for target in vertices:
        ref = _path(vertices, ref_costs, ref_parents, seeds, target)
        ref.update(status="optimal", basis="independent_seeded_shortest_cost", multiplier=scale)
        student = {"status": "distance_only", "basis": "student_stdout",
                   "reported_cost": str(student_costs[target]), "distance_matches": student_costs[target] == ref_costs[target]}
        transition = None
        if len(student_models) == 1:
            student_scale, costs, parents = student_models[0]
            route = _path(vertices, costs, parents, seeds, target)
            if route:
                trace = _recorded_route(route, student_costs, diagram, observed, student_scale)
                student.update(route, status="optimal" if student["distance_matches"] else "cost_mismatch",
                               basis="observed_heap_push_route" if trace else "output_consistent_seeded_route",
                               multiplier=student_scale, trace_edges=trace)
                if trace and student_scale != scale:
                    first = trace[0]
                    i = route["edge_indices"][0]
                    transition = {**first, "kind": "edge_cost_mismatch", "edge_index": i,
                                  "expected_weight": str(diagram["weights"][i] * scale),
                                  "actual_weight": first["weight"]}
        rows.append({"target": target, "reference": ref, "student": student, "transition": transition,
                     "matches": student_costs[target] == ref_costs[target]})
    mismatches = [r for r in rows if not r["matches"]]
    selected = max(mismatches, key=lambda r: abs(int(r["student"]["reported_cost"]) - int(r["reference"]["cost"]))) if mismatches else rows[0]
    return {"status": "verified", "binding": "seeded_vector_interpretation", "mode": "vertex_costs",
            "source": selected["reference"]["vertices"][0], "target": selected["target"],
            "reference": selected["reference"], "student": selected["student"], "transition": selected["transition"],
            "targets": rows, "seed_field": field, "reference_multiplier": scale,
            "replay_binding": _vector_binding(diagram, witness.get("student", {}), actual),
            "student_multiplier": student_models[0][0] if len(student_models) == 1 else None}
