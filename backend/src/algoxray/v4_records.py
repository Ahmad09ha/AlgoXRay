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
"""
import re
from .v4_domain_codec import MAX_INTEGER

KEYS = {"name", "kind", "min", "max", "count_from", "count_offset", "columns"}
# R6: source_max is the statement's bound of a column lowered to follow a capped size (max_from);
# it is never used to admit an input, only to report such a value as above the worker capacity.
COLUMN_KEYS = {"name", "kind", "min", "max", "min_from", "max_from", "source_max"}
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
    return f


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
