"""Bounded shortest-route evidence for catalog graph drawings.

No problem IDs, algorithm-name dispatch, model calls, or reference trace disclosure.
Only an explicitly reviewed path binding establishes task semantics. An unbound
multi-vertex reference output may be interpreted as a path, but never as proof
of the problem's intended semantics or of a student's source-level root cause.
"""
import heapq
import re


def validate_path_binding(manifest, binding):
    if type(binding) is not dict or set(binding) != {"source", "target", "output"}:
        raise ValueError("Path comparison needs source, target and output")
    if binding["output"] not in ("vertices", "distance"):
        raise ValueError("Path output must be vertices or distance")
    fields = {f["name"]: f for f in manifest["fields"]}
    for key in ("source", "target"):
        endpoint = binding[key]
        if type(endpoint) is int:
            continue
        if type(endpoint) is str and (endpoint in ("first", "last") or
                (endpoint.startswith("field:") and fields.get(endpoint[6:], {}).get("kind") == "int")):
            continue
        raise ValueError("Path endpoints must be integer labels, first, last or field:<integer field>")


def _tokens(text):
    if type(text) is not str or len(text) > 8192:
        return None
    parts = text.split()
    if not parts or len(parts) > 128 or any(not re.fullmatch(r"[+-]?[0-9]{1,24}", s) for s in parts):
        return None
    return [int(s) for s in parts]


def _endpoint(value, vertices, case):
    if value == "first":
        return vertices[0]
    if value == "last":
        return vertices[-1]
    if type(value) is str:
        return case.get(value[6:])
    return value


def _adjacency(diagram):
    vertices = diagram["vertices"]
    weights = diagram.get("weights", [1] * len(diagram["edges"]))
    if len(weights) != len(diagram["edges"]) or any(type(w) is not int or w < 0 for w in weights):
        return None
    adj = {v: {} for v in vertices}
    for i, ((u, v), weight) in enumerate(zip(diagram["edges"], weights)):
        directions = [(u, v)] if diagram.get("directed", True) else [(u, v), (v, u)]
        for a, b in directions:
            # A vertex-only sequence does not specify which parallel edge was
            # used. Its cost is the minimum compatible edge weight.
            if b not in adj[a] or weight < adj[a][b][0]:
                adj[a][b] = (weight, i)
    return adj


def _route(adj, source, target):
    queue = [(0, source)]
    distances = {source: 0}
    parents = {}
    while queue:
        cost, u = heapq.heappop(queue)
        if distances[u] != cost:
            continue
        if u == target:
            break
        for v, (weight, edge) in sorted(adj[u].items()):
            new = cost + weight
            if v not in distances or new < distances[v]:
                distances[v] = new
                parents[v] = (u, edge)
                heapq.heappush(queue, (new, v))
    if target not in distances:
        return {"status": "unreachable", "vertices": [], "edge_indices": [], "cost": None}
    path, edges = [target], []
    while path[-1] != source:
        parent, edge = parents[path[-1]]
        edges.append(edge)
        path.append(parent)
    return {"status": "optimal", "vertices": path[::-1], "edge_indices": edges[::-1],
            "cost": str(distances[target])}


def _printed_path(adj, source, target, tokens):
    if tokens == [-1] and -1 not in adj:
        return {"status": "unreachable_claim", "vertices": [], "edge_indices": [], "cost": None}
    if not tokens:
        return {"status": "unavailable", "reason": "not_integer_vertex_sequence"}
    prefix = []
    edges, cost = [], 0
    for v in tokens:
        if v not in adj:
            return {"status": "invalid_path", "reason": "unknown_vertex", "vertices": prefix,
                    "edge_indices": edges, "printed_vertices": [str(x) for x in tokens]}
        if prefix:
            u = prefix[-1]
            if v not in adj[u]:
                return {"status": "invalid_path", "reason": "missing_edge", "vertices": prefix,
                        "edge_indices": edges, "invalid_hop": [u, v],
                        "printed_vertices": [str(x) for x in tokens]}
            w, i = adj[u][v]
            cost += w
            edges.append(i)
        prefix.append(v)
    status = "valid_path" if prefix[0] == source and prefix[-1] == target else "invalid_path"
    return {"status": status, "reason": "wrong_endpoints" if status == "invalid_path" else None,
            "vertices": prefix, "edge_indices": edges, "cost": str(cost)}


def _cells(value, vertices):
    if type(value) is dict:
        if value.get("kind") not in ("list", "tuple") or value.get("truncated") is not False:
            return None
        items = value.get("items")
        if type(items) is not list or value.get("size") != len(items):
            return None
        value = items
    if type(value) is not list:
        return None
    n = len(vertices)
    if len(value) == n:
        return dict(zip(vertices, value))
    if vertices[0] == 1 and len(value) == n + 1:
        return {v: value[v] for v in vertices}
    return None


