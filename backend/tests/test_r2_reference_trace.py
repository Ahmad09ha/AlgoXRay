"""AX-R2-001: a reference that only fails while it is traced must not erase a verified student failure."""
from algoxray.v4_engine import analyze_package

M = {"id": "square", "title": "Square", "statement": "Print n*n.",
     "fields": [{"name": "n", "kind": "int", "min": 1, "max": 50}], "lines": [["n"]], "output": "tokens"}
P = {"manifest": M, "reference": "reference", "controls": [{"case": {"n": 2}, "expected": "4"}, {"case": {"n": 5}, "expected": "25"}]}
CRASH = {"status": "exception", "detail": "IndexError", "stdout": "", "events": [],
         "failure_location": {"line": 3, "function": "<module>"}}


def runner(traced_reference, plain_reference="ok"):
    calls = []

    def run(src, stdin, trace_limit=0, **kwargs):
        calls.append((src, trace_limit))
        n = int(stdin.split()[0])
        if src == "reference":
            status = traced_reference if trace_limit else plain_reference
            return {"status": "ok", "stdout": str(n * n) + "\n", "events": []} if status == "ok" else {"status": status}
        return dict(CRASH)
    return run, calls


def test_traced_reference_timeout_keeps_the_runtime_error_verdict():
    run, calls = runner("timeout")
    report = analyze_package(P, "student", case={"n": 3}, run=run, reduce_calls=0)
    assert report["status"] == "observed_mismatch"
    witness = report["witness"]
    assert witness["kind"] == "exception" and witness["student"]["detail"] == "IndexError"
    assert witness["reference"]["stdout"] == "9\n" and witness["reference"]["reference_trace"] == "over_worker_limit_timeout"
    assert ("reference", 0) in calls and ("reference", 128) in calls


def test_reference_that_fails_without_tracing_is_still_no_verdict():
    run, _ = runner("timeout", plain_reference="timeout")
    assert analyze_package(P, "student", case={"n": 3}, run=run, reduce_calls=0)["status"] == "oracle_unavailable"


def test_traced_reference_output_limit_also_falls_back():
    run, _ = runner("output_limit")
    report = analyze_package(P, "student", case={"n": 4}, run=run, reduce_calls=0)
    assert report["status"] == "observed_mismatch" and report["witness"]["reference"]["stdout"] == "16\n"


def test_student_trace_over_the_limit_uses_the_plain_run():
    """On a huge witness the traced student run times out; the plain run still shows the same crash."""
    def run(src, stdin, trace_limit=0, **kwargs):
        n = int(stdin.split()[0])
        if src == "reference":
            return {"status": "ok", "stdout": str(n * n) + "\n", "events": []}
        return {"status": "timeout"} if trace_limit else dict(CRASH)
    report = analyze_package(P, "student", case={"n": 3}, run=run, reduce_calls=0)
    assert report["status"] == "observed_mismatch"
    assert report["witness"]["kind"] == "exception"
    assert report["witness"]["student"]["student_trace"] == "over_worker_limit_timeout"


def test_a_real_timeout_is_still_a_timeout():
    def run(src, stdin, trace_limit=0, **kwargs):
        n = int(stdin.split()[0])
        if src == "reference":
            return {"status": "ok", "stdout": str(n * n) + "\n", "events": []}
        return {"status": "timeout"}
    report = analyze_package(P, "student", case={"n": 3}, run=run, reduce_calls=0)
    assert report["status"] != "observed_mismatch" or report["witness"]["kind"] != "exception"


def test_shrinking_a_big_tree_skips_vertex_cuts_the_edges_forbid(monkeypatch):
    """The 41668-vertex witness spent ~20 s validating cuts that left edges pointing past n."""
    from algoxray import v4_shrinking
    m = {"id": "tree", "title": "Tree", "statement": "x", "output": "tokens", "schema_version": 2,
         "fields": [{"name": "n", "kind": "int", "min": 2, "max": 5000},
                    {"name": "cats", "kind": "ints", "min": 0, "max": 1, "length_from": "n"},
                    {"name": "edges", "kind": "edges", "min": 1, "max": 5000, "vertices_from": "n", "tree": True}],
         "lines": [["n"], ["cats"], ["edges"]]}
    n = 3000
    case = {"n": n, "cats": [0] * n, "edges": [[i, i + 1] for i in range(1, n)]}
    calls = []
    real = v4_shrinking.serialize
    monkeypatch.setattr(v4_shrinking, "serialize", lambda *a, **k: calls.append(1) or real(*a, **k))
    remaining = list(v4_shrinking.candidates(m, case))
    # Every vertex cut leaves an edge endpoint above n or a per-vertex list of the wrong length:
    # none is valid, and none of the n-length windows is validated any more.
    assert remaining == [] and len(calls) <= 12
