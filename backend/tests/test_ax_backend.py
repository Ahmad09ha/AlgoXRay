"""AX issues 2026-12-02: backend checks."""
import pytest

from algoxray.v4_contracts import validate_package
from algoxray.v4_intake import prepare_problem
from test_mvp_intake import MANIFEST, STATEMENT


def test_one_input_with_two_cases_counts_as_two_known_checks():
    base = {"manifest": MANIFEST, "reference": "ref", "intake": prepare_problem("text", text=STATEMENT)["intake"]}
    two = {**base, "controls": [{"case": {"t": 2, "cases": [{"n": 1, "a": [2]}, {"n": 2, "a": [1, 3]}]}, "expected": "2\n4"}]}
    assert validate_package(two) == two
    one = {**base, "controls": [{"case": {"t": 1, "cases": [{"n": 1, "a": [2]}]}, "expected": "2"}]}
    with pytest.raises(ValueError, match="Supply 2"):
        validate_package(one)


TEAM = "t = int(input())\nans = 0\n\nfor _ in range(t):\n    a, b, c = map(int, input().split())\n\n    if a + b + c > 2:\n        ans += 1\n\nprint(ans)\n"
TEAM_MANIFEST = {"schema_version": 2, "fields": [{"name": x, "kind": "int", "min": 0, "max": 1} for x in "abc"],
                 "lines": [["a", "b", "c"]], "output": "tokens", "repeat": {"min": 1, "max": 1000}}


def test_complexity_of_a_multi_case_loop_is_linear_in_t():
    from algoxray.v4_block_complexity import analyze_blocks
    r = analyze_blocks(TEAM, TEAM_MANIFEST)
    module = next(b for b in r["blocks"] if b["kind"] == "module")
    loop = next(b for b in r["blocks"] if b["kind"] == "for")
    assert module["estimate"] == "O(t)" and loop["estimate"] == "O(t)"
    assert r["size_field"] == "t" and r["suggested_sizes"] == [10, 100, 1000] and r["reason"] is None


def test_complexity_explains_a_missing_size_axis_and_keeps_single_input_estimates():
    from algoxray.v4_block_complexity import analyze_blocks
    single = {"schema_version": 2, "fields": [{"name": "n", "kind": "int", "min": 1, "max": 50},
                                               {"name": "a", "kind": "ints", "min": 0, "max": 9, "length_from": "n"}],
              "lines": [["n"], ["a"]], "output": "tokens"}
    r = analyze_blocks("n = int(input())\na = list(map(int, input().split()))\nfor x in a:\n    print(x)\n", single)
    assert next(b for b in r["blocks"] if b["kind"] == "module")["estimate"] == "O(n)"
    assert r["suggested_sizes"] == [10] and r["size_field"] == "n"
    r = analyze_blocks("import sys\ndata = sys.stdin.read().split()\nprint(len(data))\n", single)
    assert r["size_field"] is None and r["reason"] == "no_size_axis"


def _gemini(monkeypatch, tmp_path, replies):
    import io
    import json
    import urllib.error
    from algoxray import v4_gemini as g
    monkeypatch.setattr(g, "get_key", lambda: "dummy-not-a-secret")
    sent = []

    class Response:
        def __init__(self, body): self.body = body
        def __enter__(self): return self
        def __exit__(self, *args): pass
        def read(self, *args): return self.body

    class Opener:
        def open(self, request, timeout):
            sent.append(json.loads(request.data))
            code, body = replies.pop(0)
            if code != 200:
                raise urllib.error.HTTPError(request.full_url, code, "x", {}, io.BytesIO(json.dumps(body).encode()))
            return Response(json.dumps(body).encode())
    monkeypatch.setattr(g.urllib.request, "build_opener", lambda *a: Opener())
    return g.GeminiProvider(ledger=g.Ledger(tmp_path / "quota.db")), sent


SCHEMA = {"type": "object", "properties": {"answer": {"type": "integer"}}, "required": ["answer"], "additionalProperties": False}
GOOD = {"candidates": [{"finishReason": "STOP", "content": {"parts": [{"text": '{"answer": 3}'}]}}]}


def test_gemini_schema_refusal_is_retried_once_without_the_api_schema(monkeypatch, tmp_path):
    refusal = {"error": {"code": 400, "message": "The specified schema produces a constraint that has too many states for serving."}}
    provider, sent = _gemini(monkeypatch, tmp_path, [(400, refusal), (200, GOOD)])
    assert provider.propose("diagnosis", {}, SCHEMA) == {"answer": 3}
    assert "responseJsonSchema" in sent[0]["generationConfig"] and "responseJsonSchema" not in sent[1]["generationConfig"]
    assert provider.usage["schema_fallback"] is True


def test_gemini_other_400_reports_googles_reason(monkeypatch, tmp_path):
    from algoxray.v4_provider import ProviderError
    provider, sent = _gemini(monkeypatch, tmp_path, [(400, {"error": {"message": "Request contains an invalid argument."}})])
    with pytest.raises(ProviderError, match="gemini_invalid_request: Request contains an invalid argument."):
        provider.propose("diagnosis", {}, SCHEMA)
    assert len(sent) == 1
