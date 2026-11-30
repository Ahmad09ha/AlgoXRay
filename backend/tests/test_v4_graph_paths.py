"""Graph route evidence is input-bound, never dispatched by problem name."""
import copy

import pytest

from algoxray.v4_catalog import student_analysis
from algoxray.v4_catalog_diagrams import graph_diagram_with_evidence, validate_diagram
from algoxray.v4_contracts import parse_stdin, validate_package
from algoxray.v4_engine import analyze_package
from algoxray.v4_graph_paths import graph_path_evidence
from test_v4_catalog import local_guest


def graph():
    return {"kind": "graph", "vertices": [1, 2, 3], "edges": [[1, 3], [1, 2], [2, 3]],
            "weights": [10, 1, 1], "directed": True, "trace": {}, "function": "<module>"}


def witness(expected, actual, *, events=None):
    return {"case": {}, "reference": {"status": "ok", "stdout": expected},
            "student": {"status": "ok", "stdout": actual, "trace_status": "complete", "events": events or []}}


def binding(mode="vertices"):
    return {"source": "first", "target": "last", "output": mode}


def test_printed_paths_are_checked_against_the_full_graph():
    result = graph_path_evidence(graph(), witness("1 2 3", "1 3"), binding())
    assert result["binding"] == "configured"
    assert result["reference"]["vertices"] == [1, 2, 3]
    assert result["reference"]["edge_indices"] == [1, 2]
    assert result["reference"]["cost"] == "2"
    assert result["student"]["vertices"] == [1, 3]
    assert result["student"]["edge_indices"] == [0]
    assert result["student"]["cost"] == "10"
    assert result["student"]["status"] == "suboptimal"
    assert result["transition"] is None


def test_generic_structural_interpretation_is_not_a_reviewed_task_binding():
    result = graph_path_evidence(graph(), witness("1 2 3", "1 3"))
    assert result["binding"] == "output_interpretation"
    assert graph_path_evidence(graph(), witness("2", "10")) is None
    assert graph_path_evidence(graph(), witness("1 3", "1 2 3")) is None


def test_invalid_hop_is_not_drawn_as_a_real_edge():
    result = graph_path_evidence(graph(), witness("1 2 3", "1 2 1 3"), binding())
    assert result["student"]["status"] == "invalid_path"
    assert result["student"]["invalid_hop"] == [2, 1]
    assert result["student"]["edge_indices"] == [1]


def test_another_equally_optimal_route_is_not_colored_as_wrong():
    g = graph()
    g["weights"][0] = 2
    result = graph_path_evidence(g, witness("1 2 3", "1 3"), binding())
    assert result["student"]["status"] == "optimal"


def test_scalar_output_without_trace_does_not_invent_the_student_path():
    result = graph_path_evidence(graph(), witness("2", "10"), binding("distance"))
    assert result["reference"]["vertices"] == [1, 2, 3]
    assert result["student"]["status"] == "distance_only"
    assert result["student"]["reported_cost"] == "10"
    assert "vertices" not in result["student"]
    assert result["transition"] is None


def test_trace_bound_distance_and_predecessors_ground_route_and_transition():
    g = graph()
    g["trace"] = {"distances": "d", "parents": "p"}
    events = [{"event_id": "E12", "line": 7, "frame_id": "f1", "function": "<module>",
               "locals": {"d": [0, 0, 1, 10], "p": [-1, -1, 1, 1]}}]
    result = graph_path_evidence(g, witness("2", "10", events=events), binding("distance"))
    assert result["student"]["vertices"] == [1, 3]
    assert result["student"]["basis"] == "bound_predecessor_snapshot"
    assert result["student"]["status"] == "suboptimal"
    assert result["transition"] == {"kind": "distance_inequality", "from": 2, "to": 3,
        "edge_index": 2, "from_distance": "1", "to_distance": "10", "candidate": "2",
        "weight": "1", "event_id": "E12", "line": 7}
    g["trace"].pop("parents")
    result = graph_path_evidence(g, witness("2", "10", events=events), binding("distance"))
    assert result["student"]["basis"] == "distance_consistent_route"
    assert result["student"]["vertices"] == [1, 3]


def test_truncated_trace_is_not_used_to_infer_route_or_transition():
    g = graph()
    g["trace"] = {"distances": "d"}
    w = witness("2", "10", events=[{"function": "<module>", "locals": {"d": [0, 1, 10]}}])
    w["student"]["trace_status"] = "truncated"
    result = graph_path_evidence(g, w, binding("distance"))
    assert result["student"]["status"] == "distance_only"
    assert result["transition"] is None


def test_reference_conflict_and_negative_weights_abstain():
    result = graph_path_evidence(graph(), witness("10", "2"), binding("distance"))
    assert result["reason"] == "reference_conflicts_with_shortest_path"
    g = graph()
    g["weights"][1] = -1
    assert graph_path_evidence(g, witness("1", "10"), binding("distance"))["status"] == "unavailable"


