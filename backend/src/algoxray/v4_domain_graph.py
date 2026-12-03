"""Edge-list graphs and trees as a general V2 input kind (DE-10 / G1).

A field ``{"kind": "edges", ...}`` describes ``count`` lines ``u v [w]``:

  name, kind="edges", vertices_from = earlier int n, base (0 or 1),
  min/max = vertex label range (base .. base+max(n)-1),
  count = fixed int | count_from = earlier int | (tree=true: n-1 edges),
  directed, simple, connected, tree, acyclic (booleans, optional),
  weights = {"min": a, "max": b} (optional third column).

Validation is exact and linear. Generation is constructive (random labelled
trees, spanning tree plus distinct extra pairs, DAGs along a random order) so
guarantees such as "the graph is a tree" never depend on random retries. A
request that cannot be built for the chosen n and count raises
``GraphInfeasible`` (a ValueError) instead of emitting an illegal graph.
"""
from .v4_domain_codec import MAX_INTEGER

FLAGS = ("directed", "simple", "connected", "tree", "acyclic")
KEYS = {"name", "kind", "min", "max", "vertices_from", "base", "count", "count_from", "weights", *FLAGS}
MAX_EDGES = 200000


class GraphInfeasible(ValueError):
    """No graph with these guarantees exists for the chosen size."""


def _int(x):
    return type(x) is int


def validate_edges_field(f, prior):
    if set(f) - KEYS or not {"name", "kind", "min", "max", "vertices_from"} <= set(f):
        raise ValueError("Edges need name, kind, min, max, vertices_from and only known attributes")
    if any(k in f and type(f[k]) is not bool for k in FLAGS):
        raise ValueError("Graph flags must be booleans")
    n = prior.get(f["vertices_from"]) if type(f["vertices_from"]) is str else None
    if not n or n["kind"] != "int" or n["min"] < 1 or n["max"] > MAX_EDGES:
        raise ValueError("vertices_from must name an earlier integer with 1 <= n <= 200000")
    base = f.get("base", 1)
    if base not in (0, 1) or f["min"] != base or f["max"] != base + n["max"] - 1:
        raise ValueError("Edge endpoint range must be base..base+max(n)-1")
    counts = [k for k in ("count", "count_from") if k in f]
    if f.get("tree"):
        if counts or f.get("directed"):
            raise ValueError("A tree is undirected and has exactly n-1 edges; omit count")
    elif len(counts) != 1:
        raise ValueError("Specify exactly one of count or count_from")
    elif "count" in f and (not _int(f["count"]) or not 0 <= f["count"] <= MAX_EDGES):
        raise ValueError("Invalid fixed edge count")
    elif "count_from" in f:
        c = prior.get(f["count_from"]) if type(f["count_from"]) is str else None
        if not c or c["kind"] != "int" or c["min"] < 0 or c["max"] > MAX_EDGES:
            raise ValueError("count_from must name an earlier integer with 0 <= m <= 200000")
    if f.get("acyclic") and not f.get("directed"):
        raise ValueError("acyclic applies to directed graphs; an undirected acyclic connected graph is a tree")
    w = f.get("weights")
    if w is not None and (type(w) is not dict or set(w) != {"min", "max"} or not all(_int(v) for v in w.values())
                          or not -MAX_INTEGER <= w["min"] <= w["max"] <= MAX_INTEGER):
        raise ValueError("weights must be {min,max} integers within the supported integer range")
    return f


def max_count(f, prior):
    if f.get("tree"):
        return prior[f["vertices_from"]]["max"] - 1
    return f["count"] if "count" in f else prior[f["count_from"]]["max"]


def wire_bytes(f, prior):
    width = len(str(f["max"])) + 1
    row = 2 * width + (max(len(str(f["weights"]["min"])), len(str(f["weights"]["max"]))) + 1 if "weights" in f else 0)
    return max_count(f, prior) * row


def edge_count(f, values):
    if f.get("tree"):
        return values[f["vertices_from"]] - 1
    return f["count"] if "count" in f else values[f["count_from"]]


def extent_values(f, extent):
    """The prefix values build_edges needs, recovered from a resolved Extent."""
    values = {f["vertices_from"]: extent.cols}
    if "count_from" in f:
        values[f["count_from"]] = extent.rows
    return values


def capacity(n, directed, simple):
    """Largest number of distinct edges without self-loops."""
    return n * (n - 1) // (1 if directed else 2) if simple else None


