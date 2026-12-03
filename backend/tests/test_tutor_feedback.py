"""The model-hint gate keeps its rules and now says exactly what to fix on the next attempt."""
import pytest

from algoxray.learning_hints import schema_for, validate_plan

SOURCE = "n = 1\nd = 1\na = [0]\nx = 2\nans = float(a[0])\nprint(ans)\n"
CONTEXT = {"events": [{"event_id": "E5", "line": 5, "kind": "line", "locals": {"n": 1, "d": 1}}],
           "diagram_choices": [], "student_status": "ok"}
SCHEMA = schema_for({}, CONTEXT)


def proposal(category="boundary", facts=None, line=5):
    return {"category": category, "hypotheses": [{"text": "t", "line": line, "event_ids": ["E5"]}],
            "facts": facts or [{"event_id": "E5", "variable": "n", "value": 1}], "candidate_id": "none"}


def test_valid_proposal_still_passes():
    h, facts = validate_plan(proposal(), CONTEXT, SOURCE, SCHEMA)
    assert h["line"] == 5 and facts[0]["status"] == "matches_recorded_snapshot"


def test_exception_category_needs_an_exception():
    with pytest.raises(ValueError, match="raised no exception"):
        validate_plan(proposal("exception"), CONTEXT, SOURCE, SCHEMA)
    raised = {**CONTEXT, "student_status": "exception"}
    validate_plan(proposal("exception"), raised, SOURCE, SCHEMA)


def test_unrecorded_fact_is_named_in_the_feedback():
    facts = [{"event_id": "E5", "variable": "n", "value": 1}, {"event_id": "E5", "variable": "a", "value": "[0]"}]
    with pytest.raises(ValueError, match=r'a="\[0\]" at E5.*lists, expressions'):
        validate_plan(proposal(facts=facts), CONTEXT, SOURCE, SCHEMA)
    with pytest.raises(ValueError, match="n=2 at E5"):
        validate_plan(proposal(facts=[{"event_id": "E5", "variable": "n", "value": 2}]), CONTEXT, SOURCE, SCHEMA)
