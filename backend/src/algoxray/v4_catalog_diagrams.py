"""Checked input bindings for data-structure diagrams in the student catalog."""
import ast
import math
from collections import Counter


FIELD_KINDS = {"graph": "matrix", "array": "ints", "grid": "matrix"}
GRAPH_ROLES = {"current", "visited", "frontier", "distances", "parents"}


def _number(value):
    return ((type(value) is int and abs(value) <= 2**53 - 1) or
            (type(value) is float and math.isfinite(value) and (not value.is_integer() or abs(value) <= 2**53 - 1)))


def _complete_list(value):
    if type(value) is list and len(value) <= 24:
        return value
    if (type(value) is dict and value.get("kind") in ("list", "tuple") and value.get("truncated") is False
            and type(value.get("items")) is list and len(value["items"]) == value.get("size") <= 24):
        return value["items"]
    return None


def _table(value):
    def cells(row):
        return row and all(_number(cell) or type(cell) is bool or cell is None for cell in row)

    items = _complete_list(value)
    if cells(items):
        return "list", (len(items),), items
    if items:
        matrix = [_complete_list(row) for row in items]
        if all(cells(row) for row in matrix):
            width = len(matrix[0])
            if len(matrix) * width <= 144 and all(len(row) == width for row in matrix):
                return "matrix", (len(matrix), width), matrix
    return None


def trace_tables(events):
    """Find finite, complete collections with a changed snapshot in one frame."""
    def comparable(values):
        # JavaScript keeps booleans distinct from numbers and treats 1 and 1.0 alike.
        return tuple(comparable(item) if type(item) is list else str(item) if type(item) is bool else item
                     for item in values)

    previous = {}
    changes = Counter()
    for event in events:
        frame = event.get("frame_id")
        function = event.get("function")
        if type(frame) is not str or type(function) is not str or type(event.get("locals")) is not dict:
            continue
        current = {}
        for name, value in event["locals"].items():
            table = _table(value)
            if table is None:
                continue
            layout, shape, values = table
            identity = (frame, function, name, layout)
            normalized = comparable(values)
            current[identity] = (shape, normalized)
            if identity in previous.get(frame, {}):
                prior_shape, prior = previous[frame][identity]
                if prior_shape == shape and prior != normalized:
                    changes[identity] += 1
        previous[frame] = current
    return [{"frame_id": frame, "function": function, "name": name, "layout": layout, "observed_changes": count}
            for (frame, function, name, layout), count in changes.most_common(8)]


def array_index_observations(source, events):
    """Snapshot values for simple name-indexed collections on the current line."""
    try:
        tree = ast.parse(source)
    except (SyntaxError, ValueError, RecursionError, TypeError):
        return {}
    access = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.Subscript) and isinstance(node.value, ast.Name) and isinstance(node.slice, ast.Name):
            pair = (node.value.id, node.slice.id)
            bindings = access.setdefault(node.lineno, [])
            if pair not in bindings:
                bindings.append(pair)
    result = {}
    for event in events:
        event_id, values = event.get("event_id"), event.get("locals")
        if event.get("snapshot_timing") != "before_line" or type(event_id) is not str or type(values) is not dict:
            continue
        observed = []
        for collection, variable in access.get(event.get("line"), []):
            items, index = _complete_list(values.get(collection)), values.get(variable)
            if not items or type(index) is not int or not -len(items) <= index < len(items):
                continue
            value = items[index]
            if _number(value) or type(value) is bool or value is None:
                observed.append({"collection": collection, "variable": variable, "index": index, "value": value})
            if len(observed) == 4:
                break
        if observed:
            result[event_id] = observed
        if len(result) == 200:
            break
    return result


