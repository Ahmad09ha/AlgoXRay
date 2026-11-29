"""The understanding stage gives each call the provider's declared time; the local default is unchanged."""
import pytest

import algoxray.problem_engine_v3 as engine
from algoxray.v4_provider import ProviderError

STATEMENT = "Sum\nInput\nThe only line contains an integer n (1 ≤ n ≤ 10).\nOutput\nPrint n.\n"
INTAKE = {"samples": [{"stdin": "3", "stdout": "3"}]}


class Local:
    def propose(self, task, data, schema):
        raise ProviderError("local_model_unavailable")


class Cloud(Local):
    call_seconds = 95


@pytest.mark.parametrize("provider,expected", [(Local(), 55), (Cloud(), 95)])
def test_each_call_gets_the_providers_time(monkeypatch, provider, expected):
    seen = []

    def capture(provider, task, data, schema, cancel=None, deadline=105):
        seen.append(deadline)
        raise ProviderError("local_model_unavailable")

    monkeypatch.setattr(engine, "bounded_propose", capture)
    try:  # a recognized statement may still fall back to its source draft
        engine.understand(STATEMENT, engine.prepare_problem("text", text=STATEMENT)["intake"], provider)
    except engine.CompileError:
        pass
    assert seen and max(seen) <= expected and max(seen) > expected - 2


def test_cloud_adapters_declare_their_http_timeout_plus_headroom():
    from algoxray.v4_gemini import GeminiProvider
    from algoxray.v4_groq import GroqProvider
    from algoxray.v4_openrouter import OpenRouterProvider
    from algoxray.v4_qwen_cloud import QwenCloudProvider
    for adapter in (GeminiProvider("gemini-3.8-flash"), GroqProvider(), OpenRouterProvider(), QwenCloudProvider()):
        assert adapter.call_seconds == adapter.timeout + 5 == 95
    from algoxray.v4_provider import OllamaProvider
    assert not hasattr(OllamaProvider(), "call_seconds")
