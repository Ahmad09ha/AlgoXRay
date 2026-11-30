"""1.2: packages with an `edges` field are drawn as a graph unless configured otherwise."""
import copy

from algoxray.v4_catalog import student_analysis
from algoxray.v4_catalog_diagrams import effective_visualization, input_diagram
from algoxray.v4_contracts import digest, parse_stdin, validate_manifest, validate_package
from algoxray.v4_engine import analyze_package

from test_v4_catalog import local_guest

STATEMENT = ("Components\nInput\nThe first line contains two integers n and m (1 \u2264 n \u2264 8, 0 \u2264 m \u2264 12). "
             "Each of the next m lines contains two integers u and v describing an undirected edge.\n"
             "Output\nPrint the number of connected components.\n")
FIELDS = [{"name": "n", "kind": "int", "min": 1, "max": 8}, {"name": "m", "kind": "int", "min": 0, "max": 12},
          {"name": "e", "kind": "edges", "min": 1, "max": 8, "vertices_from": "n", "count_from": "m", "simple": True}]
REFERENCE = ("import sys\nd=sys.stdin.read().split()\nn,m=int(d[0]),int(d[1])\np=list(range(n+1))\n"
             "def f(x):\n    while p[x]!=x:\n        x=p[x]\n    return x\n"
             "c=n\nfor i in range(m):\n    a=f(int(d[2+2*i]))\n    b=f(int(d[3+2*i]))\n    if a!=b:\n        p[a]=b\n        c-=1\nprint(c)\n")
# The defect counts a cycle-closing edge as a merge.
DEFECT = REFERENCE.replace("    if a!=b:\n        p[a]=b\n        c-=1\n", "    p[a]=b\n    c-=1\n")


def manifest(**extra):
    m = {"schema_version": 2, "id": "graph_default_drawing", "title": "Components", "statement": STATEMENT,
         "output": "tokens", "fields": copy.deepcopy(FIELDS), "lines": [["n", "m"], ["e"]], **extra}
    return validate_manifest(m)


def package(m=None, **catalog):
    m = m or manifest()
    meta = {"version": 1, "url": "", "reference_language": "python", "reference_origin": "Written for this test",
            "trust_basis": "development_reference", "visualization": "execution", **catalog}
    pkg = {"manifest": m, "reference": REFERENCE, "catalog": meta, "test_plan": {"version": 1, "patterns": {}},
           "controls": [{"case": parse_stdin(m, "4 1\n1 2\n"), "expected": "3", "origin": "independent_calculation"}]}
    return validate_package(pkg)


def test_edges_field_defaults_to_graph_without_changing_the_package():
    pkg = package()
    before = digest(pkg)
    assert effective_visualization(pkg) == ("graph", {"field": "e"})
    assert pkg["catalog"]["visualization"] == "execution" and "visual_config" not in pkg["catalog"]
    assert digest(pkg) == before
    d = input_diagram(pkg, {"case": parse_stdin(pkg["manifest"], "3 2\n1 2\n2 3\n")})
    assert d["kind"] == "graph" and d["vertices"] == [1, 2, 3] and d["edges"] == [[1, 2], [2, 3]]
    assert d["directed"] is False and "weights" not in d


def test_explicit_configuration_wins_and_other_packages_keep_execution():
    configured = package(visualization="graph", visual_config={"field": "e", "trace": {"visited": "seen"}})
    assert effective_visualization(configured) == ("graph", {"field": "e", "trace": {"visited": "seen"}})
    plain = {"manifest": validate_manifest({"schema_version": 2, "id": "plain", "title": "Plain", "statement": "Sum.",
                                            "output": "tokens", "fields": FIELDS[:2], "lines": [["n", "m"]]}),
             "catalog": {"visualization": "execution"}}
    assert effective_visualization(plain) == ("execution", None)
    assert input_diagram(plain, {"case": {"n": 1, "m": 0}}) is None
    # Two edge lists: no field-kind rule can pick one, so nothing is guessed.
    two = copy.deepcopy(FIELDS) + [{"name": "f", "kind": "edges", "min": 1, "max": 8, "vertices_from": "n", "count_from": "m"}]
    double = {"manifest": validate_manifest({"schema_version": 2, "id": "two", "title": "Two", "statement": "Two.",
                                             "output": "tokens", "fields": two, "lines": [["n", "m"], ["e"], ["f"]]}),
              "catalog": {"visualization": "execution"}}
    assert effective_visualization(double) == ("execution", None)


def test_repeated_input_draws_only_a_single_case():
    m = manifest(repeat={"min": 1, "max": 3})
    pkg = {"manifest": m, "catalog": {"visualization": "execution"}}
    one = parse_stdin(m, "1\n3 1\n1 3\n")
    d = input_diagram(pkg, {"case": one})
    assert d["vertices"] == [1, 2, 3] and d["edges"] == [[1, 3]]
    assert input_diagram(pkg, {"case": parse_stdin(m, "2\n2 1\n1 2\n1 0\n")}) is None


def test_default_graph_diagram_reaches_the_student_result():
    pkg = package()
    case = parse_stdin(pkg["manifest"], "3 3\n1 2\n2 3\n1 3\n")
    result = analyze_package(pkg, DEFECT, case=case, reduce_calls=0, run=local_guest, generator="catalog")
    report = student_analysis(pkg, result)
    assert report["status"] == "observed_mismatch"
    assert report["visualization"] == "graph"
    assert report["diagram"] == {"kind": "graph", "vertices": [1, 2, 3], "edges": [[1, 2], [2, 3], [1, 3]],
                                 "directed": False, "trace": {}, "function": "<module>"}
    correct = student_analysis(pkg, analyze_package(pkg, REFERENCE, case=case, reduce_calls=0, run=local_guest,
                                                    generator="catalog", capture_example=True))
    assert correct["status"] != "observed_mismatch"


def test_operator_preflight_parses_raw_graph_controls_without_approving():
    from fastapi.testclient import TestClient
    from algoxray.api import app

    pkg = {**package(), "controls": []}
    rows = [{"stdin": "3 0\n", "expected": "3", "origin": "independent_calculation"},
            {"stdin": "3 1\n1 3\n", "expected": "2", "origin": "independent_calculation"}]
    path = "/api/v4/packages/draft/preflight"
    with TestClient(app) as client:
        token = client.get("/api/session").json()["custom_code_token"]
        headers = {"x-algoxray-token": token}
        response = client.post(path, json={"package": pkg, "raw_controls": rows}, headers=headers)
        assert response.status_code == 200, response.text
        report = response.json()
        assert report["already_approved"] is False
        assert [control["case"]["e"] for control in report["controls"]] == [[], [[1, 3]]]
        invalid = [{"stdin": "3 1\n2 2\n", "expected": "3"}]
        rejected = client.post(path, json={"package": pkg, "raw_controls": invalid}, headers=headers)
        assert rejected.status_code == 422 and "Graph must be simple" in rejected.json()["detail"]
