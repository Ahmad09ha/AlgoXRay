import pytest

from algoxray.v4_contracts import validate_manifest, validate_case, parse_stdin, serialize, generate
from algoxray.v4_test_plan import construct, LEVELS

SIZE = [{"name": "n", "kind": "int", "min": 1, "max": 7}, {"name": "m", "kind": "int", "min": 0, "max": 12}]
CONNECTABLE = [{"ge": [{"ref": "m"}, {"sub": [{"ref": "n"}, 1]}]},
               {"le": [{"ref": "m"}, {"div": [{"mul": [{"ref": "n"}, {"sub": [{"ref": "n"}, 1]}]}, 2]}]}]


def manifest(fields, lines, constraints=None):
    m = {"schema_version": 2, "id": "graph_test", "title": "Graph", "statement": "Graph test.", "fields": fields, "lines": lines, "output": "tokens"}
    if constraints:
        m["constraints"] = constraints
    return validate_manifest(m)


def tree():
    return manifest([{"name": "n", "kind": "int", "min": 1, "max": 9},
                     {"name": "e", "kind": "edges", "min": 1, "max": 9, "vertices_from": "n", "tree": True}], [["n"], ["e"]])


def connected_weighted():
    return manifest(SIZE + [{"name": "e", "kind": "edges", "min": 1, "max": 7, "vertices_from": "n", "count_from": "m",
                             "simple": True, "connected": True, "weights": {"min": 1, "max": 10**9}}], [["n", "m"], ["e"]], CONNECTABLE)


def dag():
    return manifest(SIZE + [{"name": "e", "kind": "edges", "min": 1, "max": 7, "vertices_from": "n", "count_from": "m",
                             "directed": True, "simple": True, "acyclic": True}], [["n", "m"], ["e"]], CONNECTABLE[1:])


def multigraph():
    return manifest(SIZE + [{"name": "e", "kind": "edges", "min": 1, "max": 7, "vertices_from": "n", "count_from": "m"}], [["n", "m"], ["e"]])


# ---- independent legality (written separately from v4_domain_graph) ----
def components(n, edges):
    adj = {v: set() for v in range(1, n + 1)}
    for u, v, *_ in edges:
        adj[u].add(v); adj[v].add(u)
    seen, count = set(), 0
    for s in adj:
        if s in seen:
            continue
        count += 1; stack = [s]
        while stack:
            x = stack.pop()
            if x not in seen:
                seen.add(x); stack.extend(adj[x] - seen)
    return count


def has_cycle_directed(n, edges):
    adj = {v: [] for v in range(1, n + 1)}
    for u, v, *_ in edges:
        adj[u].append(v)
    color = {v: 0 for v in adj}
    def dfs(x):
        color[x] = 1
        for y in adj[x]:
            if color[y] == 1 or (color[y] == 0 and dfs(y)):
                return True
        color[x] = 2
        return False
    return any(color[v] == 0 and dfs(v) for v in adj)


def simple(edges, directed):
    keys = [(u, v) if directed else tuple(sorted((u, v))) for u, v, *_ in edges]
    return all(u != v for u, v, *_ in edges) and len(set(keys)) == len(keys)


def legal(kind, c):
    n, e = c["n"], c["e"]
    if not all(1 <= u <= n and 1 <= v <= n for u, v, *_ in e):
        return False
    if kind == "tree":
        return len(e) == n - 1 and simple(e, False) and components(n, e) == 1
    if kind == "connected":
        return len(e) == c["m"] and simple(e, False) and components(n, e) == 1 and all(1 <= w <= 10**9 for *_, w in e)
    if kind == "dag":
        return len(e) == c["m"] and simple(e, True) and not has_cycle_directed(n, e)
    return len(e) == c["m"]


