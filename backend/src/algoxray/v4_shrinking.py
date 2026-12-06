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