def validate_diagram(manifest, kind, config):
    if kind not in FIELD_KINDS:
        if config is not None:
            raise ValueError("Diagram configuration requires a graph, array or grid")
        return
    if type(config) is not dict or type(config.get("field")) is not str:
        raise ValueError("Choose the input field to visualize")
    field = next((f for f in manifest["fields"] if f["name"] == config["field"]), {})
    accepted = (FIELD_KINDS[kind], "edges") if kind == "graph" else (FIELD_KINDS[kind],)
    if field.get("kind") not in accepted or "repeat" in manifest:
        raise ValueError("This visualization requires a matching field in a single-case input")
    if kind != "graph":
        if set(config) != {"field"}:
            raise ValueError("Array and grid diagrams require only an input field")
        return
    if set(config) - {"field", "vertex_base", "trace", "function", "path_comparison"}:
        raise ValueError("Invalid graph configuration")
    base = config.get("vertex_base", 0)
    if type(base) is not int or base not in (0, 1):
        raise ValueError("Graph numbering must start at 0 or 1")
    if field["kind"] == "edges":
        if "vertex_base" in config and base != field.get("base", 1):
            raise ValueError("Edge-list numbering comes from the field's base")
    else:
        square = field.get("rows_from") == field.get("cols_from") and field.get("rows") == field.get("cols")
        if not square or not 0 <= field["min"] <= field["max"] <= 1:
            raise ValueError("Graph diagrams require a square 0/1 adjacency matrix for a directed graph")
    roles = config.get("trace", {})
    if type(roles) is not dict or not roles.keys() <= GRAPH_ROLES or any(
        type(name) is not str or not name.isidentifier() or len(name) > 60 for name in roles.values()
    ):
        raise ValueError("Graph trace roles must refer to valid Python variable names")
    function = config.get("function", "<module>")
    if type(function) is not str or len(function) > 60 or (function != "<module>" and not function.isidentifier()):
        raise ValueError("Specify a Python function name for the graph trace")
    if "path_comparison" in config:
        from .v4_graph_paths import validate_path_binding
        validate_path_binding(manifest, config["path_comparison"])


def effective_visualization(package):
    """The configured drawing, or a diagram for an unambiguous input field.

    "execution" without a visual configuration is what the operator form stores
    when nothing was chosen, so it is treated as unconfigured. The default comes
    from the field kinds and uses a graph first when there is one edge list.
    Stored packages are not rewritten, so their digests stay the same.
    """
    meta = package["catalog"]
    kind, config = meta["visualization"], meta.get("visual_config")
    manifest = package["manifest"]
    if kind != "execution" or config is not None or type(manifest) is not dict:
        return kind, config
    fields = manifest.get("fields", ())
    edges = [field["name"] for field in fields if field.get("kind") == "edges"]
    if len(edges) == 1:
        return "graph", {"field": edges[0]}
    arrays = [field["name"] for field in fields if field.get("kind") == "ints"]
    if not edges and len(arrays) == 1:
        return "array", {"field": arrays[0]}
    # A single matrix field (e.g. a character board) is drawn as a grid (AX-R3-009).
    matrices = [field["name"] for field in fields if field.get("kind") == "matrix"]
    if not edges and not arrays and len(matrices) == 1:
        return "grid", {"field": matrices[0]}
    return kind, config


def _single_case(package, case):
    """The one drawable case: the input itself, or the only case of a repeated input."""
    if "repeat" not in package["manifest"]:
        return case
    cases = case.get("cases")
    return cases[0] if type(cases) is list and len(cases) == 1 and type(cases[0]) is dict else None


GRID_LIMIT = 30


def sample_diagram(package):
    """Drawing of the first published example, for a run with no failing input to draw."""
    controls = [c for c in package.get("controls") or () if type(c) is dict and type(c.get("case")) is dict]
    published = [c for c in controls if c.get("origin") == "published"] or controls
    if not published:
        return None
    diagram = input_diagram(package, {"case": published[0]["case"]})
    if not diagram or diagram.get("too_large"):
        return None
    diagram["source"] = "sample"
    return diagram


def input_diagram(package, witness):
    kind, config = effective_visualization(package)
    if kind not in FIELD_KINDS or not witness or not witness.get("case"):
        return None
    case = _single_case(package, witness["case"])
    if case is None or config["field"] not in case:
        return None
    values = case[config["field"]]
    if kind == "array":
        return {"kind": kind, "values": values[:64], "size": len(values)}
    if kind == "grid":
        if len(values) > GRID_LIMIT or any(len(row) > GRID_LIMIT for row in values):
            return {"kind": kind, "size": len(values), "columns": max((len(row) for row in values), default=0), "too_large": True}
        field = next((f for f in package["manifest"]["fields"] if f["name"] == config["field"]), {})
        alphabet = field.get("alphabet")
        if type(alphabet) is str and alphabet:
            # Character boards are stored as alphabet indices; show the characters.
            values = [[alphabet[v] if type(v) is int and 0 <= v < len(alphabet) else v for v in row] for row in values]
        return {"kind": kind, "values": values}
    field = next((f for f in package["manifest"]["fields"] if f["name"] == config["field"]), {})
    if field.get("kind") == "edges":
        # Vertices come from the witness's actual n, not the declared maximum.
        base = field.get("base", 1); n = case[field["vertices_from"]]
        if n > 24 or len(values) > 96:
            return {"kind": kind, "size": n, "edge_count": len(values), "too_large": True}
        result = {"kind": kind, "vertices": list(range(base, base + n)), "edges": [[u, v] for u, v, *_ in values],
                  "directed": bool(field.get("directed")), "trace": config.get("trace", {}), "function": config.get("function", "<module>")}
        if "weights" in field:
            result["weights"] = [row[2] for row in values]
        # A per-vertex input list (length n, read from the witness) is drawn on the
        # vertices, so the learner sees the values the failure depends on.
        for other in package["manifest"]["fields"]:
            items = case.get(other["name"])
            if (other.get("kind") == "ints" and other.get("length_from") == field["vertices_from"]
                    and type(items) is list and len(items) == n and all(_number(x) for x in items)):
                result["vertex_inputs"] = {"name": other["name"], "values": items}
                break
        return result
    base = config.get("vertex_base", 0)
    edges = [[i + base, j + base] for i, row in enumerate(values) for j, connected in enumerate(row) if connected]
    vertices = list(range(base, base + len(values)))
    if len(vertices) > 24 or len(edges) > 96:
        return {"kind": kind, "size": len(vertices), "edge_count": len(edges), "too_large": True}
    return {"kind": kind, "vertices": vertices, "edges": edges, "trace": config.get("trace", {}),
            "function": config.get("function", "<module>")}


