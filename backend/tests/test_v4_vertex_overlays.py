"""1.3: per-vertex values observed in the trace, chosen by shape and change, never by name."""
from algoxray.v4_catalog import student_analysis
from algoxray.v4_catalog_diagrams import array_index_observations, vertex_overlays
from algoxray.v4_engine import analyze_package
from algoxray.v4_contracts import parse_stdin

from test_v4_catalog import local_guest
from test_v4_default_graph_drawing import DEFECT, package

BFS = """from collections import deque
n, m = map(int, input().split())
adj = [[] for _ in range(n + 1)]
for _ in range(m):
    u, v = map(int, input().split())
    adj[u].append(v)
    adj[v].append(u)
labels = ["x"] * n
constant = [0] * n
dist = [-1] * (n + 1)
dist[1] = 0
q = deque([1])
while q:
    x = q.popleft()
    for y in adj[x]:
        if dist[y] < 0:
            dist[y] = dist[x] + 1
            q.append(y)
print(max(dist[1:]))
"""

DFS = """n = int(input())
adj = [[] for _ in range(n)]
for _ in range(n - 1):
    u, v = map(int, input().split())
    adj[u - 1].append(v - 1)
    adj[v - 1].append(u - 1)
par = [-1] * n
def walk(u, p, seen):
    seen[u] = True
    par[u] = p
    for w in adj[u]:
        if not seen[w]:
            walk(w, u, seen)
walk(0, -1, [False] * n)
print(sum(par))
"""

DIJKSTRA = """import heapq
n, m = map(int, input().split())
g = [[] for _ in range(n + 1)]
for _ in range(m):
    a, b, w = map(int, input().split())
    g[a].append((b, w))
    g[b].append((a, w))
d = [float('inf')] * (n + 1)
d[1] = 0
h = [(0, 1)]
while h:
    c, x = heapq.heappop(h)
    if c > d[x]:
        continue
    for y, w in g[x]:
        if c + w < d[y]:
            d[y] = c + w
            heapq.heappush(h, (c + w, y))
print(d[n])
"""


def graph(n, base=1):
    return {"kind": "graph", "vertices": list(range(base, base + n)), "edges": [], "directed": False}


def events(source, stdin):
    run = local_guest(source, stdin, trace_limit=2000)
    assert run["status"] == "ok" and run["events"], run.get("detail")
    return run["events"]


def picked(overlays):
    return [(o["function"], o["name"], o["alignment"]) for o in overlays]


def test_bfs_distance_list_indexed_by_vertex_label():
    found = vertex_overlays(graph(4), events(BFS, "4 3\n1 2\n2 3\n1 4\n"))
    assert picked(found) == [("<module>", "dist", "label")]
    assert found[0]["size"] == 5 and found[0]["vertex_base"] == 1 and found[0]["label"] == "observed"
    assert found[0]["observed_changes"] >= 3


def test_choice_does_not_depend_on_variable_names():
    renamed = BFS.replace("dist", "zz").replace("labels", "dist_like").replace("constant", "visited")
    found = vertex_overlays(graph(4), events(renamed, "4 3\n1 2\n2 3\n1 4\n"))
    # The unchanging list called "visited" is not chosen; the changing one is, whatever its name.
    assert picked(found) == [("<module>", "zz", "label")]


def test_recursive_dfs_lists_by_position_in_function_and_module_frames():
    found = vertex_overlays(graph(4), events(DFS, "4\n1 2\n1 3\n3 4\n"))
    # `seen` is a parameter of every recursive frame; the global `par` is seen only from the module frame.
    assert picked(found) == [("walk", "seen", "position"), ("<module>", "par", "position")]
    assert found[0]["observed_changes"] == 4 and found[1]["observed_changes"] == 1
    assert all(o["size"] == 4 for o in found)


def test_dijkstra_keeps_infinite_distances():
    stream = events(DIJKSTRA, "3 2\n1 2 5\n2 3 1\n")
    found = vertex_overlays(graph(3), stream)
    assert picked(found) == [("<module>", "d", "label")]
    assert found[0]["observed_changes"] >= 3


def test_no_overlay_without_a_drawable_graph():
    stream = events(BFS, "4 3\n1 2\n2 3\n1 4\n")
    assert vertex_overlays(None, stream) == []
    assert vertex_overlays({"kind": "graph", "size": 40, "edge_count": 39, "too_large": True}, stream) == []
    assert vertex_overlays({"kind": "array", "values": [1, 2], "size": 2}, stream) == []
    # Lengths other than n and n+1 are not mapped to vertices.
    assert vertex_overlays(graph(7), stream) == []


def test_overlays_reach_the_student_result():
    pkg = package()
    case = parse_stdin(pkg["manifest"], "3 3\n1 2\n2 3\n1 3\n")
    report = student_analysis(pkg, analyze_package(pkg, DEFECT, case=case, reduce_calls=0, run=local_guest,
                                                   generator="catalog"))
    assert report["status"] == "observed_mismatch"
    # The defect's union-find parent list p has n+1 slots and changes on every union.
    assert ("<module>", "p", "label") in picked(report["vertex_overlays"])


def test_array_indices_come_from_the_original_source_and_current_trace_event():
    source = ("values = [4, 9, 16]\nlow = 0\nhigh = -1\nunrelated = 2\n"
              "print(values[low] + values[high])\n")
    stream = events(source, "")
    line = next(item for item in stream if item["line"] == 5 and item["snapshot_timing"] == "before_line")
    assert array_index_observations(source, stream) == {line["event_id"]: [
        {"collection": "values", "variable": "low", "index": 0, "value": 4},
        {"collection": "values", "variable": "high", "index": -1, "value": 16},
    ]}
