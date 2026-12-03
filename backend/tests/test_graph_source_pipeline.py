"""Graph source-to-test regressions. Authored minimal source fixtures,
not accepted submissions or live model results."""
import copy
import random
import pytest

from algoxray.problem_engine_v3 import compile_ir
from algoxray.v4_contracts import parse_stdin, serialize, validate_manifest
from algoxray.v4_preparation_quality import coverage
from algoxray.v4_preparation_structured import edge_topology_cases
from algoxray.v4_test_plan import LEVELS, construct
from algoxray.v4_clause_coverage import explicit_graph_guarantees

def make_ir(connected=False, reverse=False):
    n={"name":"n","kind":"int","min":1,"max":12}
    m={"name":"m","kind":"int","min":0,"max":24}
    graph={"name":"e","kind":"edges","min":1,"max":12,"vertices_from":"n","count_from":"m"}
    ev=[{"field":x,"attribute":a,"quote":q} for x,q in
        (("n","1 <= n <= 12"),("m","0 <= m <= 24")) for a in ("min","max")]
    ev += [{"field":"e","attribute":"vertices_from","quote":"1 <= u, v <= n"},
           {"field":"e","attribute":"count_from","quote":"Then m lines follow"}]
    ir={"rows":[[m,n] if reverse else [n,m],[graph]],"output":{"policy":"tokens"},"evidence":ev,"unresolved":[]}
    source=("Input\nTwo integers n and m (1 <= n <= 12; 0 <= m <= 24).\n"
            "Then m lines follow, each describing an edge (1 <= u, v <= n, u != v).\n"
            "Every pair is listed at most once.\n"
            +("The input graph is connected.\n" if connected else "")+"Output\nPrint one integer.")
    source=source.replace("u != v","u \u2260 v")
    return source,ir

def independently_legal(case,connected):
    n=case["n"];edges=case["e"]
    if len(edges)!=case["m"]:return False
    if any(not 1<=u<=n or not 1<=v<=n or u==v for u,v in edges):return False
    if len({tuple(sorted(x)) for x in edges})!=len(edges):return False
    if not connected:return True
    adjacent=[[] for _ in range(n+1)]
    for u,v in edges:adjacent[u].append(v);adjacent[v].append(u)
    seen={1};stack=[1]
    while stack:
        for v in adjacent[stack.pop()]:
            if v not in seen:seen.add(v);stack.append(v)
    return len(seen)==n

@pytest.mark.parametrize("connected",[False,True])
def test_graph_source_omissions_repaired_and_all_levels_legal(connected):
    source,ir=make_ir(connected)
    report=compile_ir(source,ir)
    m=report["manifest"];f=m["fields"][-1]
    assert report["compiler"]["blockers"]==[]
    assert f["simple"] is True
    assert bool(f.get("connected")) is connected
    cases=[]
    for level in LEVELS[1:]:
        for seed in range(12):
            c=construct(m,seed,level)
            assert independently_legal(c,connected)
            assert parse_stdin(m,serialize(m,c))==c
            cases.append({"case":c,"level":level})
    assert all(coverage(m,cases)[level] for level in LEVELS[1:])
    assert construct(m,2,"minimum")["m"]==0
    if not connected:
        assert parse_stdin(m,"4 0\n")=={"n":4,"m":0,"e":[]}
    else:
        with pytest.raises(ValueError):parse_stdin(m,"4 0\n")
    for raw in ("4 1\n1 1\n","4 2\n1 2\n2 1\n","4 1\n1 5\n","4 2\n1 2\n"):
        with pytest.raises(ValueError):parse_stdin(m,raw)
    shapes=edge_topology_cases({"manifest":m},2026)
    assert {"graph_path","graph_star","graph_cycle"}<={x["kind"] for x in shapes}
    if connected:assert not {"graph_disconnected","graph_empty"}&{x["kind"] for x in shapes}
    else:assert {"graph_disconnected","graph_empty"}<={x["kind"] for x in shapes}
    assert all(independently_legal(x["case"],connected) for x in shapes)

def test_neither_connectivity_nor_simple_is_inferred_from_permissive_wording():
    source=("Input\nThe graph may contain self-loops and multiple edges. "
            "The graph is not necessarily connected.\nOutput\nPrint a number.")
    assert explicit_graph_guarantees(source)=={}

def test_graph_boundaries_use_feasible_counts_in_both_scalar_orders():
    for reverse in (False,True):
        source,ir=make_ir(True,reverse)
        # Use the verified schema directly to vary the scalar order.
        fs=[f for row in ir["rows"] for f in row]
        fs[-1].update(simple=True,connected=True)
        domain={"id":"g","title":"Graph","statement":source,"schema_version":2,
                "fields":fs,"lines":[[f["name"] for f in row] for row in ir["rows"]],"output":"tokens"}
        validate_manifest(domain)
        for level in ("minimum","maximum","near_limits","middle","varied"):
            for seed in range(10):
                assert independently_legal(construct(domain,seed,level),True)
        assert all(coverage(domain,[{"level":level,"case":construct(domain,7,level)}])[level]
                   for level in ("minimum","maximum"))