@pytest.mark.parametrize("kind,make", [("tree", tree), ("connected", connected_weighted), ("dag", dag), ("multi", multigraph)])
def test_every_generated_graph_is_legal_and_roundtrips(kind, make):
    m = make()
    produced = list(generate(m, 2026, 30)) + [construct(m, seed, level) for seed in range(15) for level in LEVELS]
    for c in produced:
        assert legal(kind, c), c
        assert validate_case(m, c) == c
        assert parse_stdin(m, serialize(m, c)) == c
    assert len({serialize(m, c) for c in produced}) > 15


@pytest.mark.parametrize("variable_count", [False, True])
def test_non_simple_dag_accepts_and_generates_parallel_edges(variable_count):
    fields = [{"name": "n", "kind": "int", "min": 2, "max": 2}]
    if variable_count:
        fields.append({"name": "m", "kind": "int", "min": 2, "max": 2})
    header = [field["name"] for field in fields]
    fields.append({"name": "e", "kind": "edges", "min": 1, "max": 2, "vertices_from": "n",
                   "directed": True, "acyclic": True, "simple": False,
                   **({"count_from": "m"} if variable_count else {"count": 2})})
    m = manifest(fields, [header, ["e"]])
    raw = ("2 2" if variable_count else "2") + "\n1 2\n1 2\n"
    assert parse_stdin(m, raw)["e"] == [[1, 2], [1, 2]]
    for level in LEVELS:
        case = construct(m, 17, level)
        assert case["e"][0] == case["e"][1]
        assert case["e"][0][0] != case["e"][0][1]
        assert parse_stdin(m, serialize(m, case)) == case


def test_boundary_shapes_star_and_path():
    m = tree()
    star = construct(m, 1, "minimum"); path = construct(m, 1, "maximum")
    assert star["n"] == 1 and star["e"] == []
    full = manifest([{"name": "n", "kind": "int", "min": 6, "max": 6},
                     {"name": "e", "kind": "edges", "min": 1, "max": 6, "vertices_from": "n", "tree": True}], [["n"], ["e"]])
    star, path = construct(full, 1, "minimum")["e"], construct(full, 1, "maximum")["e"]
    assert all(1 in edge for edge in star)
    assert sorted(path) == [[i, i + 1] for i in range(1, 6)]


@pytest.mark.parametrize("make,raw", [
    (tree, "3\n1 2\n2 1\n"),                 # repeated edge, not a tree
    (tree, "4\n1 2\n2 3\n1 3\n"),            # cycle, vertex 4 isolated
    (tree, "3\n1 2\n"),                      # too few edges
    (tree, "2\n1 3\n"),                      # endpoint outside 1..n
    (connected_weighted, "3 2\n1 2 5\n1 2 7\n"),      # duplicate
    (connected_weighted, "4 3\n1 2 1\n2 3 1\n1 3 1\n"),  # disconnected
    (connected_weighted, "2 1\n1 2 0\n"),             # weight below range
    (connected_weighted, "2 1\n1 2\n"),               # missing weight
    (dag, "3 3\n1 2\n2 3\n3 1\n"),                    # directed cycle
    (dag, "2 1\n1 1\n"),                              # self-loop
    (multigraph, "2 2\n1 2\n"),                       # wrong edge count
])
def test_illegal_graphs_are_rejected(make, raw):
    with pytest.raises(ValueError):
        parse_stdin(make(), raw)


def test_legal_inputs_parse_including_zero_edges():
    assert parse_stdin(multigraph(), "3 0\n") == {"n": 3, "m": 0, "e": []}
    assert serialize(multigraph(), {"n": 3, "m": 0, "e": []}) == "3 0\n"
    assert parse_stdin(multigraph(), "2 3\n1 1\n1 2\n1 2\n")["e"] == [[1, 1], [1, 2], [1, 2]]
    assert parse_stdin(dag(), "3 2\n3 1\n1 2\n")["e"] == [[3, 1], [1, 2]]
    assert parse_stdin(tree(), "1\n") == {"n": 1, "e": []}