def test_undirected_zero_based_parallel_and_disconnected_graphs():
    g = {"kind": "graph", "vertices": [0, 1, 2, 3], "edges": [[1, 0], [1, 0], [2, 1]],
         "weights": [9, 1, 2], "directed": False, "trace": {}}
    b = {"source": 0, "target": "field:t", "output": "vertices"}
    w = witness("0 1 2", "0 1")
    w["case"] = {"t": 2}
    result = graph_path_evidence(g, w, b)
    assert result["reference"]["cost"] == "3"
    assert result["reference"]["edge_indices"] == [1, 2]
    assert result["student"]["status"] == "invalid_path"
    w = witness("-1", "0 1")
    w["case"] = {"t": 3}
    result = graph_path_evidence(g, w, b)
    assert result["reference"]["status"] == "unreachable"
    assert result["student"]["status"] == "invalid_path"


REFERENCE = """import heapq
n,m=map(int,input().split())
g=[[] for _ in range(n+1)]
for _ in range(m):
    u,v,w=map(int,input().split())
    g[u].append((v,w))
d=[10**9]*(n+1)
p=[-1]*(n+1)
d[1]=0
q=[(0,1)]
while q:
    du,u=heapq.heappop(q)
    if du!=d[u]:
        continue
    for v,w in g[u]:
        if du+w<d[v]:
            d[v]=du+w
            p[v]=u
            heapq.heappush(q,(d[v],v))
print(d[n] if d[n]<10**9 else -1)
"""

DEFECT = REFERENCE.replace("q=[(0,1)]", "q=[(0,1)]\nseen={1}").replace(
    "if du+w<d[v]:", "if v not in seen:\n            seen.add(v)")


def package():
    fields = [{"name": "n", "kind": "int", "min": 2, "max": 8},
              {"name": "m", "kind": "int", "min": 0, "max": 16},
              {"name": "roads", "kind": "edges", "min": 1, "max": 8, "vertices_from": "n",
               "count_from": "m", "directed": True, "simple": True, "weights": {"min": 0, "max": 20}}]
    manifest = {"schema_version": 2, "id": "generic_route_evidence_test", "title": "Weighted route",
                "statement": "Print the shortest distance from 1 to n, or -1 if unreachable.",
                "output": "tokens", "fields": fields, "lines": [["n", "m"], ["roads"]]}
    catalog = {"version": 1, "url": "", "reference_language": "python",
               "reference_origin": "Authored regression fixture", "trust_basis": "development_reference",
               "visualization": "graph", "visual_config": {"field": "roads",
                   "path_comparison": binding("distance"), "trace": {"distances": "d", "parents": "p"}}}
    p = {"manifest": manifest, "reference": REFERENCE, "catalog": catalog,
         "test_plan": {"version": 1, "patterns": {}},
         "controls": [{"case": parse_stdin(manifest, "2 1\n1 2 4\n"), "expected": "4", "origin": "independent_calculation"}]}
    return validate_package(p)


def test_real_worker_trace_reproduces_paper_style_bug_without_id_dispatch():
    p = package()
    case = parse_stdin(p["manifest"], "3 3\n1 3 10\n1 2 1\n2 3 1\n")
    raw = analyze_package(p, DEFECT, case=case, reduce_calls=0, run=local_guest, generator="catalog")
    report = student_analysis(p, raw)
    assert report["status"] == "observed_mismatch"
    assert report["diagram"]["vertices"] == [1, 2, 3]
    evidence = report["diagram"]["path_evidence"]
    assert evidence["reference"]["cost"] == "2"
    assert evidence["student"]["reported_cost"] == "10"
    assert evidence["student"]["vertices"] == [1, 3]
    assert evidence["transition"]["candidate"] == "2"
    assert evidence["transition"]["event_id"] in {e["event_id"] for e in report["witness"]["trace"]["events"]}
    assert "reference_source" not in report
    assert "events" not in report["witness"]["reference"]
    # No algorithm name, variable-name mapping, or problem ID is necessary for
    # the conservative automatic distance interpretation on this witness.
    unbound = copy.deepcopy(p)
    unbound["catalog"]["visual_config"] = {"field": "roads"}
    automatic = graph_diagram_with_evidence(unbound, raw["witness"])["path_evidence"]
    assert automatic["binding"] == "trace_interpretation"
    assert automatic["reference"]["cost"] == "2"
    assert automatic["student"]["basis"] == "inferred_distance_consistent_route"
    assert automatic["student"]["vertices"] == [1, 3]
    assert automatic["transition"]["basis"] == "inferred_vector"
    # Original topology is exposed only when the engine records verified replay.
    original = copy.deepcopy(raw["original_witness"])
    original["case"] = parse_stdin(p["manifest"], "4 3\n1 4 10\n1 2 1\n2 4 1\n")
    original["stdin"] = "4 3\n1 4 10\n1 2 1\n2 4 1\n"
    original["student"]["events"] = []
    raw["original_witness"] = original
    raw["reduction"]["original_replay_status"] = "verified"
    report = student_analysis(p, raw)
    assert report["original_diagram"]["vertices"] == [1, 2, 3, 4]
    assert report["original_diagram"]["path_evidence"]["student"]["status"] == "distance_only"
    raw["reduction"]["original_replay_status"] = "unstable"
    assert "original_diagram" not in student_analysis(p, raw)


def test_binding_validation_rejects_bad_fields_and_output():
    p = package()
    m = p["manifest"]
    with pytest.raises(ValueError):
        validate_diagram(m, "graph", {"field": "roads", "path_comparison": {"source": "field:roads", "target": "last", "output": "distance"}})
    with pytest.raises(ValueError):
        validate_diagram(m, "graph", {"field": "roads", "path_comparison": {"source": "first", "target": "last", "output": "guess"}})