NONFINITE = {"unavailable": True, "kind": "nonfinite_float"}


def _vertex_values(value, size):
    """A complete snapshot of `size` scalar cells (int, bool, None, finite or infinite float)."""
    items = value if type(value) is list else None
    if (type(value) is dict and value.get("kind") in ("list", "tuple") and value.get("truncated") is False
            and type(value.get("items")) is list and len(value["items"]) == value.get("size")):
        items = value["items"]
    if items is None or len(items) != size:
        return None
    if not all(_number(cell) or type(cell) is bool or cell is None or cell == NONFINITE for cell in items):
        return None
    return items


def vertex_overlays(diagram, events, *, limit=4):
    """Trace locals that hold one value per vertex and change while the program runs.

    The choice uses only shape and change: a scalar list of length n (position i
    is vertex base+i) or n+1 (position v is vertex v). Variable names play no
    part, and the result says what was observed, not what the list means.
    """
    if not diagram or diagram.get("kind") != "graph" or diagram.get("too_large"):
        return []
    vertices = diagram["vertices"]; n = len(vertices); base = vertices[0] if vertices else 0
    alignments = {n: "position", n + 1: "label"}
    last, changes = {}, Counter()
    for event in events:
        function = event.get("function")
        if type(function) is not str or type(event.get("locals")) is not dict:
            continue
        for name, value in event["locals"].items():
            for size in alignments:
                cells = _vertex_values(value, size)
                if cells is None:
                    continue
                identity = (function, name, size)
                comparable = tuple("inf" if cell == NONFINITE else str(cell) if type(cell) is bool else cell for cell in cells)
                if identity in last and last[identity] != comparable:
                    changes[identity] += 1
                last[identity] = comparable
    ranked = sorted((identity for identity, count in changes.items() if count),
                    key=lambda identity: (-changes[identity], identity[0], identity[1], identity[2]))
    return [{"function": function, "name": name, "size": size, "alignment": alignments[size],
             "vertex_base": base, "observed_changes": changes[(function, name, size)], "label": "observed"}
            for function, name, size in ranked[:limit]]


def diagram_choices(structure, witness, tables=()):
    choices = [structure["kind"]] if structure and not structure.get("too_large") else []
    numeric = any(
        _number(value)
        for event in witness["student"].get("events", []) for value in event.get("locals", {}).values()
    )
    if numeric:
        choices.append("numeric")
    if tables:
        choices.append("trace_table")
    return choices


def graph_diagram_with_evidence(package, witness, student_source=None):
    """Keep the original input topology; add checked route evidence when available."""
    diagram = input_diagram(package, witness)
    if diagram and diagram["kind"] == "graph" and not diagram.get("too_large"):
        from .v4_graph_paths import graph_path_evidence
        _, config = effective_visualization(package)
        evidence = None
        if not config.get("path_comparison"):
            from .v4_graph_vector_paths import vector_path_evidence
            evidence = vector_path_evidence(diagram, witness, package["manifest"], student_source)
        if not evidence:
            evidence = graph_path_evidence(diagram, witness, config.get("path_comparison"))
        if evidence:
            diagram["path_evidence"] = evidence
            if evidence.get("status") == "verified":
                from .v4_graph_walkthrough import graph_walkthrough
                walkthrough = graph_walkthrough(diagram, evidence, witness, student_source)
                if walkthrough:
                    diagram["walkthrough"] = walkthrough
    return diagram
