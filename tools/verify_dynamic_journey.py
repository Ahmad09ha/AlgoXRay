"""Held-out end-to-end journeys for the dynamic-engines branch.

Every problem here is absent from the source recognizers, the 20/40 corpora
and the model instructions. For each one the harness supplies only what an
operator would supply (Codeforces URL, reference solution) plus independent
test data that is never shown to the model: a differently written oracle, a
legality checker, illegal inputs, a deliberately wrong student variant and a
witness. Stages: import -> understand -> grammar checks -> prepare (Docker +
Qwen) -> wrong student (witness, trace, visualization) -> hints -> correct
student -> benchmark. A stage that fails stops that problem and is reported.

The semantic review in this harness is a test-only stand-in after the
independent checks below; it is not owner approval or publication.
"""
import argparse, json, os, sys, threading, time
from collections import Counter, deque
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
# ALGOXRAY_SRC lets the same held-out data run against the unmodified baseline.
sys.path[:0] = [os.environ.get("ALGOXRAY_SRC", str(ROOT / "backend/src"))]
from algoxray.problem_engine_v3 import understand, CompileError
from algoxray.v4_intake import prepare_problem
from algoxray.v4_provider import OllamaProvider
from algoxray.v4_contracts import parse_stdin, serialize, validate_package, generate, smaller
from algoxray.v4_draft_review import resolve_semantic_review
from algoxray.v4_test_plan import construct
from algoxray.v4_preparation import prepare, PreparationLimits, validate_artifact
from algoxray.v4_catalog import student_analysis
from algoxray.v4_engine import analyze_package
from algoxray.v4_observation import benchmark_source
from algoxray.learning_hints import tutor
try:
    from algoxray.learning_repair import isolated_screen, prepared_cases
except ImportError:  # an older frozen source tree under ALGOXRAY_SRC
    def isolated_screen():
        return None

    def prepared_cases(artifact):
        return []
from dynamic_journey_sorting import SORTING_CASES
from dynamic_journey_binary import BINARY_CASES
from dynamic_journey_prefix import PREFIX_CASES
from dynamic_journey_windows import WINDOW_CASES
from dynamic_journey_dp import DP_CASES
from dynamic_journey_heldout import HELDOUT_CASES
from dynamic_journey_heldout2 import HELDOUT2_CASES


def ints(raw):
    return [int(x) for x in raw.split()]


def lines(raw):
    return raw.strip("\n").split("\n")


# ---------------------------------------------------------------- oracles
def o_492B(raw):
    v = ints(raw); n, l = v[0], v[1]; a = sorted(v[2:2 + n])
    gaps = [2 * a[0], 2 * (l - a[-1])] + [y - x for x, y in zip(a, a[1:])]
    return "%.10f" % (max(gaps) / 2)

def o_520A(raw):
    s = raw.split()[1].lower()
    return "YES" if all(chr(97 + i) in s for i in range(26)) else "NO"

def o_1030A(raw):
    return "HARD" if any(x == "1" for x in raw.split()[1:]) else "EASY"

def o_69A(raw):
    v = ints(raw)[1:]
    return "YES" if all(sum(v[i::3]) == 0 for i in range(3)) else "NO"

def o_25A(raw):
    v = ints(raw)[1:]
    even = sum(x % 2 == 0 for x in v[:3]) >= 2
    return str(next(i + 1 for i, x in enumerate(v) if (x % 2 == 0) != even))

def o_381A(raw):
    q = deque(ints(raw)[1:]); score = [0, 0]; turn = 0
    while q:
        score[turn] += q.popleft() if q[0] > q[-1] else q.pop()
        turn = 1 - turn
    return "%d %d" % tuple(score)

