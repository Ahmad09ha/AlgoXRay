"""Record blocks as a general V2 input kind (R6).

A field ``{"kind": "records", ...}`` describes ``count`` lines, each holding
the same k integer columns:

  name, kind="records", count_from = earlier int (optional count_offset in
  -3..3 for "n-1 lines"), columns = [{"name", "kind": "int", "min", "max",
  optional "min_from"/"max_from" = earlier int}, ...] (1..16 columns),
  min/max = the smallest column min and the largest column max (derived).

A case holds the rows as lists of k integers (like an edge list). Column
names share the field namespace, so a citation names a column exactly like a
field ("1 <= f_i <= s" cites column f). A column bound by an earlier integer
(min_from/max_from) follows the actual value of that integer, as for lists.
Validation is exact and linear; generation is constructive and never retries.

R7 (optional, all exact and constructive):
  column "sorted"/"descending"/"unique": the column's values over the rows are
    non-decreasing / non-increasing / pairwise distinct (strictly increasing is
    sorted + unique), exactly like the flags of an integer list;
  block "sorted"/"descending"/"unique": whole rows in lexicographic order /
    pairwise distinct rows ("the times h m are given in increasing order");
  block "relations": [{left, right, op[, offset]}] between an earlier and a later
    column of the same row, meaning left + offset op right, op in le lt ge gt eq ne
    ("1 <= l_i <= r_i <= n" is l le r, with r max_from n).
  A column with flags takes no part in row relations, and block flags exclude
  both, so that every combination has a direct construction.
"""
import re
from .v4_domain_codec import MAX_INTEGER

KEYS = {"name", "kind", "min", "max", "count_from", "count_offset", "columns", "sorted", "descending", "unique", "relations"}
# R6: source_max is the statement's bound of a column lowered to follow a capped size (max_from);
# it is never used to admit an input, only to report such a value as above the worker capacity.
COLUMN_KEYS = {"name", "kind", "min", "max", "min_from", "max_from", "source_max", "sorted", "descending", "unique"}
FLAGS = ("sorted", "descending", "unique")
REL_OPS = ("le", "lt", "ge", "gt", "eq", "ne")
MAX_COLUMNS = 16
MAX_ROWS = 150000
_NAME = re.compile(r"[a-z][a-z0-9_]{0,30}\Z")


def _int(x):
    return type(x) is int


def offset_ok(value):
    """A size offset ("n-1 lines", "n+1 integers") is a small nonzero integer."""
    return _int(value) and value != 0 and -3 <= value <= 3


def envelope(columns):
    return min(c["min"] for c in columns), max(c["max"] for c in columns)


def validate_records_field(f, prior, taken=()):
    """`prior`: earlier fields by name; `taken`: every other field name of the manifest."""
    if set(f) - KEYS or not {"name", "kind", "min", "max", "count_from", "columns"} <= set(f):
        raise ValueError("Records need name, kind, min, max, count_from, columns and only known attributes")
    if f["name"] in taken:
        raise ValueError("Invalid field name")
    offset = f.get("count_offset", 0)
    if "count_offset" in f and not offset_ok(offset):
        raise ValueError("count_offset must be a nonzero integer in -3..3")
    count = prior.get(f["count_from"]) if type(f["count_from"]) is str else None
    if not count or count["kind"] != "int" or count["min"] + offset < 0 or count["max"] + offset > MAX_ROWS:
        raise ValueError("count_from must name an earlier integer with 0 <= rows <= 150000")
    cols = f["columns"]
    if type(cols) is not list or not 1 <= len(cols) <= MAX_COLUMNS:
        raise ValueError("Records need 1..16 columns")
    seen = set()
    for c in cols:
        if type(c) is not dict or set(c) - COLUMN_KEYS or not {"name", "kind", "min", "max"} <= set(c) or c["kind"] != "int":
            raise ValueError("Each record column is {name, kind=int, min, max} with optional min_from/max_from")
        if type(c["name"]) is not str or not _NAME.fullmatch(c["name"]) or c["name"] in seen or c["name"] in taken:
            raise ValueError("Record column names must be distinct and differ from every field name")
        if not _int(c["min"]) or not _int(c["max"]) or not -MAX_INTEGER <= c["min"] <= c["max"] <= MAX_INTEGER:
            raise ValueError("Invalid record column bounds")
        for key in ("min_from", "max_from"):
            if key in c:
                p = prior.get(c[key]) if type(c[key]) is str else None
                if not p or p["kind"] != "int":
                    raise ValueError("Column bounds require an earlier integer field")
        if "source_max" in c and (not _int(c["source_max"]) or not c["max"] < c["source_max"] <= MAX_INTEGER
                                  or "declared_max" not in prior.get(c.get("max_from"), {})):
            raise ValueError("A column source_max needs a larger value and max_from a capped integer")
        seen.add(c["name"])
    if (f["min"], f["max"]) != envelope(cols):
        raise ValueError("Records min/max must be the smallest column min and the largest column max")
    validate_order(f)
    return f