def _trace_snapshot(diagram, student, role):
    name = diagram.get("trace", {}).get(role)
    if not name or student.get("trace_status") != "complete":
        return None, None
    function = diagram.get("function", "<module>")
    for event in reversed(student.get("events", [])):
        if event.get("function") != function:
            continue
        cells = _cells(event.get("locals", {}).get(name), diagram["vertices"])
        if cells is not None:
            return cells, event
    return None, None


def _int(value):
    return type(value) is int


def _changing_vectors(diagram, execution):
    """Complete, changing per-vertex integer vectors, independent of names.

    Keep the last snapshot for each actual frame and variable. Never turn a
    truncated or ambiguous collection into a semantic binding.
    """
    if execution.get("trace_status") != "complete":
        return []
    latest, changed = {}, set()
    for event in execution.get("events", []):
        frame = event.get("frame_id")
        if type(frame) is not str or type(event.get("locals")) is not dict:
            continue
        for name, value in event["locals"].items():
            cells = _cells(value, diagram["vertices"])
            if cells is None or any(not _int(v) for v in cells.values()):
                continue
            key = (frame, name)
            if key in latest and latest[key][0] != cells:
                changed.add(key)
            latest[key] = (cells, event)
    return [(*latest[key], key[1]) for key in latest if key in changed]


def _infer_endpoints(diagram, adj, reference, expected):
    """A uniquely supported interpretation, not a reviewed task definition."""
    if len(adj) < 3 or expected < 0:
        return None
    candidates = set()
    vectors = _changing_vectors(diagram, reference)
    for source in adj:
        if not any(cells[source] == 0 for cells, _, _ in vectors):
            continue
        distances = {v: _route(adj, source, v)["cost"] for v in adj}
        if None in distances.values():
            continue
        if any(all(str(cells[v]) == distances[v] for v in adj) for cells, _, _ in vectors):
            candidates.update((source, v) for v in adj if v != source and distances[v] == str(expected))
    return next(iter(candidates)) if len(candidates) == 1 else None


def _trace_route(diagram, adj, source, target, student, reported):
    distances, event = _trace_snapshot(diagram, student, "distances")
    name = diagram.get("trace", {}).get("distances")
    inferred = False
    if not name:
        candidates = [(cells, e, n) for cells, e, n in _changing_vectors(diagram, student)
                      if cells.get(source) == 0 and cells.get(target) == reported]
        if len(candidates) == 1:
            distances, event, name = candidates[0]
            inferred = True
    if not distances or not _int(distances.get(source)) or not _int(distances.get(target)) or distances.get(source) != 0 or distances.get(target) != reported:
        return None, None, None
    if type(event.get("event_id")) is not str or type(event.get("line")) is not int:
        return None, None, None
    replay = None
    if type(event.get("frame_id")) is str and type(event.get("event_id")) is str:
        replay = {"frame_id": event["frame_id"], "function": event.get("function"), "name": name,
                  "event_id": event["event_id"], "basis": "inferred_vector" if inferred else "configured"}
    # An inequality is checked against an actual complete bound snapshot.
    # This proves a violated shortest-distance condition, not the causal line.
    violations = []
    for u, neighbors in adj.items():
        du = distances.get(u)
        if not _int(du) or du < 0:
            continue
        for v, (weight, i) in neighbors.items():
            dv = distances.get(v)
            if _int(dv) and dv >= 0 and du + weight < dv:
                violations.append((v != target, dv - du - weight, u, v, weight, i))
    transition = None
    if violations and type(event.get("event_id")) is str and type(event.get("line")) is int:
        _, _, u, v, weight, i = min(violations)
        transition = {"kind": "distance_inequality", "from": u, "to": v, "edge_index": i,
                      "from_distance": str(distances[u]), "to_distance": str(distances[v]),
                      "candidate": str(distances[u] + weight), "weight": str(weight),
                      "event_id": event["event_id"], "line": event["line"]}
        if inferred:
            transition["basis"] = "inferred_vector"
    # A configured predecessor snapshot can reconstruct a path. Require the
    # same frame and a cost matching the actual reported distance.
    parents, parent_event = _trace_snapshot(diagram, student, "parents")
    if not inferred and parents and parent_event.get("frame_id") == event.get("frame_id") and parent_event.get("event_id") == event.get("event_id"):
        rev = [target]
        while rev[-1] != source:
            p = parents.get(rev[-1])
            if not _int(p) or p not in adj or p in rev or rev[-1] not in adj[p]:
                break
            rev.append(p)
        if rev[-1] == source:
            route = _printed_path(adj, source, target, rev[::-1])
            if route.get("cost") == str(reported):
                return {**route, "basis": "bound_predecessor_snapshot",
                        "event_id": event["event_id"], "line": event["line"]}, transition, replay
    # Tight edges yield a route consistent with the final recorded distance
    # vector. This is not a recorded predecessor/selected path.
    tight = {u: {v: (w, i) for v, (w, i) in neighbors.items()
                if _int(distances.get(u)) and _int(distances.get(v)) and
                distances[u] >= 0 and distances[u] + w == distances[v]}
             for u, neighbors in adj.items()}
    route = _route(tight, source, target)
    if route["status"] == "optimal" and route["cost"] == str(reported):
        return {**route, "basis": "inferred_distance_consistent_route" if inferred else "distance_consistent_route",
                "event_id": event["event_id"], "line": event["line"]}, transition, replay
    return None, transition, replay