@pytest.mark.parametrize("edge,message", [
    ({"tree": True, "count_from": "m"}, "omit count"),
    ({"count_from": "m", "acyclic": True}, "directed"),
    ({"count_from": "m", "max": 9}, "base..base"),
    ({"count_from": "m", "base": 0}, "base..base"),
    ({"count_from": "m", "simple": "yes"}, "booleans"),
    ({"count_from": "m", "weights": {"min": 5, "max": 1}}, "weights"),
    ({}, "exactly one of count"),
])
def test_admission_rejects_inconsistent_graph_fields(edge, message):
    field = {"name": "e", "kind": "edges", "min": 1, "max": 7, "vertices_from": "n", **edge}
    with pytest.raises(ValueError, match=message):
        manifest(SIZE + [field], [["n", "m"], ["e"]])


def test_edge_list_must_have_its_own_line():
    with pytest.raises(ValueError):
        manifest([{"name": "n", "kind": "int", "min": 1, "max": 5},
                  {"name": "e", "kind": "edges", "min": 1, "max": 5, "vertices_from": "n", "tree": True}], [["n", "e"]])


def test_impossible_requests_fail_explicitly():
    with pytest.raises(ValueError, match="impossible"):
        manifest([{"name": "n", "kind": "int", "min": 2, "max": 2}, {"name": "m", "kind": "int", "min": 3, "max": 3},
                  {"name": "e", "kind": "edges", "min": 1, "max": 2, "vertices_from": "n", "count_from": "m", "simple": True}],
                 [["n", "m"], ["e"]])
    fixed = manifest([{"name": "n", "kind": "int", "min": 2, "max": 2},
                      {"name": "e", "kind": "edges", "min": 1, "max": 2, "vertices_from": "n", "count": 3, "simple": True}], [["n"], ["e"]])
    with pytest.raises(ValueError, match="exceed"):
        construct(fixed, 1, "varied")


@pytest.mark.parametrize("kind,make", [("tree", tree), ("connected", connected_weighted), ("dag", dag), ("multi", multigraph)])
def test_shrinking_stays_legal_and_strictly_smaller(kind, make):
    from algoxray.v4_contracts import smaller
    from algoxray.v4_shrinking import complexity
    m = make(); checked = 0
    for seed in range(6):
        c = construct(m, seed, "maximum" if seed % 2 else "varied")
        for x in smaller(m, c):
            checked += 1
            assert legal(kind, x) and validate_case(m, x) == x
            assert complexity(m, x) < complexity(m, c)
    assert checked > 0


def test_edge_list_graph_diagram_uses_the_witness_size_and_weights():
    from algoxray.v4_catalog_diagrams import validate_diagram, input_diagram
    m = connected_weighted()
    validate_diagram(m, "graph", {"field": "e"})
    with pytest.raises(ValueError, match="base"):
        validate_diagram(m, "graph", {"field": "e", "vertex_base": 0})
    case = parse_stdin(m, "3 3\n1 2 5\n2 3 7\n1 3 9\n")
    package = {"manifest": m, "catalog": {"visualization": "graph", "visual_config": {"field": "e"}}}
    d = input_diagram(package, {"case": case})
    assert d["vertices"] == [1, 2, 3] and d["edges"] == [[1, 2], [2, 3], [1, 3]] and d["weights"] == [5, 7, 9]
    assert d["directed"] is False
    big = construct(manifest([{"name": "n", "kind": "int", "min": 30, "max": 30},
                              {"name": "e", "kind": "edges", "min": 1, "max": 30, "vertices_from": "n", "tree": True}], [["n"], ["e"]]), 1, "varied")
    tree_pkg = {"manifest": manifest([{"name": "n", "kind": "int", "min": 30, "max": 30},
                                      {"name": "e", "kind": "edges", "min": 1, "max": 30, "vertices_from": "n", "tree": True}], [["n"], ["e"]]),
                "catalog": {"visualization": "graph", "visual_config": {"field": "e"}}}
    assert input_diagram(tree_pkg, {"case": big}) == {"kind": "graph", "size": 30, "edge_count": 29, "too_large": True}