def has_order(f):
    """R7: the block declares row/column order, distinctness or row relations."""
    return bool(any(f.get(k) for k in FLAGS) or f.get("relations")
                or any(type(c) is dict and c.get(k) for c in f.get("columns") or () for k in FLAGS))


def validate_order(f):
    """R7 attributes of a record block (see module docstring)."""
    cols = f["columns"]
    for holder in [f] + cols:
        if any(k in holder and type(holder[k]) is not bool for k in FLAGS):
            raise ValueError("Record order and distinctness flags are booleans")
        if holder.get("sorted") and holder.get("descending"):
            raise ValueError("Conflicting ascending and descending order")
    names = [c["name"] for c in cols]
    rels = f.get("relations", [])
    if "relations" in f:
        if type(rels) is not list or not 1 <= len(rels) <= 16:
            raise ValueError("Row relations must be a list of 1..16 entries")
        seen = set()
        for r in rels:
            if (type(r) is not dict or not {"left", "right", "op"} <= set(r) <= {"left", "right", "op", "offset"}
                    or any(type(r[k]) is not str for k in ("left", "right", "op")) or r["op"] not in REL_OPS
                    or ("offset" in r and (not _int(r["offset"]) or r["offset"] == 0 or abs(r["offset"]) > MAX_INTEGER))
                    or r["left"] not in names or r["right"] not in names or names.index(r["left"]) >= names.index(r["right"])):
                raise ValueError("Row relations must compare an earlier and a later column of the same row")
            key = (r["left"], r["right"], r["op"], r.get("offset", 0))
            if key in seen:
                raise ValueError("Duplicate row relation")
            seen.add(key)
    flagged = {c["name"] for c in cols if any(c.get(k) for k in FLAGS)}
    related = {r[x] for r in rels for x in ("left", "right")}
    if any(f.get(k) for k in FLAGS) and (flagged or rels):
        raise ValueError("Row order cannot be combined with column order or row relations")
    if flagged & related:
        raise ValueError("An ordered or distinct column cannot take part in row relations")


def _column_terms(c):
    from .v4_domain_proof import literal, variable
    lower = [literal(c["min"])] + ([variable(c["min_from"])] if "min_from" in c else [])
    upper = [literal(c["max"])] + ([variable(c["max_from"])] if "max_from" in c else [])
    return lower, upper


def prove_order(proof, f):
    """R7: every legal prefix admits the declared rows (PrefixProof of the scalars before the block)."""
    if not has_order(f):
        return
    import copy
    from .v4_domain_proof import variable
    size = variable(f["count_from"], constant=f.get("count_offset", 0))
    for c in f["columns"]:
        if c.get("unique"):
            lower, upper = _column_terms(c)
            if any(proof.upper_bound((1, lo), (1, size), (-1, hi)) > 1 for lo in lower for hi in upper):
                raise ValueError("Distinct column %s: there may be more rows than values" % c["name"])
    if f.get("unique"):
        smallest = 1
        for c in f["columns"]:
            lower, upper = _column_terms(c)
            smallest *= max(0, 1 - max(proof.upper_bound((1, lo), (-1, hi)) for lo in lower for hi in upper))
        if proof.upper_bound((1, size)) > smallest:
            raise ValueError("Distinct rows: there may be more rows than distinct rows")
    if f.get("relations"):
        # Columns of one row are scalars read left to right; a copy keeps them out of the main proof.
        p = copy.deepcopy(proof)
        for c in f["columns"]:
            incoming = ([{"left": c["min_from"], "right": c["name"], "op": "le"}] if "min_from" in c else []) \
                + ([{"left": c["max_from"], "right": c["name"], "op": "ge"}] if "max_from" in c else []) \
                + [r for r in f["relations"] if r["right"] == c["name"]]
            p.scalar({"name": c["name"], "min": c["min"], "max": c["max"]}, incoming)


