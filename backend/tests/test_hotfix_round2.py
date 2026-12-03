"""Regression guards for round 2. Fixtures are authored, not live CF submissions."""
import copy
import shutil
import subprocess
import pytest
from algoxray.v4_contracts import validate_manifest, serialize, parse_stdin, generate
from algoxray.v4_domain_codec import MAX_INTEGER, integers
from algoxray.v4_engine import analyze_package
from algoxray.paths import WEB

BIG = 3 * 10**18
M = {"id": "wide", "title": "Wide integer list", "statement": "Read a list of bounded integers.",
     "fields": [{"name": "n", "kind": "int", "min": 2, "max": 100},
                {"name": "a", "kind": "ints", "min": 1, "max": BIG, "length_from": "n"}],
     "lines": [["n"], ["a"]], "output": "tokens", "schema_version": 2}

def test_large_values_are_exact_and_length_capacity_is_separate():
    validate_manifest(M)
    for a in ([9007199254740993, BIG-1], [1, BIG]):
        case = {"n": 2, "a": a}
        assert parse_stdin(M, serialize(M, case)) == case
    assert all(parse_stdin(M, serialize(M, c)) == c for c in generate(M, 5, 10))
    bad = copy.deepcopy(M); bad["fields"][0]["max"] = BIG
    with pytest.raises(ValueError):
        validate_manifest(bad)
    with pytest.raises(ValueError):
        parse_stdin(M, "2\n1 3000000000000000001\n")
    assert integers([str(MAX_INTEGER), str(-MAX_INTEGER)]) == [MAX_INTEGER, -MAX_INTEGER]
    with pytest.raises(ValueError):
        integers([str(MAX_INTEGER + 1)])

def test_large_scalar_uses_constant_wire_size():
    manifest = {**M, "fields": [{"name": "n", "kind": "int", "min": 1, "max": 10**18}], "lines": [["n"]]}
    validate_manifest(manifest)
    assert serialize(manifest, {"n": 10**18}) == "1000000000000000000\n"
    assert parse_stdin(manifest, "999999999999999999\n") == {"n": 999999999999999999}

def package():
    manifest = {"id": "crash", "title": "Crash", "statement": "Read an integer.",
                "fields": [{"name": "n", "kind": "int", "min": 1, "max": 9}],
                "lines": [["n"]], "output": "tokens"}
    return {"manifest": manifest, "reference": "print(1)",
            "controls": [{"case": {"n": 2}, "expected": "1"}, {"case": {"n": 3}, "expected": "1"}],
            "test_plan": {"version": 1, "patterns": {}}}

def failure_result(source, stdin, trace_limit, **opts):
    if source == "print(1)":
        return {"status": "ok", "stdout": "1", "events": []}
    return {"status": "exception", "detail": "IndexError", "stdout": "", "events": [],
            "failure_location": {"line": 1, "function": "<module>"}}

def test_unavailable_optional_trace_does_not_erase_verified_student_exception():
    def worker(source, stdin, trace_limit, **opts):
        if trace_limit and source == "print(1)":
            return {"status": "timeout", "events": []}
        return failure_result(source, stdin, trace_limit, **opts)
    result = analyze_package(package(), "a[9]", case={"n": 9}, generator="catalog", reduce_calls=0, run=worker)
    assert result["status"] == "observed_mismatch"
    assert result["kind"] == "exception"
    assert result["replay_count"] == 3
    assert result["witness"]["student"]["detail"] == "IndexError"
    assert result["reduction"]["trace_unavailable"] == {"role": "reference", "status": "timeout"}

def test_unavailable_shrink_probe_cannot_replace_original():
    def worker(source, stdin, trace_limit, **opts):
        if source == "print(1)" and stdin.strip() != "9":
            return {"status": "timeout", "events": []}
        return failure_result(source, stdin, trace_limit, **opts)
    result = analyze_package(package(), "a[9]", case={"n": 9}, generator="catalog", reduce_calls=3, run=worker)
    assert result["status"] == "observed_mismatch"
    assert result["witness"]["stdin"] == "9\n"
    assert result["reduction"]["unavailable_reduction_probes"] > 0

def test_actual_oracle_failure_never_accuses_student():
    result = analyze_package(package(), "a[9]", case={"n": 9}, generator="catalog", run=lambda *a, **k: {"status": "timeout"})
    assert result["status"] == "oracle_unavailable"

def test_exact_json_browser_wire():
    node = shutil.which("node")
    if not node:
        pytest.skip("Node is not installed")
    js = r'''
require(process.argv[1]);
const exact=globalThis.AlgoXRayJSON;
const raw='{"a":[9007199254740993,2999999999999999999,-9007199254740993],"s":"9007199254740993","n":3,"f":0.5}';
const data=exact.parse(raw);
if(data.a[0]!==9007199254740993n || data.a[1]!==2999999999999999999n || data.n!==3 || data.s!=="9007199254740993")throw Error("rounded");
if(exact.stringify(data)!==raw)throw Error(exact.stringify(data));
const collision="\u0000AlgoXRayInteger:123";
const both=exact.parse(exact.stringify({x:collision,b:9007199254740993n}));
if(both.x!==collision||both.b!==9007199254740993n)throw Error("collision");
'''
    subprocess.run([node, "-e", js, str(WEB / "static/v4-exact-json.js")], check=True)


