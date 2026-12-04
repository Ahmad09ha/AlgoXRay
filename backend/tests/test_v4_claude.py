"""AX-R3-007: Claude adapter for understanding, offline (mock transport only)."""
import json
import httpx
import pytest
from algoxray import v4_claude as c
from algoxray.v4_gemini import provider_for,Ledger
from algoxray.v4_provider import ProviderError


def mocked(monkeypatch,handler):
    monkeypatch.setattr(c,"get_key",lambda:"dummy")
    client=httpx.Client
    monkeypatch.setattr(c.httpx,"Client",lambda **kw:client(transport=httpx.MockTransport(handler),**kw))


def reply(text,stop="end_turn",model=c.MODEL,status=200):
    return httpx.Response(status,json={"model":model,"stop_reason":stop,"content":[{"type":"text","text":text}],
                                       "usage":{"input_tokens":7,"output_tokens":3}})


def test_consent_required():
    with pytest.raises(ProviderError,match="consent"):provider_for(c.MODEL)
    assert provider_for(c.MODEL,True).model==c.MODEL


def test_transport_headers_and_payload(monkeypatch,tmp_path):
    def handler(req):
        assert str(req.url)==c.URL
        assert req.headers["x-api-key"]=="dummy" and req.headers["anthropic-version"]==c.API_VERSION
        p=json.loads(req.content)
        assert p["model"]==c.MODEL and p["temperature"]==0 and "untrusted data" in p["system"]
        assert json.loads(p["messages"][0]["content"])["task"]=="contract_draft"
        return reply(json.dumps({"answer":3}))
    mocked(monkeypatch,handler)
    p=c.ClaudeProvider(ledger=Ledger(tmp_path/"budget.db"))
    assert p.propose("contract_draft",{},{"type":"object"})=={"answer":3}
    assert p.usage["total_tokens"]==10


def test_fenced_json_is_accepted(monkeypatch,tmp_path):
    mocked(monkeypatch,lambda req:reply("```json\n{\"answer\": 4}\n```"))
    assert c.ClaudeProvider(ledger=Ledger(tmp_path/"b.db")).propose("diagnosis",{},{"type":"object"})=={"answer":4}


@pytest.mark.parametrize("response,code",[
    (lambda req:reply("{}",stop="refusal"),"claude_refusal"),
    (lambda req:reply("{\"a\":1",stop="max_tokens"),"claude_incomplete_response"),
    (lambda req:reply("{}",model="claude-other"),"unexpected_model"),
    (lambda req:reply("not json"),"invalid_model_json"),
    (lambda req:httpx.Response(529,json={}),"claude_overloaded"),
    (lambda req:httpx.Response(401,json={}),"claude_auth_error"),
])
def test_failures_are_named(monkeypatch,tmp_path,response,code):
    mocked(monkeypatch,response)
    with pytest.raises(ProviderError,match=code):
        c.ClaudeProvider(ledger=Ledger(tmp_path/"b.db")).propose("diagnosis",{},{"type":"object"})


def test_missing_key_and_unknown_task(monkeypatch,tmp_path):
    monkeypatch.setattr(c,"get_key",lambda:None)
    with pytest.raises(ProviderError,match="claude_key_missing"):
        c.ClaudeProvider(ledger=Ledger(tmp_path/"b.db")).propose("diagnosis",{},{"type":"object"})
    with pytest.raises(ProviderError,match="unsupported_model_or_task"):
        c.ClaudeProvider(ledger=Ledger(tmp_path/"b.db")).propose("free_chat",{},{"type":"object"})


def test_daily_cap_is_local(monkeypatch,tmp_path):
    mocked(monkeypatch,lambda req:reply("{}"))
    p=c.ClaudeProvider(ledger=Ledger(tmp_path/"b.db"))
    t=1_000_000.0
    for i in range(20):p.ledger.reserve(c.MODEL,now=t+i*61)
    monkeypatch.setattr("algoxray.v4_gemini.time.time",lambda:t+20*61)
    with pytest.raises(ProviderError,match="budget_exhausted"):p.propose("diagnosis",{},{"type":"object"})