def _row_interval(lo, hi, row, incoming, index):
    exclude = set()
    for r in incoming:
        x = row[index[r["left"]]] + r.get("offset", 0)
        op = r["op"]
        if op in ("le", "lt", "eq"):
            lo = max(lo, x + (op == "lt"))
        if op in ("ge", "gt", "eq"):
            hi = min(hi, x - (op == "gt"))
        if op == "ne":
            exclude.add(x)
    return lo, hi, exclude


def _holds(op, x, y):
    return {"le": x <= y, "lt": x < y, "ge": x >= y, "gt": x > y, "eq": x == y, "ne": x != y}[op]


def check_order(f, value):
    """R7: exact check of the declared order, distinctness and row relations."""
    for j, c in enumerate(f["columns"]):
        if not any(c.get(k) for k in FLAGS):
            continue
        col = [row[j] for row in value]
        if c.get("sorted") and any(a > b for a, b in zip(col, col[1:])):
            raise ValueError("Record column must be non-decreasing: %s.%s" % (f["name"], c["name"]))
        if c.get("descending") and any(a < b for a, b in zip(col, col[1:])):
            raise ValueError("Record column must be non-increasing: %s.%s" % (f["name"], c["name"]))
        if c.get("unique") and len(set(col)) != len(col):
            raise ValueError("Record column must be distinct: %s.%s" % (f["name"], c["name"]))
    if f.get("sorted") and any(a > b for a, b in zip(value, value[1:])):
        raise ValueError("Record rows must be in non-decreasing order: " + f["name"])
    if f.get("descending") and any(a < b for a, b in zip(value, value[1:])):
        raise ValueError("Record rows must be in non-increasing order: " + f["name"])
    if f.get("unique") and len({tuple(row) for row in value}) != len(value):
        raise ValueError("Record rows must be distinct: " + f["name"])
    if f.get("relations"):
        index = {c["name"]: j for j, c in enumerate(f["columns"])}
        for row in value:
            for r in f["relations"]:
                if not _holds(r["op"], row[index[r["left"]]] + r.get("offset", 0), row[index[r["right"]]]):
                    raise ValueError("Row relation violated: %s.%s %s %s.%s" % (f["name"], r["left"], r["op"], f["name"], r["right"]))
    return value


