"""Regression for a seeded cost vector, independent of any problem identity."""
import copy
from algoxray.v4_catalog import student_analysis
from algoxray.v4_contracts import validate_package, parse_stdin
from algoxray.v4_engine import analyze_package
from algoxray.v4_graph_vector_paths import vector_path_evidence
from test_v4_catalog import local_guest

REFERENCE = """import heapq
n,m=map(int,input().split())
adj=[[] for _ in range(n+1)]
for _ in range(m):
    a,b,w=map(int,input().split())
    adj[a].append((b,2*w))
    adj[b].append((a,2*w))
prices=list(map(int,input().split()))
for i,price in enumerate(prices,1):
    adj[0].append((i,price))
best=[None]*(n+1)
queue=[(0,0)]
while queue:
    cost,x=heapq.heappop(queue)
    if best[x] is not None:
        continue
    best[x]=cost
    for y,weight in adj[x]:
        if best[y] is None:
            heapq.heappush(queue,(cost+weight,y))
print(*best[1:])
"""
DEFECT = REFERENCE.replace("2*w","w")
INPUT = "4 4\n1 2 2\n2 3 2\n3 4 2\n1 4 7\n1 10 20 30\n"

def package():
    manifest = {"schema_version":2, "id":"seeded_cost_vector_fixture", "title":"Seeded costs",
        "statement":"Print each vertex's minimum starting price plus twice the total edge weight.",
        "output":"tokens", "fields":[{"name":"n","kind":"int","min":2,"max":8},
        {"name":"m","kind":"int","min":0,"max":16},
        {"name":"links","kind":"edges","min":1,"max":8,"vertices_from":"n","count_from":"m",
         "simple":True,"weights":{"min":1,"max":20}},
        {"name":"starting_values","kind":"ints","min":1,"max":100,"length_from":"n"}],
        "lines":[["n","m"],["links"],["starting_values"]]}
    return validate_package({"manifest":manifest,"reference":REFERENCE,
        "catalog":{"version":1,"url":"","reference_language":"python","reference_origin":"Authored fixture",
        "trust_basis":"development_reference","visualization":"execution"},
        "test_plan":{"version":1,"patterns":{}},
        "controls":[{"case":parse_stdin(manifest,"2 1\n1 2 2\n1 10\n"),"expected":"1 5","origin":"independent_calculation"}]})

def test_vector_costs_same_route_but_wrong_weight_with_real_trace():
    p=package()
    raw=analyze_package(p,DEFECT,case=parse_stdin(p["manifest"],INPUT),reduce_calls=0,run=local_guest,generator="catalog")
    report=student_analysis(p,raw)
    assert report["status"]=="observed_mismatch"
    e=report["diagram"]["path_evidence"]
    assert e["mode"]=="vertex_costs" and e["target"]==4
    assert e["reference"]["vertices"]==e["student"]["vertices"]==[1,2,3,4]
    assert e["reference"]["cost"]=="13" and e["student"]["cost"]=="7"
    assert e["student"]["status"]=="cost_mismatch"
    assert e["student"]["basis"]=="observed_heap_push_route"
    assert e["transition"]["expected_weight"]=="4" and e["transition"]["actual_weight"]=="2"
    assert [r["reference"]["cost"] for r in e["targets"]]==["1","5","9","13"]
    assert [r["student"]["reported_cost"] for r in e["targets"]]==["1","3","5","7"]
    assert e["replay_binding"]["name"]=="best"
    assert e["transition"]["event_id"] in {x["event_id"] for x in report["witness"]["trace"]["events"]}
    untraced=copy.deepcopy(raw["witness"])
    untraced["student"]["trace_status"]="truncated"
    result=vector_path_evidence(report["diagram"],untraced,p["manifest"],DEFECT)
    assert result["student"]["basis"]=="output_consistent_seeded_route"
    assert result["transition"] is None

def test_vector_path_can_have_different_source_and_actual_route():
    p=package()
    case=parse_stdin(p["manifest"],"3 2\n1 2 4\n2 3 3\n1 6 50\n")
    raw=analyze_package(p,DEFECT,case=case,reduce_calls=0,run=local_guest,generator="catalog")
    e=student_analysis(p,raw)["diagram"]["path_evidence"]
    assert e["targets"][1]["reference"]["vertices"]==[2]
    assert e["targets"][1]["student"]["vertices"]==[1,2]
    assert e["targets"][2]["reference"]["cost"]=="12"
    assert e["targets"][2]["student"]["cost"]=="8"
