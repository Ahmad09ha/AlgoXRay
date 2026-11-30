"""Correct walkthrough, first divergence and hints come from the witness only."""
import copy
import json

from algoxray.v4_catalog import student_analysis
from algoxray.v4_contracts import parse_stdin
from algoxray.v4_engine import analyze_package
from algoxray.v4_graph_paths import graph_path_evidence
from algoxray.v4_graph_walkthrough import graph_walkthrough, guard_line, reference_walkthrough
from test_v4_catalog import local_guest
import test_v4_graph_paths as single
import test_v4_graph_vector_paths as seeded


def run(module, stdin, source):
    p = module.package()
    raw = analyze_package(p, source, case=parse_stdin(p["manifest"], stdin), reduce_calls=0,
                          run=local_guest, generator="catalog")
    return p, raw, student_analysis(p, raw)


def line_of(source, text):
    return next(i for i, row in enumerate(source.splitlines(), 1) if text in row)


def test_reference_steps_settle_and_relax_in_order():
    adj = {1: {2: (1, 1), 3: (10, 0)}, 2: {3: (1, 2)}, 3: {}}
    ref = reference_walkthrough([1, 2, 3], adj, {1: 0})
    kinds = [s["kind"] for s in ref["steps"]]
    assert kinds == ["init", "settle", "relax", "relax", "settle", "relax", "settle"]
    assert ref["order"] == [1, 2, 3]
    improve = ref["steps"][5]
    assert (improve["from"], improve["to"], improve["before"], improve["candidate"], improve["improved"]) == (2, 3, "10", "2", True)
    assert ref["steps"][-1]["distances"] == ["0", "1", "2"]


def test_missed_update_points_to_kept_write_and_its_condition():
    p, raw, report = run(single, "3 3\n1 3 10\n1 2 1\n2 3 1\n", single.DEFECT)
    walk = report["diagram"]["walkthrough"]
    assert walk["settle_order"] == [1, 2, 3]
    assert walk["reference_steps"][-1]["distances"] == ["0", "1", "2"]
    d = walk["divergence"]
    assert d["kind"] == "missed_update" and d["vertex"] == 3
    assert (d["student_value"], d["correct_value"], d["from"], d["candidate"]) == ("10", "2", 2, "2")
    write = line_of(single.DEFECT, "d[v]=du+w")
    assert d["kept_write"]["line"] == write
    hint = walk["hints"][-1]
    assert hint["kind"] == "missed_relaxation"
    assert hint["guard_line"] == line_of(single.DEFECT, "if v not in seen")
    events = {e["event_id"] for e in report["witness"]["trace"]["events"]}
    assert d["kept_write"]["event_id"] in events
    # The correct program yields no divergence on the same input.
    p, raw, ok = run(single, "3 3\n1 3 10\n1 2 1\n2 3 1\n", single.REFERENCE)
    assert ok["status"] != "observed_mismatch"


def test_underestimate_names_the_edge_cost_and_push_line():
    p, raw, report = run(seeded, seeded.INPUT, seeded.DEFECT)
    walk = report["diagram"]["walkthrough"]
    d = walk["divergence"]
    assert d["kind"] == "underestimate" and d["vertex"] == 2
    assert (d["written"], d["minimum_possible"]) == ("3", "5")
    assert d["via"] == {"from": 1, "edge_index": 0, "from_value": "1", "used_weight": "2", "correct_weight": "4"}
    hint = walk["hints"][-1]
    assert hint["kind"] == "edge_cost"
    assert hint["line"] == line_of(seeded.DEFECT, "best[x]=cost")
    assert hint["push_line"] == line_of(seeded.DEFECT, "heapq.heappush")
    # The seeded walkthrough starts every vertex at its own input cost.
    assert walk["reference_steps"][0]["starts"] == [{"vertex": v, "cost": c} for v, c in zip([1, 2, 3, 4], ["1", "10", "20", "30"])]
    assert walk["reference_steps"][-1]["distances"] == ["1", "5", "9", "13"]


def test_no_trace_means_no_invented_writes():
    p, raw, report = run(seeded, seeded.INPUT, seeded.DEFECT)
    diagram = copy.deepcopy(report["diagram"])
    witness = copy.deepcopy(raw["witness"])
    witness["student"]["trace_status"] = "truncated"
    walk = graph_walkthrough(diagram, diagram["path_evidence"], witness, seeded.DEFECT)
    assert walk["student_writes"] is None
    assert walk["divergence"]["kind"] in ("output_only", "wrong_value", "missed_update")
    assert all(h["kind"] != "location" or h["line"] for h in walk["hints"])


def test_walkthrough_abstains_when_it_cannot_reproduce_verified_costs():
    g = single.graph()
    evidence = graph_path_evidence(g, single.witness("1 2 3", "1 3"), single.binding())
    forged = copy.deepcopy(evidence)
    forged["reference"]["cost"] = "7"
    assert graph_walkthrough(g, forged, single.witness("1 2 3", "1 3")) is None
    assert graph_walkthrough(g, evidence, single.witness("1 2 3", "1 3"))["divergence"] is None


def test_report_does_not_disclose_reference_source():
    p, raw, report = run(single, "3 3\n1 3 10\n1 2 1\n2 3 1\n", single.DEFECT)
    text = json.dumps(report["diagram"]["walkthrough"])
    assert "heappush" not in text and "import" not in text


def test_guard_line_is_structural():
    source = "x=0\nif a and b:\n    y=1\nelse:\n    while c:\n        y=2\n"
    assert guard_line(source, 3) == 2
    assert guard_line(source, 6) == 5
    assert guard_line(source, 1) is None
    assert guard_line("def (", 1) is None