def o_486A(raw):
    n = int(raw.split()[0])
    return str(n // 2 if n % 2 == 0 else -(n + 1) // 2)

def o_1335A(raw):
    return "\n".join(str(max(0, n - n // 2 - 1)) for n in ints(raw)[1:])

def o_785A(raw):
    faces = {"Tetrahedron": 4, "Cube": 6, "Octahedron": 8, "Dodecahedron": 12, "Icosahedron": 20}
    return str(sum(faces[x] for x in raw.split()[1:]))

def o_141A(raw):
    a, b, c = lines(raw)[:3]
    return "YES" if Counter(a.strip()) + Counter(b.strip()) == Counter(c.strip()) else "NO"


# ------------------------------------------------------- legality checkers
def l_492B(raw):
    rows = lines(raw); n, l = ints(rows[0]); a = ints(rows[1])
    return len(rows) == 2 and 1 <= n <= 1000 and 1 <= l <= 10**9 and len(a) == n and all(0 <= x <= l for x in a)

def l_520A(raw):
    rows = lines(raw); n = int(rows[0]); s = rows[1].strip()
    return len(rows) == 2 and 1 <= n <= 100 and len(s) == n and s.isascii() and s.isalpha()

def l_1030A(raw):
    rows = lines(raw); n = int(rows[0]); a = rows[1].split()
    return len(rows) == 2 and 1 <= n <= 100 and len(a) == n and all(x in ("0", "1") for x in a)

def l_69A(raw):
    rows = lines(raw); n = int(rows[0])
    return 1 <= n <= 100 and len(rows) == n + 1 and all(len(ints(r)) == 3 and all(-100 <= x <= 100 for x in ints(r)) for r in rows[1:])

def l_25A(raw):
    rows = lines(raw); n = int(rows[0]); a = ints(rows[1])
    even = sum(x % 2 == 0 for x in a)
    return len(rows) == 2 and 3 <= n <= 100 and len(a) == n and all(1 <= x <= 100 for x in a) and (even == 1 or even == n - 1)

def l_381A(raw):
    rows = lines(raw); n = int(rows[0]); a = ints(rows[1])
    return len(rows) == 2 and 1 <= n <= 1000 and len(a) == n and len(set(a)) == n and all(1 <= x <= 1000 for x in a)

def l_486A(raw):
    t = raw.split(); return len(t) == 1 and 1 <= int(t[0]) <= 10**15

def l_1335A(raw):
    rows = lines(raw); t = int(rows[0])
    return 1 <= t <= 10**4 and len(rows) == t + 1 and all(len(r.split()) == 1 and 1 <= int(r) <= 2 * 10**9 for r in rows[1:])

def l_785A(raw):
    rows = lines(raw); n = int(rows[0]); names = {"Tetrahedron", "Cube", "Octahedron", "Dodecahedron", "Icosahedron"}
    return 1 <= n <= 200000 and len(rows) == n + 1 and all(r.strip() in names for r in rows[1:])

def l_141A(raw):
    rows = lines(raw)
    return len(rows) == 3 and all(1 <= len(r.strip()) <= 100 and r.strip().isascii() and r.strip().isalpha() and r.strip().isupper() for r in rows)


# ------------------------------------------- 1.5 held-out graph problems
# Oracles use a different method from the references; checkers state the
# real Codeforces constraints, including those the imported text lost.
def _pairs(rows, n, *, width=2, simple=True, directed=False, ordered=False, wmax=None):
    seen = set()
    for row in rows:
        t = ints(row)
        if len(t) != width:
            return None
        u, v = t[0], t[1]
        if not (1 <= u <= n and 1 <= v <= n) or u == v or (ordered and not u < v):
            return None
        if wmax is not None and not 1 <= t[2] <= wmax:
            return None
        key = (u, v) if directed else (min(u, v), max(u, v))
        if simple and key in seen:
            return None
        seen.add(key)
    return [ints(r) for r in rows]


def _adj(n, edges, directed=False):
    adj = {v: [] for v in range(1, n + 1)}
    for e in edges:
        adj[e[0]].append(e[1])
        if not directed:
            adj[e[1]].append(e[0])
    return adj


def _components(n, edges):
    adj, seen, parts = _adj(n, edges), set(), []
    for s in range(1, n + 1):
        if s in seen:
            continue
        part, queue = [s], deque([s]); seen.add(s)
        while queue:
            for y in adj[queue.popleft()]:
                if y not in seen:
                    seen.add(y); part.append(y); queue.append(y)
        parts.append(part)
    return parts


def _is_tree(n, edges):
    return len(edges) == n - 1 and len(_components(n, edges)) == 1


def _bfs(n, start, neighbours):
    dist = {start: 0}; queue = deque([start])
    while queue:
        x = queue.popleft()
        for y in neighbours(x):
            if y not in dist:
                dist[y] = dist[x] + 1; queue.append(y)
    return dist


def o_445B(raw):
    rows = lines(raw); n, m = ints(rows[0])
    return str(2 ** (n - len(_components(n, [ints(r) for r in rows[1:1 + m]]))))

def l_445B(raw):
    rows = lines(raw); n, m = ints(rows[0])
    return (1 <= n <= 50 and 0 <= m <= n * (n - 1) // 2 and len(rows) == m + 1
            and _pairs(rows[1:], n, ordered=True) is not None)

def o_601A(raw):
    rows = lines(raw); n, m = ints(rows[0])
    rail = {frozenset(ints(r)) for r in rows[1:1 + m]}
    train = _bfs(n, 1, lambda x: [y for y in range(1, n + 1) if frozenset((x, y)) in rail])
    bus = _bfs(n, 1, lambda x: [y for y in range(1, n + 1) if y != x and frozenset((x, y)) not in rail])
    return str(max(train[n], bus[n])) if n in train and n in bus else "-1"

def l_601A(raw):
    rows = lines(raw); n, m = ints(rows[0])
    return 2 <= n <= 400 and 0 <= m <= n * (n - 1) // 2 and len(rows) == m + 1 and _pairs(rows[1:], n) is not None

def o_580C(raw):
    rows = lines(raw); n, m = ints(rows[0]); cat = [0] + ints(rows[1])
    adj = _adj(n, [ints(r) for r in rows[2:]])
    run = {1: cat[1]}; order = [1]; parent = {1: 0}; good = 0
    for v in order:  # breadth-first over the tree, carrying the current run of cats
        children = [w for w in adj[v] if w != parent[v]]
        if run[v] <= m and not children:
            good += 1
        for w in children:
            parent[w] = v; run[w] = run[v] + 1 if cat[w] else 0
            if run[v] <= m:
                order.append(w)
    return str(good)

def l_580C(raw):
    rows = lines(raw); n, m = ints(rows[0]); a = ints(rows[1])
    edges = _pairs(rows[2:], n)
    return (2 <= n <= 10**5 and 1 <= m <= n and len(a) == n and set(a) <= {0, 1} and len(rows) == n + 1
            and edges is not None and _is_tree(n, edges))

def o_690C2(raw):
    rows = lines(raw); n, m = ints(rows[0]); adj = _adj(n, [ints(r) for r in rows[1:1 + m]])
    # Longest path through each vertex from the two tallest child heights (post-order).
    order, parent = [1], {1: 0}
    for v in order:
        for w in adj[v]:
            if w != parent[v]:
                parent[w] = v; order.append(w)
    height, best = {}, 0
    for v in reversed(order):
        tops = sorted((height[w] + 1 for w in adj[v] if w != parent[v]), reverse=True)[:2]
        height[v] = tops[0] if tops else 0
        best = max(best, sum(tops))
    return str(best)

def l_690C2(raw):
    rows = lines(raw); n, m = ints(rows[0]); edges = _pairs(rows[1:], n)
    return 1 <= n <= 10**5 and 1 <= m <= 10**5 and len(rows) == m + 1 and edges is not None and _is_tree(n, edges)

def o_862B(raw):
    rows = lines(raw); n = ints(rows[0])[0]
    depth = _bfs(n, 1, lambda x, adj=_adj(n, [ints(r) for r in rows[1:]]): adj[x])
    even = sum(1 for d in depth.values() if d % 2 == 0)
    return str(even * (n - even) - (n - 1))

def l_862B(raw):
    rows = lines(raw); n = ints(rows[0])[0]; edges = _pairs(rows[1:], n)
    return 1 <= n <= 10**5 and len(rows) == n and edges is not None and _is_tree(n, edges)

def o_825E(raw):
    import heapq
    rows = lines(raw); n, m = ints(rows[0]); edges = [ints(r) for r in rows[1:1 + m]]
    preds = {v: [] for v in range(1, n + 1)}; remaining = Counter()
    for v, u in edges:
        preds[u].append(v); remaining[v] += 1
    # Give the largest free label to the largest vertex with no unlabelled successor.
    ready = [(-v, v) for v in range(1, n + 1) if remaining[v] == 0]; heapq.heapify(ready)
    label = {}
    for value in range(n, 0, -1):
        _, v = heapq.heappop(ready); label[v] = value
        for p in preds[v]:
            remaining[p] -= 1
            if remaining[p] == 0:
                heapq.heappush(ready, (-p, p))
    return " ".join(str(label[v]) for v in range(1, n + 1))

def l_825E(raw):
    rows = lines(raw); n, m = ints(rows[0]); edges = _pairs(rows[1:], n, directed=True)
    if not (2 <= n <= 10**5 and 1 <= m <= 10**5 and len(rows) == m + 1 and edges is not None):
        return False
    indegree = Counter(u for _, u in edges); adj = _adj(n, edges, directed=True)
    queue = deque(v for v in range(1, n + 1) if indegree[v] == 0); seen = 0
    while queue:
        seen += 1
        for y in adj[queue.popleft()]:
            indegree[y] -= 1
            if indegree[y] == 0:
                queue.append(y)
    return seen == n

def o_938D(raw):
    import heapq
    rows = lines(raw); n, m = ints(rows[0]); a = ints(rows[m + 1])
    adj = {v: [] for v in range(1, n + 1)}
    for v, u, w in (ints(r) for r in rows[1:1 + m]):
        adj[v].append((u, w)); adj[u].append((v, w))
    # Every city starts at its own concert price; a round trip costs twice the edge.
    best = {v: a[v - 1] for v in adj}; heap = [(c, v) for v, c in best.items()]; heapq.heapify(heap)
    while heap:
        c, v = heapq.heappop(heap)
        if c != best[v]:
            continue
        for u, w in adj[v]:
            if c + 2 * w < best[u]:
                best[u] = c + 2 * w; heapq.heappush(heap, (best[u], u))
    return " ".join(str(best[v]) for v in range(1, n + 1))

def l_938D(raw):
    rows = lines(raw); n, m = ints(rows[0])
    if not (2 <= n <= 2 * 10**5 and 1 <= m <= 2 * 10**5 and len(rows) == m + 2):
        return False
    a = ints(rows[m + 1])
    return (_pairs(rows[1:m + 1], n, width=3, wmax=10**12) is not None and len(a) == n and all(1 <= x <= 10**12 for x in a))

def o_977E(raw):
    rows = lines(raw); n, m = ints(rows[0]); edges = [ints(r) for r in rows[1:1 + m]]
    degree = Counter(v for e in edges for v in e)
    return str(sum(1 for part in _components(n, edges) if len(part) >= 3 and all(degree[v] == 2 for v in part)))

def l_977E(raw):
    rows = lines(raw); n, m = ints(rows[0])
    return 1 <= n <= 2 * 10**5 and 0 <= m <= 2 * 10**5 and len(rows) == m + 1 and _pairs(rows[1:], n) is not None


GRAPH_CASES = {
    "445B": dict(url="https://codeforces.com/problemset/problem/445/B", oracle=o_445B, legal=l_445B, family="components",
        reference="n,m=map(int,input().split())\np=list(range(n+1))\ndef f(x):\n    while p[x]!=x:\n        p[x]=p[p[x]]\n        x=p[x]\n    return x\nc=n\nfor _ in range(m):\n    a,b=map(int,input().split())\n    a=f(a);b=f(b)\n    if a!=b:\n        p[a]=b\n        c-=1\nprint(2**(n-c))\n",
        bug=("    a=f(a);b=f(b)\n", ""), witness="3 3\n1 2\n1 3\n2 3\n",
        invalid=["3 1\n2 1", "2 2\n1 2\n1 2", "51 0", "2 1\n1 1"]),
    "601A": dict(url="https://codeforces.com/problemset/problem/601/A", oracle=o_601A, legal=l_601A, family="bfs_distance",
        reference="from collections import deque\nn,m=map(int,input().split())\ng=[[False]*(n+1) for _ in range(n+1)]\nfor _ in range(m):\n    u,v=map(int,input().split())\n    g[u][v]=g[v][u]=True\nrail=not g[1][n]\ndist=[-1]*(n+1)\ndist[1]=0\nq=deque([1])\nwhile q:\n    x=q.popleft()\n    for y in range(1,n+1):\n        if y!=x and g[x][y]==rail and dist[y]<0:\n            dist[y]=dist[x]+1\n            q.append(y)\nprint(dist[n])\n",
        bug=("rail=not g[1][n]", "rail=g[1][n]"), witness="4 2\n1 3\n3 4\n",
        invalid=["1 0", "3 1\n1 1", "3 2\n1 2\n2 1", "401 0"]),
    "580C": dict(url="https://codeforces.com/problemset/problem/580/C", oracle=o_580C, legal=l_580C, family="tree_dfs",
        reference="n,m=map(int,input().split())\na=[0]+list(map(int,input().split()))\nadj=[[] for _ in range(n+1)]\nfor _ in range(n-1):\n    x,y=map(int,input().split())\n    adj[x].append(y)\n    adj[y].append(x)\nans=0\nstack=[(1,0,a[1])]\nwhile stack:\n    v,p,c=stack.pop()\n    if c>m:\n        continue\n    leaf=True\n    for w in adj[v]:\n        if w!=p:\n            leaf=False\n            stack.append((w,v,c+1 if a[w] else 0))\n    if leaf:\n        ans+=1\nprint(ans)\n",
        bug=("c+1 if a[w] else 0", "c+a[w]"), witness="3 1\n1 0 1\n1 2\n2 3\n",
        invalid=["1 1\n0", "3 1\n1 0 2\n1 2\n2 3", "3 1\n1 0 1\n1 2\n1 2", "3 4\n0 0 0\n1 2\n2 3"]),
    "690C2": dict(url="https://codeforces.com/problemset/problem/690/C2", oracle=o_690C2, legal=l_690C2, family="tree_diameter",
        reference="from collections import deque\nn,m=map(int,input().split())\nadj=[[] for _ in range(n+1)]\nfor _ in range(m):\n    a,b=map(int,input().split())\n    adj[a].append(b)\n    adj[b].append(a)\ndef far(s):\n    d=[-1]*(n+1)\n    d[s]=0\n    q=deque([s])\n    while q:\n        x=q.popleft()\n        for y in adj[x]:\n            if d[y]<0:\n                d[y]=d[x]+1\n                q.append(y)\n    best=max(range(1,n+1),key=lambda v:d[v])\n    return best,d[best]\nu,first=far(1)\nprint(far(u)[1])\n",
        bug=("print(far(u)[1])", "print(first)"), witness="3 2\n1 2\n1 3\n",
        invalid=["3 3\n1 2\n2 3\n1 3", "3 1\n1 2", "2 1\n1 1"]),
    "862B": dict(url="https://codeforces.com/problemset/problem/862/B", oracle=o_862B, legal=l_862B, family="bipartite",
        reference="n=int(input())\nadj=[[] for _ in range(n+1)]\nfor _ in range(n-1):\n    u,v=map(int,input().split())\n    adj[u].append(v)\n    adj[v].append(u)\ncolor=[-1]*(n+1)\ncolor[1]=0\nstack=[1]\nwhile stack:\n    x=stack.pop()\n    for y in adj[x]:\n        if color[y]<0:\n            color[y]=1-color[x]\n            stack.append(y)\na=color.count(0)\nb=n-a\nprint(a*b-(n-1))\n",
        bug=("color[y]=1-color[x]", "color[y]=1"), witness="4\n1 2\n2 3\n3 4\n",
        invalid=["0", "3\n1 2\n1 2", "2\n1 1"]),
    "825E": dict(url="https://codeforces.com/problemset/problem/825/E", oracle=o_825E, legal=l_825E, family="dag_topological",
        reference="import heapq\nn,m=map(int,input().split())\nradj=[[] for _ in range(n+1)]\nout=[0]*(n+1)\nfor _ in range(m):\n    v,u=map(int,input().split())\n    radj[u].append(v)\n    out[v]+=1\nsign=-1\nh=[sign*v for v in range(1,n+1) if out[v]==0]\nheapq.heapify(h)\nlabel=[0]*(n+1)\nk=n\nwhile h:\n    v=sign*heapq.heappop(h)\n    label[v]=k\n    k-=1\n    for w in radj[v]:\n        out[w]-=1\n        if out[w]==0:\n            heapq.heappush(h,sign*w)\nprint(*label[1:])\n",
        bug=("sign=-1", "sign=1"), witness="3 1\n2 1\n",
        invalid=["2 1\n1 1", "2 2\n1 2\n2 1", "3 2\n1 2\n1 2", "2 0"]),
    "938D": dict(url="https://codeforces.com/problemset/problem/938/D", oracle=o_938D, legal=l_938D, family="dijkstra",
        reference="import heapq\nn,m=map(int,input().split())\ng=[[] for _ in range(n+1)]\nfor _ in range(m):\n    v,u,w=map(int,input().split())\n    g[v].append((u,2*w))\n    g[u].append((v,2*w))\na=list(map(int,input().split()))\nfor i in range(1,n+1):\n    g[0].append((i,a[i-1]))\nd=[None]*(n+1)\nh=[(0,0)]\nwhile h:\n    c,x=heapq.heappop(h)\n    if d[x] is not None:\n        continue\n    d[x]=c\n    for y,w in g[x]:\n        if d[y] is None:\n            heapq.heappush(h,(c+w,y))\nprint(*d[1:])\n",
        bug=("(u,2*w)", "(u,w)"), witness="2 1\n1 2 1\n1 10\n",
        invalid=["2 1\n1 1 5\n1 1", "2 1\n1 2 0\n1 1", "2 2\n1 2 1\n2 1 1\n1 1", "2 1\n1 2 1\n1"]),
    "977E": dict(url="https://codeforces.com/problemset/problem/977/E", oracle=o_977E, legal=l_977E, family="cycle_detection",
        reference="n,m=map(int,input().split())\np=list(range(n+1))\ndeg=[0]*(n+1)\ndef f(x):\n    while p[x]!=x:\n        p[x]=p[p[x]]\n        x=p[x]\n    return x\nfor _ in range(m):\n    v,u=map(int,input().split())\n    deg[v]+=1\n    deg[u]+=1\n    p[f(v)]=f(u)\nbad=set()\nfor v in range(1,n+1):\n    if deg[v]!=2:\n        bad.add(f(v))\nprint(sum(1 for v in range(1,n+1) if f(v)==v and v not in bad))\n",
        bug=("if deg[v]!=2:", "if deg[v]<2:"), witness="4 6\n1 2\n1 3\n1 4\n2 3\n2 4\n3 4\n",
        invalid=["2 1\n1 1", "2 2\n1 2\n2 1", "0 0", "3 1\n1 4"]),
}


# ----------------------------------------------------- operator-side data
CASES = {
    "492B": dict(url="https://codeforces.com/problemset/problem/492/B", oracle=o_492B, legal=l_492B, float=True,
        reference="n,l=map(int,input().split())\na=sorted(map(int,input().split()))\nd=max(a[0],l-a[-1])*2\nfor i in range(1,n):\n    d=max(d,a[i]-a[i-1])\nprint('%.10f'%(d/2))\n",
        bug=("d=max(a[0],l-a[-1])*2", "d=max(a[0],l-a[-1])"), witness="1 10\n3\n",
        invalid=["1 10\n11", "0 10\n", "2 10\n1", "1 0\n0"]),
    "520A": dict(url="https://codeforces.com/problemset/problem/520/A", oracle=o_520A, legal=l_520A,
        reference="n=int(input())\ns=input().strip().lower()\nprint('YES' if len(set(s))==26 else 'NO')\n",
        bug=("s=input().strip().lower()", "s=input().strip()"), witness="26\nAbcdefghijklmnopqrstuvwxya\n",
        invalid=["3\nab", "2\na1", "101\n" + "a" * 101]),
    "1030A": dict(url="https://codeforces.com/problemset/problem/1030/A", oracle=o_1030A, legal=l_1030A,
        reference="n=int(input())\na=input().split()\nprint('HARD' if '1' in a else 'EASY')\n",
        bug=("'1' in a", "a[0]=='1'"), witness="2\n0 1\n", invalid=["2\n0 2", "0\n", "2\n1"]),
    "69A": dict(url="https://codeforces.com/problemset/problem/69/A", oracle=o_69A, legal=l_69A,
        reference="n=int(input())\ns=[0,0,0]\nfor _ in range(n):\n    x=list(map(int,input().split()))\n    for i in range(3):\n        s[i]+=x[i]\nprint('YES' if s==[0,0,0] else 'NO')\n",
        bug=("for i in range(3):", "for i in range(2):"), witness="1\n0 0 1\n", invalid=["1\n0 0", "1\n101 0 0", "0\n"]),
    "25A": dict(url="https://codeforces.com/problemset/problem/25/A", oracle=o_25A, legal=l_25A,
        reference="n=int(input())\na=list(map(int,input().split()))\ne=[i for i,x in enumerate(a) if x%2==0]\no=[i for i,x in enumerate(a) if x%2]\nprint((e if len(e)==1 else o)[0]+1)\n",
        bug=("[0]+1)", "[0])"), witness="3\n2 4 7\n", invalid=["3\n2 4 6", "3\n1 3 5", "2\n1 2", "4\n2 4 3 5"]),
    "381A": dict(url="https://codeforces.com/problemset/problem/381/A", oracle=o_381A, legal=l_381A,
        reference="n=int(input())\na=list(map(int,input().split()))\ni,j=0,n-1\ns=[0,0]\nt=0\nwhile i<=j:\n    if a[i]>a[j]:\n        s[t]+=a[i];i+=1\n    else:\n        s[t]+=a[j];j-=1\n    t^=1\nprint(s[0],s[1])\n",
        bug=("if a[i]>a[j]:", "if a[i]<a[j]:"), witness="2\n1 2\n", invalid=["2\n1 1", "1\n0", "1\n1001"]),
    "486A": dict(url="https://codeforces.com/problemset/problem/486/A", oracle=o_486A, legal=l_486A,
        reference="n=int(input())\nprint(n//2 if n%2==0 else n//2-n)\n",
        bug=("n//2-n", "-(n//2)"), witness="5\n", invalid=["0", "1000000000000001"]),
    "1335A": dict(url="https://codeforces.com/problemset/problem/1335/A", oracle=o_1335A, legal=l_1335A,
        reference="for _ in range(int(input())):\n    n=int(input())\n    print((n-1)//2)\n",
        bug=("(n-1)//2", "n//2-1"), witness="1\n7\n", invalid=["0\n", "1\n0", "1\n2000000001"]),
    "785A": dict(url="https://codeforces.com/problemset/problem/785/A", oracle=o_785A, legal=l_785A,
        reference="f={'Tetrahedron':4,'Cube':6,'Octahedron':8,'Dodecahedron':12,'Icosahedron':20}\nn=int(input())\nprint(sum(f[input().strip()] for _ in range(n)))\n",
        bug=("'Icosahedron':20", "'Icosahedron':12"), witness="1\nIcosahedron\n", invalid=["1\nSphere", "0\n"]),
    "141A": dict(url="https://codeforces.com/problemset/problem/141/A", oracle=o_141A, legal=l_141A,
        reference="a=input().strip()\nb=input().strip()\nc=input().strip()\nprint('YES' if sorted(a+b)==sorted(c) else 'NO')\n",
        bug=("sorted(a+b)==sorted(c)", "sorted(a)+sorted(b)==sorted(c)"), witness="B\nA\nAB\n",
        invalid=["a\nB\nAB", "A1\nB\nA1B", "A\nB"]),
}


def same(spec, got, want):
    """Token comparison; Codeforces accepts trailing spaces after the last number."""
    a, b = got.split(), want.split()
    if not spec.get("float"):
        return a == b
    return len(a) == len(b) and all(abs(float(x) - float(y)) <= 1e-6 * max(1.0, abs(float(y))) for x, y in zip(a, b))


SETS = {"de05": CASES, "graph": GRAPH_CASES, "sorting": SORTING_CASES, "binary": BINARY_CASES,
        "prefix": PREFIX_CASES, "windows": WINDOW_CASES, "dp": DP_CASES,
        "heldout": HELDOUT_CASES, "heldout2": HELDOUT2_CASES}
ALL_CASES = {pid: spec for cases in SETS.values() for pid, spec in cases.items()}


MODEL_LOCK = threading.Lock()


class SerialModel:
    """A serialised model; cloud models only with the owner's explicit consent flag.

    `model` serves every stage unless `understanding_model` is set: then only
    understanding (statement and samples) goes to that model, and preparation
    and hints (which see reference and student code) stay on `model`."""
    model = "qwen2.5-coder:7b"
    consent = False
    min_interval = 0.0
    understanding_model = None
    understanding_interval = 0.0
    _last = 0.0

    def __init__(self, model=None, consent=None, min_interval=None):
        self.calls = []
        self.name = model or self.model
        self.min_interval = self.min_interval if min_interval is None else min_interval
        from algoxray.v4_gemini import provider_for
        self.provider = provider_for(self.name, cloud_consent=self.consent if consent is None else consent)
        # The engine reads call_seconds; pacing happens inside a call, so it is added.
        if hasattr(self.provider, "call_seconds"):
            self.call_seconds = self.provider.call_seconds + self.min_interval

    def propose(self, task, data, schema):
        with MODEL_LOCK:
            # Pace calls for provider rate limits (e.g. tokens per minute on free tiers).
            wait = SerialModel._last + self.min_interval - time.monotonic()
            if wait > 0:
                time.sleep(wait)
            started = time.monotonic()
            try:
                result = self.provider.propose(task, data, schema)
            except Exception as exc:
                SerialModel._last = time.monotonic()
                self.calls.append({"task": task, "feedback": data.get("repair_feedback") if type(data) is dict else None,
                                   "error": str(exc)[:300], "seconds": round(time.monotonic() - started, 1)})
                raise
            SerialModel._last = time.monotonic()
            self.calls.append({"task": task, "feedback": data.get("repair_feedback") if type(data) is dict else None,
                               "response": json.dumps(result, ensure_ascii=False)[:2500], "seconds": round(time.monotonic() - started, 1)})
            return result


WRITE_LOCK = threading.Lock()


def save(out, pid, row):
    with WRITE_LOCK:
        (out / (pid + ".json")).write_text(json.dumps(row, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
        print(pid, row.get("stage"), row.get("status"), str(row.get("error", ""))[:200].encode("ascii", "backslashreplace").decode(), flush=True)


def correct_solution_status(status):
    """Journey status after checking the trusted reference as a student; None when it passed.

    Only a witness against the correct solution (observed_mismatch) is a false
    accusation. Anything else that is not "no witness found" (inconclusive:
    a budget ran out or a run did not finish; unstable; oracle_unavailable;
    cancelled) accuses nothing and is reported as correct_<status>: still a
    failed journey, but not a false accusation.
    """
    if status == "no_witness_found":
        return None
    if status == "observed_mismatch":
        return "false_accusation"
    return "correct_" + str(status)


def correct_check_summary(result):
    """What ended the correct solution's check, so an inconclusive result can be told apart."""
    report = result.get("run_report") or {}
    summary = {"status": result["status"], "stop_reason": result.get("stop_reason") or report.get("stop_reason"),
               "inconclusive_student_outcomes": result.get("inconclusive_student_outcomes") or {},
               "physical_executions": report.get("physical_executions"), "elapsed_ms": report.get("elapsed_ms")}
    search = result.get("search") or {}
    if "prepared_planned" in search:
        summary.update(prepared_planned=search["prepared_planned"], prepared_executed=search.get("unique_executed"))
    return summary


def source(pid, cache):
    path = cache / (pid + ".json")
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    d = prepare_problem("codeforces", url=ALL_CASES[pid]["url"])
    cache.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(d, ensure_ascii=False, indent=2), encoding="utf-8")
    return d


def run_case(pid, out, cache, image, stop_after):
    spec = ALL_CASES[pid]; start = time.monotonic()
    r = {"id": pid, "url": spec["url"], "stage": "import", "status": "running", **({"family": spec["family"]} if "family" in spec else {})}
    model = SerialModel()
    reader = (SerialModel(SerialModel.understanding_model, True, SerialModel.understanding_interval)
              if SerialModel.understanding_model else model)
    r["understanding_model"] = reader.name

    def step(name, **kw):
        r.update(stage=name, **kw); save(out, pid, r)

    try:
        d = source(pid, cache)
        intake = d["intake"]
        for x in d["samples"]:
            assert same(spec, spec["oracle"](x["stdin"]), x["stdout"]), ("Independent oracle disagrees with a published sample", x)
            assert spec["legal"](x["stdin"]), ("Legality checker rejects a published sample", x)
        assert spec["legal"](spec["witness"]) and not any(_safe_legal(spec, raw) for raw in spec["invalid"])
        step("authoring", samples=len(d["samples"]))
        try:
            draft = understand(d["statement"], intake, reader, attempts=3, wall_seconds=170)
        except CompileError as exc:
            r.update(status="authoring_failed", error=exc.code + ": " + str(exc)); return r
        m = draft["manifest"]
        r["draft"] = {"status": draft["compiler"]["status"], "blockers": draft["compiler"]["blockers"],
                      "history": draft["compiler"]["history"], "manifest": m}
        if draft["compiler"]["status"] != "draft_validated":
            r.update(status="draft_needs_review", error=str(draft["compiler"]["blockers"])[:300]); return r
        # Independent checks of the drafted domain, not merely sample agreement.
        produced = [serialize(m, c) for c in generate(m, 2026, 12)]
        produced += [serialize(m, construct(m, 17, lv)) for lv in ("minimum", "maximum", "near_limits", "middle", "varied")]
        witness_case = parse_stdin(m, spec["witness"])
        produced += [serialize(m, c) for c in smaller(m, witness_case)]
        bad = [x for x in produced if not _safe_legal(spec, x)]
        accepted = []
        for raw in spec["invalid"]:
            try:
                parse_stdin(m, raw)
            except ValueError:
                continue
            accepted.append(raw)
        r["grammar"] = {"generated": len(produced), "illegal_generated": len(bad), "illegal_examples": [x[:120] for x in bad[:3]],
                        "invalid_probes": len(spec["invalid"]), "invalid_accepted": accepted}
        if bad or accepted:
            r.update(stage="grammar", status="wrong_domain", error="Draft domain differs from the independent legality checker"); return r
        controls = []; seen = set()
        for raw, expected, origin in [(spec["witness"], spec["oracle"](spec["witness"]), "independent_calculation")] + \
                [(x["stdin"], x["stdout"], "published") for x in d["samples"]]:
            c = parse_stdin(m, raw); key = serialize(m, c)
            if key not in seen:
                controls.append({"case": c, "expected": expected.strip(), "origin": origin}); seen.add(key)
        pkg = resolve_semantic_review({"manifest": m, "reference": spec["reference"], "controls": controls, "intake": draft["intake"],
            "provenance": draft["provenance"],
            "catalog": {"version": 1, "url": spec["url"], "reference_language": "python",
                        "reference_origin": "Held-out test reference written for this harness; no accepted-submission claim",
                        "trust_basis": "development_reference", "visualization": "execution"},
            "test_plan": {"version": 1, "patterns": {}}})
        validate_package(pkg)
        step("grammar_validated")
        if stop_after == "authoring":
            r["status"] = "authoring_passed"; return r
        # DE-21: four more case slots (and their worker calls) for context-selected inputs.
        limits = PreparationLimits(wall_seconds=200, worker_calls=60, cases=14, mutants=2, model_steps=2, matrix_calls=30)
        step("preparing")
        a = prepare(pkg, limits=limits, image=image, provider=model)
        validate_artifact(pkg, a, image, allow_partial=True)
        for test in a["tests"]:
            assert _safe_legal(spec, test["stdin"]), "Prepared suite contains an illegal input"
            assert same(spec, spec["oracle"](test["stdin"]), test["expected"]), "Prepared expected output differs from the independent oracle"
        q = a["quality"]
        r["preparation"] = {"status": a["status"], "stop": a["stop_reason"], "tests": len(a["tests"]), "levels": q["coverage_levels"],
                            "invalid": q["invalid"], "duplicates": q["duplicate"], "model_successes": q["model_successes"],
                            "model_errors": q["model_errors"], "mutants": q["confirmed_wrong_answer_mutants"],
                            "matrix_resolved": q["resolved_pairs"], "matrix_possible": q["possible_pairs"],
                            "context": {k: v for k, v in q.get("context_selection", {}).items()
                                        if k in ("status", "statement_answers", "answers_reached_before", "answers_reached",
                                                 "answers_unreached", "steps_before", "steps_after", "picks", "detail")}
                                       | ({"both_ways_before": q["context_selection"]["branches_before"]["both_ways"],
                                           "both_ways_after": q["context_selection"]["branches"]["both_ways"],
                                           "decisions": q["context_selection"]["branches"]["decisions"]}
                                          if "branches" in q.get("context_selection", {}) else {})}
        step("prepared")
        if a["status"] != "completed":
            r.update(status="preparation_incomplete", error=a["stop_reason"]); return r
        old, new = spec["bug"]; wrong = spec["reference"].replace(old, new, 1); assert wrong != spec["reference"]
        fault_line = next(i + 1 for i, (x, y) in enumerate(zip(spec["reference"].splitlines(), wrong.splitlines())) if x != y)

        def check(src, case=None, prepared=None):
            return student_analysis(pkg, analyze_package(pkg, src, case=case, count=1, reduce_calls=0, generator="catalog",
                capture_example=True, session_seconds=70, prepared=prepared, prepared_suite="extended"))

        step("student_wrong")
        result = check(wrong, prepared=a)
        w = result.get("witness") or {}; trace = w.get("trace", {})
        r["student_wrong"] = {"status": result["status"], "fault_line": fault_line, "witness_stdin": str(w.get("stdin", ""))[:200],
                              "trace_events": len(trace.get("events", [])), "profile": bool(trace.get("profile")),
                              "flow": bool(result.get("observed_flow")), "trace_tables": bool(result.get("trace_tables")),
                              "array_index_steps": len(result.get("array_indices", {})),
                              "visualization": result.get("visualization"),
                              "diagram": {k: v for k, v in (result.get("diagram") or {}).items() if k in ("kind", "too_large", "size", "directed")}
                                         | ({"vertices": len(result["diagram"]["vertices"]), "edges": len(result["diagram"]["edges"]),
                                             "weights": "weights" in result["diagram"]} if (result.get("diagram") or {}).get("vertices") else {}),
                              "vertex_overlays": [(o["function"], o["name"], o["alignment"]) for o in result.get("vertex_overlays", [])]}
        if result["status"] != "observed_mismatch":
            r.update(status="wrong_not_detected", error=result["status"]); return r
        assert same(spec, spec["oracle"](w["stdin"]), str(w.get("expected", spec["oracle"](w["stdin"])))), "Witness expected output disagrees"
        failing = parse_stdin(m, w["stdin"])
        step("hints")
        hints = tutor(result, model, lambda cand: check(cand, case=failing), screen=isolated_screen(),
                      extra_cases=prepared_cases(a))
        r["hints"] = {"status": hints["status"], "levels": len(hints["learning_hints"]),
                      "repair": {k: v for k, v in (hints.get("repair_search") or {}).items() if k != "verified"},
                      "fault_line_reached": any(h.get("line") == fault_line for h in hints["learning_hints"]),
                      "verified_fix_at_fault": any(h.get("line") == fault_line and h.get("authority") == "witness_verified" for h in hints["learning_hints"])}
        step("student_correct")
        correct = check(spec["reference"], prepared=a)
        r["student_correct"] = correct_check_summary(correct)
        verdict = correct_solution_status(correct["status"])
        if verdict is not None:
            r.update(status=verdict, error=correct["status"]); return r
        step("benchmark")
        bench = benchmark_source(spec["reference"], [{"case": failing, "stdin": serialize(m, failing), "size": len(w["stdin"].split())}],
                                 repeats=2, package=pkg, total_seconds=45)
        r["performance"] = {"stop": bench["stop_reason"], "points": len(bench["points"]), "growth": bench["growth"]["status"]}
        r["status"] = "journey_passed"
    except Exception as exc:
        r.update(status="failed", error=type(exc).__name__ + ": " + str(exc)[:400])
    finally:
        r["seconds"] = round(time.monotonic() - start, 2)
        r["model_calls"] = model.calls if reader is model else reader.calls + model.calls
        if reader is not model:
            r["understanding_calls"] = len(reader.calls)
        save(out, pid, r)
    return r


def _safe_legal(spec, raw):
    try:
        return bool(spec["legal"](raw))
    except (ValueError, IndexError, KeyError):
        return False


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--cache", type=Path, required=True, help="Imported statements (kept outside Git)")
    p.add_argument("--image", required=True)
    p.add_argument("--only", nargs="*")
    p.add_argument("--set", choices=sorted(SETS), default="de05", help="Held-out problem set when --only is not given")
    p.add_argument("--parallel", type=int, default=2)
    p.add_argument("--stop-after", choices=["authoring", "all"], default="all")
    p.add_argument("--model", default="qwen2.5-coder:7b", help="Model for every stage of this run")
    p.add_argument("--cloud-consent", action="store_true",
                   help="Owner consent to send the statement and samples to a cloud model (required for cloud models)")
    p.add_argument("--min-interval", type=float, default=0.0, help="Seconds between model calls (provider rate limits)")
    p.add_argument("--understanding-model", help="Cloud model for understanding only (statement and samples); "
                   "preparation and hints stay on --model. Requires --cloud-consent")
    p.add_argument("--understanding-interval", type=float, default=0.0, help="Seconds between understanding-model calls")
    p.add_argument("--statement-source", type=Path, help="Re-imported statements (e.g. with operator formula text); default --cache")
    args = p.parse_args(); os.environ["ALGOXRAY_V4_IMAGE"] = args.image
    SerialModel.model, SerialModel.min_interval = args.model, args.min_interval
    SerialModel.consent = args.cloud_consent and not args.understanding_model
    SerialModel.understanding_model, SerialModel.understanding_interval = args.understanding_model, args.understanding_interval
    if args.understanding_model and not args.cloud_consent:
        p.error("--understanding-model sends the statement and samples to a cloud model: add --cloud-consent")
    if args.cloud_consent and not args.understanding_model and args.stop_after != "authoring":
        p.error("Cloud consent covers understanding only (statement and samples): use --stop-after authoring")
    args.output.mkdir(parents=True, exist_ok=True)
    ids = args.only or list(SETS[args.set])
    cache = args.statement_source or args.cache
    with ThreadPoolExecutor(max_workers=args.parallel) as pool:
        for f in as_completed([pool.submit(run_case, pid, args.output, cache, args.image, args.stop_after) for pid in ids]):
            f.result()
    rows = [json.loads((args.output / (pid + ".json")).read_text(encoding="utf-8")) for pid in ids]
    (args.output / "report.json").write_text(json.dumps({"scope": "held-out development journeys; not publication", "model": args.model,
                                                         "understanding_model": args.understanding_model or args.model,
                                                         "cloud_consent": args.cloud_consent, "stop_after": args.stop_after, "rows": rows},
                                                        ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    print("FINAL", [(x["id"], x["status"], x["stage"]) for x in rows], flush=True)


if __name__ == "__main__":
    main()