def graph_path_evidence(diagram, witness, binding=None):
    """Produce only case-specific path evidence; never alter the judge verdict."""
    if not diagram or diagram.get("kind") != "graph" or diagram.get("too_large") or not witness:
        return None
    vertices = diagram.get("vertices", [])
    if not vertices:
        return None
    adj = _adjacency(diagram)
    if adj is None:
        return {"status": "unavailable", "reason": "negative_or_unsupported_weights"} if binding else None
    reference, student = witness.get("reference", {}), witness.get("student", {})
    if reference.get("status") != "ok":
        return None
    expected = _tokens(reference.get("stdout"))
    actual = _tokens(student.get("stdout")) if student.get("status") == "ok" else None
    if binding:
        source = _endpoint(binding["source"], vertices, witness["case"])
        target = _endpoint(binding["target"], vertices, witness["case"])
        mode = binding["output"]
        provenance = "configured"
    else:
        if not expected:
            return None
        if len(expected) == 1:
            endpoints = _infer_endpoints(diagram, adj, reference, expected[0])
            if endpoints is None:
                return None
            source, target = endpoints
            mode, provenance = "distance", "trace_interpretation"
        else:
            source, target = expected[0], expected[-1]
            mode, provenance = "vertices", "output_interpretation"
    if source not in adj or target not in adj:
        return {"status": "unavailable", "reason": "endpoint_outside_case"} if binding else None
    optimal = _route(adj, source, target)
    if mode == "vertices":
        ref = _printed_path(adj, source, target, expected)
        agrees = ((ref["status"] == "unreachable_claim" and optimal["status"] == "unreachable") or
                  (ref["status"] == "valid_path" and ref["cost"] == optimal["cost"]))
    else:
        agrees = bool(expected and len(expected) == 1 and
                      (str(expected[0]) == optimal["cost"] or
                       (expected[0] == -1 and optimal["status"] == "unreachable")))
    if not agrees:
        return {"status": "unavailable", "reason": "reference_conflicts_with_shortest_path"} if binding else None
    if mode == "vertices" and ref["status"] == "valid_path":
        optimal = {**ref, "status": "optimal", "basis": "reference_stdout_checked"}
    else:
        optimal["basis"] = "independent_shortest_path"
    transition, replay = None, None
    if mode == "vertices":
        shown = {**_printed_path(adj, source, target, actual), "basis": "student_stdout"}
        if shown["status"] == "valid_path":
            _, transition, replay = _trace_route(diagram, adj, source, target, student, int(shown["cost"]))
    elif actual and len(actual) == 1:
        reported = actual[0]
        if reported == -1:
            shown = {"status": "unreachable_claim", "basis": "student_stdout", "reported_cost": "-1"}
        else:
            route, transition, replay = _trace_route(diagram, adj, source, target, student, reported)
            shown = {**(route or {"status": "distance_only", "basis": "student_stdout"}),
                     "reported_cost": str(reported)}
    else:
        shown = {"status": "unavailable", "reason": "not_single_integer_distance"}
    if shown["status"] == "valid_path" or (shown.get("cost") is not None and shown["status"] == "optimal"):
        shown["status"] = "optimal" if shown["cost"] == optimal["cost"] else "suboptimal"
    if shown["status"] == "unreachable_claim":
        shown["status"] = "unreachable" if optimal["status"] == "unreachable" else "incorrect_unreachable_claim"
    if shown["status"] == "distance_only":
        shown["distance_matches"] = shown["reported_cost"] == optimal["cost"]
    return {"status": "verified", "binding": provenance, "mode": mode, "source": source, "target": target,
            "reference": optimal, "student": shown, "transition": transition,
            "replay_binding": replay, "parallel_edge_cost": "minimum_compatible_edge"}