def test_graph_pair_uniqueness_citation_is_not_dropped():
    from algoxray.problem_engine_v3 import cite_graph_flags
    from algoxray.v4_draft_review import review_draft
    # Independently authored wording in the same input-language family.
    text = "Read a graph.\nInput\nEach pair is listed at most once. No edge connects a node with itself.\nOutput\nPrint the result."
    manifest = {"fields": [{"name": "edges", "kind": "edges", "min": 1, "max": 5, "simple": True}]}
    cited = cite_graph_flags(text, manifest, [])
    assert any(e["attribute"] == "simple" and "listed at most once" in e["quote"] for e in cited)
    assert "edges.simple" not in review_draft(text, manifest, cited, [])["uncited_attributes"]
    unsupported = "Read a graph.\nInput\nEach pair can be listed twice.\nOutput\nPrint the result."
    assert not cite_graph_flags(unsupported, manifest, [])


def test_catalog_never_resolves_a_package_under_another_problem_identity(tmp_path):
    from algoxray.v4_catalog import Catalog
    from algoxray.v4_contracts import PackageStore, digest
    store = PackageStore(tmp_path)
    catalog = Catalog(store)
    package = next(p for p in catalog._builtins() if p["manifest"]["id"] == "cf4a")
    key = digest(package)
    store.save(package)
    entry = {"key": key, "enabled": True, "version": 1, "prepared_key": "suite"}
    catalog._write({"cf580c": entry})
    with pytest.raises(ValueError, match="identity mismatch"):
        catalog.resolve("cf580c", key)
    with pytest.raises(ValueError, match="identity mismatch"):
        catalog.list()
    catalog._write({"cf580c": {**entry, "key": "other", "history": [entry]}})
    with pytest.raises(ValueError, match="identity mismatch"):
        catalog.resolve("cf580c", key, prepared_key="suite")


def test_compact_character_grid_round_trip_generation_and_reduction():
    from algoxray.v4_contracts import smaller
    from string import ascii_uppercase
    manifest = {**M, "fields": [
        {"name":"n","kind":"int","min":2,"max":50},
        {"name":"m","kind":"int","min":2,"max":50},
        {"name":"grid","kind":"matrix","rows_from":"n","cols_from":"m","min":0,"max":25,"alphabet":ascii_uppercase}],
        "lines":[["n","m"],["grid"]]}
    validate_manifest(manifest)
    raw = "3 4\nABCA\nXYZA\nZZZZ\n"
    case = parse_stdin(manifest, raw)
    assert case["grid"] == [[0,1,2,0],[23,24,25,0],[25,25,25,25]]
    assert serialize(manifest, case) == raw
    generated = list(generate(manifest, 17, 5))
    assert any(c["n"]==50 and c["m"]==50 for c in generated)
    assert all(parse_stdin(manifest,serialize(manifest,c))==c for c in generated)
    assert all(parse_stdin(manifest,serialize(manifest,c))==c for c in list(smaller(manifest,case))[:10])
    for invalid in ("2 2\nA B\nCC\n", "2 2\nAa\nBB\n", "2 2\nAAA\nBB\n", "2 2\nAA\n"):
        with pytest.raises(ValueError):
            parse_stdin(manifest, invalid)
    bad=copy.deepcopy(manifest); bad["fields"][-1]["max"]=26
    with pytest.raises(ValueError,match="Character matrix"):
        validate_manifest(bad)


def test_grid_schema_and_source_evidence():
    from algoxray.problem_engine_v3 import core_field_schema
    from algoxray.v4_draft_review import field_schema, review_draft
    from jsonschema import validate
    from string import ascii_uppercase
    grid={"name":"grid","kind":"matrix","rows_from":"n","cols_from":"m","min":0,"max":25,"alphabet":ascii_uppercase}
    validate(grid,core_field_schema())
    validate(grid,field_schema(2))
    text="Read n rows of m characters. Each character is an uppercase Latin letter."
    evidence=[{"field":"grid","attribute":a,"quote":q} for a,q in
              [("rows_from","n rows"),("cols_from","m characters"),("alphabet","uppercase Latin letter")]]
    review=review_draft(text,{"schema_version":2,"fields":[grid]},evidence,[])
    assert review["uncited_attributes"] == []


def test_adaptive_stop_requires_coverage_successful_stagnation_and_resolved_mutations():
    from algoxray.v4_preparation import adaptive_search_saturated, GENERATED_LEVELS
    args=dict(policy="model", mandatory_complete=True,
              coverage={level:True for level in GENERATED_LEVELS},
              mutants=[{"status":"KILLED_WRONG_ANSWER"}],
              decisions=[{"status":"executed","new_tests":0,"new_kills":0,"decision":{"tool":t}}
                         for t in ("boundary","hypothesis","targeted_case")],
              has_additional_tests=True)
    assert adaptive_search_saturated(**args)
    for changes in ({"policy":"fixed"}, {"mandatory_complete":False}, {"coverage":{}},
                    {"mutants":[{"status":"UNRESOLVED"}]}, {"has_additional_tests":False},
                    {"decisions":args["decisions"][:2]},
                    {"decisions":[{**d,"status":"rejected_or_unavailable"} for d in args["decisions"]]},
                    {"decisions":[{**d,"new_tests":1} for d in args["decisions"]]}):
        assert not adaptive_search_saturated(**{**args,**changes})