def build_rows(f, d, level, rng, number, edge_biased):
    """R7: rows satisfying the declared order, distinctness and row relations, constructively."""
    from .v4_domain_runtime import _list_values, avoid
    n, bounds = d.rows, d.columns
    cols = f["columns"]
    if any(f.get(k) for k in FLAGS):
        sizes = [hi - lo + 1 for lo, hi in bounds]
        if f.get("unique"):
            total = 1
            for s in sizes:
                total *= s
            if n > total:
                raise ValueError("More distinct rows than the column bounds allow")
            codes = (list(range(n)) if level == "minimum" else list(range(total - n, total)) if level == "maximum"
                     else rng.sample(range(total), n))
            rows = []
            for code in codes:
                row = []
                for (lo, _), s in zip(reversed(bounds), reversed(sizes)):
                    code, digit = divmod(code, s)
                    row.append(lo + digit)
                rows.append(row[::-1])
        else:
            rows = [[number(lo, hi) for lo, hi in bounds] for _ in range(n)]
        if f.get("sorted"):
            rows.sort()
        elif f.get("descending"):
            rows.sort(reverse=True)
        elif f.get("unique"):
            rng.shuffle(rows)
        return rows
    index = {c["name"]: j for j, c in enumerate(cols)}
    # The runtime may add relations implied for generation (Extent.relations); validation never uses them.
    relations = d.relations if d.relations is not None else f.get("relations", [])
    incoming = [[r for r in relations if r["right"] == c["name"]] for c in cols]
    rows = []
    for _ in range(n):
        row = []
        for j, (lo, hi) in enumerate(bounds):
            lo, hi, exclude = _row_interval(lo, hi, row, incoming[j], index)
            if lo > hi:
                raise ValueError("Row relations leave no value for %s.%s" % (f["name"], cols[j]["name"]))
            value = avoid(number(lo, hi), lo, hi, exclude)
            if value is None:
                raise ValueError("Row relations leave no value for %s.%s" % (f["name"], cols[j]["name"]))
            row.append(value)
        rows.append(row)
    for j, c in enumerate(cols):
        if any(c.get(k) for k in FLAGS):
            values = _list_values(n, bounds[j][0], bounds[j][1], level, rng, c, None, number, edge_biased)
            for row, x in zip(rows, values):
                row[j] = x
    return rows


def max_rows(f, prior):
    return prior[f["count_from"]]["max"] + f.get("count_offset", 0)


def wire_bytes(f, prior):
    """Worst-case serialized bytes, newline included."""
    return max_rows(f, prior) * sum(max(len(str(c["min"])), len(str(c["max"]))) + 1 for c in f["columns"])


def row_count(f, values):
    return values[f["count_from"]] + f.get("count_offset", 0)


def column_bounds(f, values):
    """Resolved (lo, hi) of every column at this prefix of the input."""
    out = []
    for c in f["columns"]:
        lo, hi = c["min"], c["max"]
        if "min_from" in c:
            lo = max(lo, values[c["min_from"]])
        if "max_from" in c:
            hi = min(hi, values[c["max_from"]])
        out.append((lo, hi))
    return tuple(out)


def check_records(f, value, values):
    """Exact legality of concrete rows; raises ValueError naming the first violation."""
    bounds = column_bounds(f, values); k = len(bounds)
    if type(value) is not list or len(value) != row_count(f, values):
        raise ValueError("Wrong number of record rows: " + f["name"])
    for row in value:
        if type(row) is not list or len(row) != k or not all(_int(x) for x in row):
            raise ValueError("Each record row must have %d integers: %s" % (k, f["name"]))
        for x, (lo, hi), c in zip(row, bounds, f["columns"]):
            if not lo <= x <= hi:
                raise ValueError("Record value outside its column bounds: %s.%s" % (f["name"], c["name"]))
    if has_order(f):
        check_order(f, value)
    return value


def column_view(manifest):
    """Columns as list-like pseudo fields, for citation and coverage analysis.

    Each column becomes ``{"name", "kind": "ints", "min", "max"[, "min_from"][, "max_from"]}``:
    a column is the list of its values over all rows. Other fields are kept.
    """
    out = []
    for f in manifest.get("fields", []):
        if type(f) is dict and f.get("kind") == "records" and type(f.get("columns")) is list:
            out.extend({**{k: v for k, v in c.items() if k != "kind"}, "kind": "ints", "column_of": f["name"]}
                       for c in f["columns"] if type(c) is dict)
    return out


def has_records(manifest):
    return any(type(f) is dict and f.get("kind") == "records" for f in manifest.get("fields", []))


def analysis_view(manifest):
    """The manifest with each record block replaced by its columns (pseudo lists, see
    column_view) on the block's line: what citation analysis reads sentence by sentence."""
    columns = {}
    for c in column_view(manifest):
        columns.setdefault(c["column_of"], []).append(c)
    fields = [x for f in manifest["fields"] for x in (columns.get(f.get("name"), []) if f.get("kind") == "records" else [f])]
    lines = [[c["name"] for c in columns[row[0]]] if len(row) == 1 and row[0] in columns else row for row in manifest["lines"]]
    return {**manifest, "fields": fields, "lines": lines}
