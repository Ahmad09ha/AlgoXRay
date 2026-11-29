"""Conservative trace comparison for structurally comparable executions.

Only complete traces with compatible AST statement shapes and frame/line
anchors are compared. Differences are observations, never causal proof.
Public evidence contains student anchors and names only, not private
reference locals, source, or event IDs.
"""
import ast
import math


SCOPE = "Bounded alignment of comparable statement shapes; different code or missing trace anchors may be incomparable. No root cause is established."


def _structure(source):
    tree = ast.parse(source)
    anchors = {}
    ambiguous = set()

    def walk(node, path=()):
        if isinstance(node, ast.stmt):
            line = node.lineno
            if line in anchors:
                ambiguous.add(line)
            anchors[line] = path
        if isinstance(node, ast.Constant):
            return ("Constant", type(node.value).__name__)
        for family in (ast.operator, ast.unaryop, ast.boolop, ast.cmpop):
            if isinstance(node, family):
                return (family.__name__,)
        if isinstance(node, ast.AST):
            return (type(node).__name__, tuple((key, walk(value, path + (key,))) for key, value in ast.iter_fields(node)))
        if isinstance(node, list):
            return tuple(walk(value, path + (i,)) for i, value in enumerate(node))
        return node
    shape = walk(tree)
    for line in ambiguous:
        anchors.pop(line, None)
    return shape, anchors


def _scalar(value):
    return (type(value) in (int, bool, str, type(None)) and (type(value) is not str or len(value) <= 256)
            or type(value) is float and math.isfinite(value))


def compare_traces(student_source, reference_source, student, reference):
    result = {"status": "incomparable", "aligned_events": 0, "scope": SCOPE, "causal_verified": False}
    if student.get("trace_status") != "complete" or reference.get("trace_status") != "complete":
        return {**result, "reason": "complete_traces_required"}
    try:
        left_shape, left_anchors = _structure(student_source)
        right_shape, right_anchors = _structure(reference_source)
    except (SyntaxError, ValueError, RecursionError):
        return {**result, "reason": "unsupported_source_structure"}
    if left_shape != right_shape:
        return {**result, "reason": "different_statement_structure"}
    left = [e for e in student.get("events", []) if e.get("kind") == "line"]
    right = [e for e in reference.get("events", []) if e.get("kind") == "line"]
    if not left or not right:
        return {**result, "reason": "line_events_unavailable"}
    frames, reverse = {}, {}
    compared = 0
    for a, b in zip(left, right):
        lp, rp = left_anchors.get(a.get("line")), right_anchors.get(b.get("line"))
        af, bf = a.get("frame_id"), b.get("frame_id")
        if (lp is None or rp is None or type(af) is not str or type(bf) is not str
                or type(a.get("event_id")) is not str or type(a.get("locals")) is not dict or type(b.get("locals")) is not dict):
            return {**result, "reason": "unsupported_trace_anchor"}
        if lp != rp or a.get("function") != b.get("function") or (af in frames and frames[af] != bf) or (bf in reverse and reverse[bf] != af):
            if not result["aligned_events"]:
                return {**result, "reason": "no_common_execution_prefix"}
            return {**result, "status": "observed_path_divergence", "student_line": a["line"], "student_event_id": a["event_id"]}
        frames[af], reverse[bf] = bf, af
        result["aligned_events"] += 1
        av, bv = a["locals"], b["locals"]
        names = [name for name in sorted(set(av) & set(bv)) if type(name) is str and _scalar(av[name]) and _scalar(bv[name])]
        compared += len(names)
        changed = [name for name in names if type(av[name]) is not type(bv[name]) or av[name] != bv[name]]
        if changed:
            return {**result, "status": "observed_scalar_divergence", "student_line": a["line"], "student_event_id": a["event_id"],
                    "shared_variables": changed[:8], "observation": "Recorded pre-line scalar states differ; the cause may precede this event."}
    if len(left) != len(right):
        return {**result, "status": "observed_path_divergence", "reason": "different_line_event_counts"}
    if not compared:
        return {**result, "reason": "no_comparable_scalar_snapshots"}
    return {**result, "status": "no_observed_divergence", "reason": "compared_scalar_prefix_only"}
