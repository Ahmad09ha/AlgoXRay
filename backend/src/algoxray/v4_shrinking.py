"""Constraint-aware, strictly decreasing candidate transformations.

The validator remains the authority. This is a bounded greedy search vocabulary,
not a guarantee of global or one-minimal input size.
"""
from .v4_contracts import validate_case, serialize, digest

def complexity(manifest, case):
    size = cost = 0
    for field in manifest["fields"]:
        value = case[field["name"]]
        if type(value) is int:
            cost += abs(value)
        elif field["kind"] in ("edges", "records"):
            size += len(value)
            cost += sum(abs(x) for row in value for x in row)
        elif type(value) is str:
            size += len(value)
            cost += int(value) if "decimal_min" in field else field["choices"].index(value) if "choices" in field else sum(field["alphabet"].index(x) for x in value)
        elif field["kind"] == "matrix":
            size += sum(map(len, value))
            if "ones" in field:
                flat=[x for row in value for x in row]
                cost += sum((len(flat)-i)*x for i,x in enumerate(flat))
            else:cost += sum(abs(x) for row in value for x in row)
        else:
            size += len(value)
            cost += sum(abs(x) for x in value)
    return size, cost

def deletion_windows(length, minimum):
    """Try large contiguous removals first, including middle blocks."""
    remove = length - minimum
    while remove > 0:
        step=max(remove,(length-remove)//8) if length>1000 else remove
        starts = list(range(0, length - remove + 1, step))
        if starts[-1] != length - remove:
            starts.append(length - remove)
        for start in starts:
            yield start, start + remove
        remove //= 2

def numeric_values(value, low, high):
    target = min(high, max(low, 0))
    for v in (target, target + (value-target)//2, low, high):
        if low <= v <= high and abs(v) < abs(value):
            yield v

def _edge_candidates(manifest, case, field):
    """Fewer edges, one vertex fewer (relabelled), lighter weights; the validator decides."""
    name = field["name"]; edges = case[name]; base = field.get("base", 1)
    vn = field["vertices_from"]; cn = field.get("count_from"); n = case[vn]
    if cn and edges:
        low = next(f["min"] for f in manifest["fields"] if f["name"] == cn)
        for a, b in deletion_windows(len(edges), max(0, low)):
            yield {**case, cn: case[cn] - (b - a), name: edges[:a] + edges[b:]}
    degree = {}
    for u, v, *_ in edges:
        degree[u] = degree.get(u, 0) + 1; degree[v] = degree.get(v, 0) + 1
    for k in sorted(range(base, base + n), key=lambda x: (degree.get(x, 0), -x))[:6]:
        kept = [[u - (u > k), v - (v > k), *w] for u, v, *w in edges if k not in (u, v)]
        d = {**case, vn: n - 1, name: kept}
        if cn:
            d[cn] = len(kept)
        yield d
    if "weights" in field and edges:
        lo = field["weights"]["min"]
        if any(row[2] != lo for row in edges):
            yield {**case, name: [[u, v, lo] for u, v, _ in edges]}
            yield {**case, name: [[u, v, (w + lo) // 2] for u, v, w in edges]}

def candidates(manifest, case):
    from .v4_spec_v2 import bounds, element_bounds, reflow_words

    validate_case(manifest, case)
    fields = manifest["fields"]
    original = complexity(manifest, case)
    seen = set()
    def valid(candidate):
        # Same accepted set as before, cheapest test first: a candidate that is not smaller
        # (e.g. zeroing a window that is already zero) or already seen never reaches the full
        # validation, which costs ~0.15 s on a 41668-vertex tree.
        try:
            if complexity(manifest, candidate) >= original:
                return None
            key = digest(candidate)
            if key in seen:
                return None
            serialize(manifest, candidate)
            seen.add(key)
            return candidate
        except (ValueError, TypeError, KeyError, IndexError, AttributeError):
            pass
        return None

    # Resize a shared dimension in all dependent fields using the same indices.
    for field in fields:
        if field["kind"] == "edges":
            for d in _edge_candidates(manifest, case, field):
                candidate = valid(d)
                if candidate is not None:
                    yield candidate
    for field in fields:
        name = field["name"]
        value = case[name]
        if field["kind"] != "int":
            continue
        dependents = [f for f in fields if name in
                      (f.get("length_from"), f.get("rows_from"), f.get("cols_from"))
                      or (f["kind"] == "records" and f.get("count_from") == name)]
        if not dependents:
            continue
        # AX-R2-001: edges keep naming every old vertex, so a cut that leaves an edge endpoint
        # beyond the new vertex count is invalid by construction. Skipping it saves a full
        # validation of a large case (hundreds of them on a 41668-vertex tree).
        needed = max([max((max(u, v) for u, v, *_ in case[g["name"]]), default=g.get("base", 1) - 1) - g.get("base", 1) + 1
                      for g in fields if g["kind"] == "edges" and g.get("vertices_from") == name] or [0])
        for start, stop in deletion_windows(value, field["min"]):
            if needed > value - (stop - start):
                continue
            d = {**case, name: value-(stop-start)}
            def cut(seq):
                return seq[:start] + seq[stop:]
            for f in dependents:
                v = case[f["name"]]
                if f["kind"] in ("ints","word","records"):
                    v = cut(v)
                else:
                    if f.get("rows_from") == name:
                        v = cut(v)
                    if f.get("cols_from") == name:
                        v = [cut(row) for row in v]
                d[f["name"]] = v
            try:d=reflow_words(fields,d)
            except ValueError:continue
            candidate = valid(d)
            if candidate is not None:
                yield candidate

    for field in fields:
        name, kind = field["name"], field["kind"]
        v = case[name]
        if kind == "edges":
            continue
        if kind == "records":
            # R6: rows are removed with their count above; here values move toward 0 per column.
            from .v4_records import column_bounds
            bounds = column_bounds(field, case)
            def records():
                yield [[min(hi, max(lo, 0)) for lo, hi in bounds] for _ in v]
                for i, row in enumerate(v):
                    for j, x in enumerate(row):
                        for y in numeric_values(x, *bounds[j]):
                            yield v[:i] + [row[:j] + [y] + row[j+1:]] + v[i+1:]
            for x in records():
                candidate = valid({**case, name: x})
                if candidate is not None:
                    yield candidate
            continue
        low, high = field["min"], field["max"]
        if kind == "int":
            low, high = bounds(manifest, field, case)
            for dependent in fields:
                if dependent.get("max_from") == name and case[dependent["name"]]:
                    low = max(low, -(-max(case[dependent["name"]])//dependent.get("max_from_factor",1)))
                if dependent.get("min_from") == name and case[dependent["name"]]:
                    high = min(high, min(case[dependent["name"]]))
            options = numeric_values(v, low, high)
        elif kind == "word":
            def words():
                if "decimal_min" in field:
                    yield from map(str,numeric_values(int(v),int(field["decimal_min"]),int(field["decimal_max"])))
                    return
                if "choices" in field:
                    yield from field["choices"]
                    return
                if "char_counts" in field:
                    # R7: keep the counted characters; drop or flatten the others.
                    counts = field["char_counts"]
                    free = [c for c in field["alphabet"] if c not in counts]
                    yield "".join(c for c in v if c in counts)
                    if free:
                        yield "".join(c if c in counts else free[0] for c in v)
                if "separator" in field:
                    sep=field["separator"];terms=v.split(sep)
                    for a,b in deletion_windows(len(terms),(low+2)//2):
                        yield sep.join(terms[:a]+terms[b:])
                    first=field["alphabet"].replace(sep,"")[0]
                    yield sep.join([first]*len(terms))
                    for i in range(len(terms)):yield sep.join(terms[:i]+[first]+terms[i+1:])
                    return
                for a,b in deletion_windows(len(v), low):
                    yield v[:a] + v[b:]
                first = field["alphabet"][0]
                yield first * len(v)
                for i in range(len(v)):
                    yield v[:i] + first + v[i+1:]
            options = words()
        else:
            low, high = element_bounds(field, case)
            target = min(high, max(low, 0))
            def arrays():
                if kind == "matrix":
                    if "ones" in field:
                        ones=[(i,j) for i,row in enumerate(v) for j,x in enumerate(row) if x==1]
                        zeros=[(i,j) for i,row in enumerate(v) for j,x in enumerate(row) if x==0]
                        for i,j in ones[:4]:
                            for k,l in reversed(zeros[-8:]):
                                if (k,l)<(i,j):continue
                                d=[row[:] for row in v];d[i][j]=0;d[k][l]=1
                                yield d
                        return
                    yield [[target for x in row] for row in v]
                    for i,row in enumerate(v):
                        for j,x in enumerate(row):
                            for y in numeric_values(x,low,high):
                                yield v[:i]+[row[:j]+[y]+row[j+1:]]+v[i+1:]
                else:
                    if "allowed" in field:
                        # R7: the smallest-magnitude allowed value everywhere.
                        from .v4_value_sets import snap
                        t = snap(field["allowed"], target, low, high)
                        if t is not None:
                            yield [t] * len(v)
                    yield [target]*len(v)
                    for a,b in deletion_windows(len(v), 0):
                        yield v[:a]+[target]*(b-a)+v[b:]
                    for i,x in enumerate(v):
                        for y in numeric_values(x,low,high):
                            yield v[:i]+[y]+v[i+1:]
            options = arrays()
        for x in options:
            try:d=reflow_words(fields,{**case,name:x})
            except ValueError:continue
            candidate = valid(d)
            if candidate is not None:
                yield candidate

def failure_signature(result):
    """Compatible symptoms, not a proof of identical root cause."""
    kind = result.get("kind")
    if kind == "wrong_answer":
        return {"kind":kind}
    if kind == "exception":
        student = result.get("student", {})
        location = student.get("failure_location")
        detail = student.get("detail")
        if type(location) is dict and type(location.get("line")) is int and type(detail) is str:
            return {"kind":kind,"detail":detail,"line":location["line"],
                    "function":location.get("function")}
    return None

# R7: big legal steps for a large failing input --------------------------------------------
# smaller() above stays the fine-grained reducer (its order is part of the domain
# fingerprint). The engine tries these coarse candidates first while the witness is large:
# halves of edge lists, cases and sized lists, vertices that no edge names dropped and the
# rest renumbered, connected halves of graphs, and every value lowered at once. Each
# candidate is checked by the declared validator; none is assumed legal.

SMALL_INPUT_BYTES = 4096
LARGE_INPUT_BYTES = 65536

def _sized_by(fields, name):
    """Fields whose positions are indexed by the integer field `name`, with the axes it sizes."""
    out = []
    for f in fields:
        axes = [a for a in ("length", "rows", "cols") if f.get(a + "_from") == name]
        if f["kind"] == "records" and f.get("count_from") == name:
            axes.append("count")
        if axes:
            out.append((f, axes))
    return out

def _select_positions(fields, case, name, keep, prefix):
    """Keep positions `keep` (ascending, 0-based) of every field sized by `name`.

    A field with a size offset (n-1 values) has no position per index, so only a prefix
    (prefix=True, keep == range(k)) is cut from it; otherwise None."""
    keep = list(keep)
    d = {**case, name: len(keep)}
    for f, axes in _sized_by(fields, name):
        if not prefix and any(f.get(a + "_offset", 0) for a in axes):
            return None
        v = case[f["name"]]
        def pick(seq, axis):
            if prefix:
                return seq[:len(keep) + f.get(axis + "_offset", 0)]
            return "".join(seq[i] for i in keep) if type(seq) is str else [seq[i] for i in keep]
        if f["kind"] == "matrix":
            if "rows" in axes:
                v = pick(v, "rows")
            if "cols" in axes:
                v = [pick(row, "cols") for row in v]
        else:
            v = pick(v, axes[0])
        d[f["name"]] = v
    return d

def _vertex_groups(fields):
    groups = {}
    for f in fields:
        if f["kind"] == "edges":
            groups.setdefault(f["vertices_from"], []).append(f)
    return groups

def _named_vertices(case, edge_fields):
    return {x - f.get("base", 1) for f in edge_fields for row in case[f["name"]] for x in row[:2]}

def _pad(keep, n, low):
    """At least `low` vertices: add the smallest unused indices."""
    keep = set(keep)
    i = 0
    while len(keep) < low and i < n:
        keep.add(i)
        i += 1
    return sorted(keep)

def _relabel(fields, case, name, edge_fields, keep, prefix=False):
    """Keep vertices `keep` and the edges between them, renumbered in order."""
    d = _select_positions(fields, case, name, keep, prefix)
    if d is None:
        return None
    index = {old: new for new, old in enumerate(keep)}
    for f in edge_fields:
        b = f.get("base", 1)
        rows = [[index[u - b] + b, index[v - b] + b, *w] for u, v, *w in case[f["name"]]
                if u - b in index and v - b in index]
        d[f["name"]] = rows
        if "count_from" in f:
            d[f["count_from"]] = len(rows)
    return d

def _compact(fields, case):
    """Drop every vertex no edge names (keeping the declared minimum count)."""
    by_name = {f["name"]: f for f in fields}
    for name, edge_fields in _vertex_groups(fields).items():
        n = case[name]
        keep = _pad(_named_vertices(case, edge_fields), n, by_name[name]["min"])
        if len(keep) < n:
            d = _relabel(fields, case, name, edge_fields, keep)
            if d is not None:
                case = d
    return case

def _search_order(n, case, edge_fields):
    """Breadth-first order over the undirected view; a prefix induces a connected part."""
    adjacent = [[] for _ in range(n)]
    for f in edge_fields:
        b = f.get("base", 1)
        for u, v, *_ in case[f["name"]]:
            adjacent[u - b].append(v - b)
            adjacent[v - b].append(u - b)
    seen = [False] * n
    order = []
    for start in range(n):
        if seen[start]:
            continue
        seen[start] = True
        queue = [start]
        for x in queue:
            order.append(x)
            for y in adjacent[x]:
                if not seen[y]:
                    seen[y] = True
                    queue.append(y)
    return order

def _lowered(values, low, high, mode):
    target = min(high, max(low, 0))
    if mode == "minimum":
        return [target] * len(values)
    start = target if mode == "rank" else min(high, max(low, 1))
    ranks = {x: i for i, x in enumerate(sorted(set(values)))}
    if start + len(ranks) - 1 > high:
        return None
    return [start + ranks[x] for x in values]

def _values(fields, case, mode):
    """Every integer list, record column and edge weight lowered at once (equal values stay equal)."""
    from .v4_domain_runtime import element_bounds
    from .v4_records import column_bounds
    d = dict(case)
    for f in fields:
        v = case[f["name"]]
        if not v:
            continue
        if f["kind"] == "ints":
            new = _lowered(v, *element_bounds(f, case), mode)
        elif f["kind"] == "records":
            columns = [_lowered([row[j] for row in v], lo, hi, mode) for j, (lo, hi) in enumerate(column_bounds(f, case))]
            new = None if None in columns else [list(row) for row in zip(*columns)]
        elif f["kind"] == "edges" and "weights" in f:
            weights = _lowered([row[2] for row in v], f["weights"]["min"], f["weights"]["max"], mode)
            new = None if weights is None else [[a, b, w] for (a, b, _), w in zip(v, weights)]
        else:
            continue
        if new is not None:
            d[f["name"]] = new
    return d

def _vertex_cuts(fields, case):
    """Vertices no edge names dropped and the rest renumbered; n lowered to the largest named vertex."""
    by_name = {f["name"]: f for f in fields}
    for name, edge_fields in _vertex_groups(fields).items():
        n, low = case[name], by_name[name]["min"]
        used = _named_vertices(case, edge_fields)
        if not used:
            continue
        keep = _pad(used, n, low)
        if len(keep) < n:
            yield _relabel(fields, case, name, edge_fields, keep)
        top = max(max(used) + 1, low)
        if top < n:
            yield _relabel(fields, case, name, edge_fields, range(top), prefix=True)

def _coarse_body(fields, case):
    by_name = {f["name"]: f for f in fields}
    groups = _vertex_groups(fields)
    yield from _vertex_cuts(fields, case)
    for f in fields:
        if f["kind"] != "edges" or "count_from" not in f or len(case[f["name"]]) < 2:
            continue
        rows, low = case[f["name"]], by_name[f["count_from"]]["min"]
        # Delta-debugging order: each half, then each quarter removed; unnamed vertices are
        # dropped in the same step so the probe input shrinks with the edge list.
        half, size = len(rows) // 2, len(rows)
        parts = [rows[:half], rows[half:]]
        if size >= 4:
            bounds = [size * i // 4 for i in range(5)]
            parts += [rows[:bounds[i]] + rows[bounds[i + 1]:] for i in range(4)]
        parts = [part for part in parts if len(part) >= low]
        for part in parts:
            yield _compact(fields, {**case, f["count_from"]: len(part), f["name"]: part})
        for part in parts[:2]:
            yield {**case, f["count_from"]: len(part), f["name"]: part}
    for name, edge_fields in groups.items():
        n, low = case[name], by_name[name]["min"]
        k = max(low, n // 2)
        if n < 4 or k >= n:
            continue
        order = _search_order(n, case, edge_fields)
        for part in (order[:k], order[n - k:]):
            yield _relabel(fields, case, name, edge_fields, sorted(part))
    for f in fields:
        name = f["name"]
        if f["kind"] != "int" or name in groups or not _sized_by(fields, name):
            continue
        n = case[name]
        k = max(f["min"], n // 2)
        if k >= n:
            continue
        yield _select_positions(fields, case, name, range(k), True)
        yield _select_positions(fields, case, name, range(n - k, n), False)
        if n >= 4:
            for i in range(4):
                cut = range(n * i // 4, n * (i + 1) // 4)
                if n - len(cut) >= f["min"]:
                    yield _select_positions(fields, case, name, [j for j in range(n) if j not in cut], False)
    for mode in ("minimum", "rank", "rank_positive"):
        yield _values(fields, case, mode)

def _legal_stream(manifest, case, body_options, whole_options=None):
    """Strictly smaller candidates that the declared validator accepts, without repeats."""
    from .v4_contracts import GrammarPlan, complexity as measure
    if type(manifest) is GrammarPlan or type(manifest) is not dict or manifest.get("schema_version") != 2:
        return
    original = measure(manifest, case)
    seen = set()
    def legal(d):
        if d is None:
            return None
        try:
            if measure(manifest, d) >= original:
                return None
            key = digest(d)
            if key in seen:
                return None
            serialize(manifest, d)
            if "constraints" in manifest:
                validate_case(manifest, d)
            seen.add(key)
            return d
        except (ValueError, TypeError, KeyError, IndexError, AttributeError):
            return None
    if "repeat" not in manifest:
        options = body_options(manifest["fields"], case)
    else:
        def options():
            t, cases = case["t"], case["cases"]
            if whole_options is not None:
                yield from whole_options(manifest, case)
            body = {k: v for k, v in manifest.items() if k != "repeat"}
            if cases:
                i = max(range(t), key=lambda j: measure(body, cases[j]))
                for x in body_options(body["fields"], cases[i]):
                    if x is not None:
                        yield {"t": t, "cases": cases[:i] + [x] + cases[i + 1:]}
        options = options()
    for d in options:
        d = legal(d)
        if d is not None:
            yield d

def _case_halves(manifest, case):
    t, cases, low = case["t"], case["cases"], manifest["repeat"]["min"]
    parts = [cases[:t // 2], cases[t // 2:]]
    if t >= 4:
        parts += [cases[:t * i // 4] + cases[t * (i + 1) // 4:] for i in range(4)]
    for part in parts:
        if low <= len(part) < t:
            yield {"t": len(part), "cases": part}

def coarse_candidates(manifest, case):
    """Strictly smaller legal candidates, largest steps first, for a large witness."""
    yield from _legal_stream(manifest, case, _coarse_body, _case_halves)

def vertex_compactions(manifest, case):
    """For any witness size: unnamed vertices dropped (one probe that often removes many)."""
    yield from _legal_stream(manifest, case, _vertex_cuts)

def small_cases(manifest, seed, count=3, size=6):
    """A few legal small inputs from the package's own generator: its minimum, then seeded
    inputs whose size fields are pinned to `size` (clamped to their bounds)."""
    import random
    from .v4_contracts import GrammarPlan
    from .v4_test_plan import construct
    rng = random.Random(seed)
    out = []
    try:
        out.append(construct(manifest, rng.getrandbits(32), "minimum"))
    except (ValueError, TypeError, KeyError, IndexError, AttributeError):
        pass
    if type(manifest) is GrammarPlan or manifest.get("schema_version") != 2:
        return out
    from .v4_domain_runtime import DomainRuntime, construct as build
    fields = manifest["fields"]
    names = {f.get(k) for f in fields for k in ("length_from", "count_from", "vertices_from", "rows_from", "cols_from")}
    sizes = [f for f in fields if f["name"] in names and f["kind"] == "int"]
    runtime = DomainRuntime(manifest)
    for _ in range(count - 1):
        case_seed = rng.getrandbits(32)
        for s in (size, 3, 1):
            pins = {f["name"]: min(f["max"], max(f["min"], s)) for f in sizes}
            try:
                c = build(runtime, random.Random(case_seed), "varied", scalar_overrides=pins)
            except (ValueError, TypeError, KeyError, IndexError, AttributeError):
                continue
            if "repeat" in manifest:
                t = min(c["t"], max(manifest["repeat"]["min"], 2))
                c = {"t": t, "cases": c["cases"][:t]}
            out.append(c)
            break
    return out[:count]