def count_interval(f, n):
    """Exact edge-count feasibility interval at this vertex count."""
    if f.get("tree"):
        return n-1,n-1
    lo=n-1 if f.get("connected") else 0
    hi=MAX_EDGES
    if f.get("simple"):
        hi=min(hi,n*(n-1)//(1 if f.get("directed") and not f.get("acyclic") else 2))
    elif f.get("acyclic") and n==1:
        hi=0
    return lo,hi


def vertex_interval(f, lo, hi, min_edges, max_edges):
    """Feasible vertex range for an edge-count interval, without rejection
    sampling or allocating an adjacency structure."""
    if f.get("connected"):
        hi=min(hi,max_edges+1)
    if lo>hi or count_interval(f,hi)[1]<min_edges:
        raise GraphInfeasible("Edge-count requirements exceed the feasible vertex domain")
    left,right=lo,hi
    while left<right:
        mid=(left+right)//2
        if count_interval(f,mid)[1]>=min_edges:right=mid
        else:left=mid+1
    return left,hi


def implied_predicates(f):
    """Size conditions that the declared flags imply (connected: m >= n-1; simple: m <= pairs)."""
    if "count_from" not in f:
        return []
    n, m = {"ref": f["vertices_from"]}, {"ref": f["count_from"]}
    out = []
    if f.get("connected"):
        out.append({"ge": [m, {"sub": [n, 1]}]})
    if f.get("simple"):
        pairs = {"mul": [n, {"sub": [n, 1]}]}
        out.append({"le": [m, pairs if f.get("directed") and not f.get("acyclic") else {"div": [pairs, 2]}]})
    elif f.get("acyclic"):
        out.append({"any": [{"ge": [n, 2]}, {"eq": [m, 0]}]})
    return out


def check_edges(f, value, values):
    """Exact legality of a concrete edge list; raises ValueError naming the first violation."""
    n = values[f["vertices_from"]]; base = f.get("base", 1); lo, hi = base, base + n - 1
    width = 3 if "weights" in f else 2
    if type(value) is not list or len(value) != edge_count(f, values):
        raise ValueError("Wrong number of edges: " + f["name"])
    for row in value:
        if type(row) is not list or len(row) != width or not all(_int(x) for x in row):
            raise ValueError("Each edge must have %d integers: %s" % (width, f["name"]))
        if not (lo <= row[0] <= hi and lo <= row[1] <= hi):
            raise ValueError("Edge endpoint outside vertices: " + f["name"])
        if width == 3 and not f["weights"]["min"] <= row[2] <= f["weights"]["max"]:
            raise ValueError("Edge weight outside its range: " + f["name"])
    directed = f.get("directed", False)
    if f.get("simple") or f.get("tree"):
        seen = set()
        for u, v, *_ in value:
            key = (u, v) if directed else (min(u, v), max(u, v))
            if u == v or key in seen:
                raise ValueError("Graph must be simple (no self-loops or repeated edges): " + f["name"])
            seen.add(key)
    if f.get("connected") or f.get("tree"):
        parent = list(range(n))
        def find(x):
            while parent[x] != x:
                parent[x] = parent[parent[x]]; x = parent[x]
            return x
        parts = n
        for u, v, *_ in value:
            a, b = find(u - base), find(v - base)
            if a != b:
                parent[a] = b; parts -= 1
        if parts != 1:
            raise ValueError("Graph must be connected: " + f["name"])
    if f.get("acyclic"):
        indegree = [0] * n; out = [[] for _ in range(n)]
        for u, v, *_ in value:
            out[u - base].append(v - base); indegree[v - base] += 1
        queue = [i for i in range(n) if indegree[i] == 0]; seen = 0
        while queue:
            x = queue.pop(); seen += 1
            for y in out[x]:
                indegree[y] -= 1
                if indegree[y] == 0:
                    queue.append(y)
        if seen != n:
            raise ValueError("Directed graph must be acyclic: " + f["name"])
    return value


def _pick(lo, hi, level, rng):
    if level == "minimum":
        return lo
    if level == "maximum":
        return hi
    if level == "middle":
        return (lo + hi) // 2
    if level == "near_limits":
        return rng.choice((min(lo + 1, hi), max(hi - 1, lo)))
    return rng.randint(lo, hi)


def build_edges(f, values, level, rng):
    """Construct a legal edge list for the already chosen n (and m)."""
    n = values[f["vertices_from"]]; m = edge_count(f, values); base = f.get("base", 1)
    directed = f.get("directed", False); simple = f.get("simple", False) or f.get("tree", False)
    connected = f.get("connected", False) or f.get("tree", False); acyclic = f.get("acyclic", False)
    if m < 0:
        raise GraphInfeasible("Negative edge count")
    if connected and m < n - 1:
        raise GraphInfeasible("A connected graph on %d vertices needs at least %d edges" % (n, n - 1))
    limit = n * (n - 1) // (2 if (not directed or acyclic) else 1)
    if simple and m > limit:
        raise GraphInfeasible("%d distinct edges exceed the %d possible vertex pairs" % (m, limit))
    if acyclic and n == 1 and m:
        raise GraphInfeasible("An acyclic graph on one vertex cannot contain edges")
    order = list(range(n))
    if level in ("varied", "near_limits", "middle"):
        rng.shuffle(order)
    edges = []; used = set()

    def key(u, v):
        return (u, v) if directed else (min(u, v), max(u, v))

    def add(u, v):
        if not directed and level not in ("minimum", "maximum") and rng.random() < .5:
            u, v = v, u
        edges.append([u, v]); used.add(key(u, v))

    if connected and n > 1:
        # minimum: star (shallow); maximum: path (deepest); otherwise random tree.
        for i in range(1, n):
            if level == "minimum":
                p = 0
            elif level == "maximum":
                p = i - 1
            else:
                p = rng.randrange(i)
            add(order[p], order[i])
    position = {v: i for i, v in enumerate(order)}
    attempts = 0
    while len(edges) < m:
        attempts += 1
        if attempts > 50 * m + 1000:
            raise GraphInfeasible("Could not place the requested distinct edges")
        u, v = rng.randrange(n), rng.randrange(n)
        if acyclic:
            if u == v:
                continue
            if position[u] > position[v]:
                u, v = v, u
        if simple and (u == v or key(u, v) in used):
            if m > limit // 2 and len(edges) < m:
                # Dense request: enumerate the remaining pairs once instead of retrying.
                rest = [(a, b) for a in range(n) for b in range(n) if a != b and (directed or a < b)
                        and (not acyclic or position[a] < position[b]) and key(a, b) not in used]
                rng.shuffle(rest)
                for a, b in rest[:m - len(edges)]:
                    edges.append([a, b]); used.add(key(a, b))
                break
            continue
        edges.append([u, v]); used.add(key(u, v))
    if level in ("varied", "near_limits", "middle"):
        rng.shuffle(edges)
    out = [[u + base, v + base] for u, v in edges]
    if "weights" in f:
        w = f["weights"]
        for row in out:
            row.append(_pick(w["min"], w["max"], level, rng))
    return out
