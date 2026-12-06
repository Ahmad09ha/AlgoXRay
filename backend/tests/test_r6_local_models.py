import json
import pytest
from algoxray.v4_provider import OllamaProvider, ProviderError, LOCAL_MODELS, DEFAULT_LOCAL_MODEL


def capture(monkeypatch):
    captured = []

    class Response:
        def __enter__(self): return self
        def __exit__(self, *args): return False
        def read(self, *args): return json.dumps({"done": True, "message": {"content": "{}"}}).encode()

    class Opener:
        def open(self, request, **kwargs):
            captured.append(json.loads(request.data)); return Response()

    monkeypatch.setattr("urllib.request.build_opener", lambda *args: Opener())
    return captured


def test_qwen35_is_selectable_and_answers_without_hidden_reasoning(monkeypatch):
    captured = capture(monkeypatch)
    OllamaProvider(model="qwen3.5:9b").propose("diagnosis", {"x": 1}, {"type": "object"})
    assert captured[0]["model"] == "qwen3.5:9b" and captured[0]["think"] is False
    assert "keep_alive" not in captured[0]


def test_default_model_request_is_unchanged(monkeypatch):
    captured = capture(monkeypatch)
    OllamaProvider().propose("diagnosis", {"x": 1}, {"type": "object"})
    assert captured[0]["model"] == DEFAULT_LOCAL_MODEL and "think" not in captured[0] and captured[0]["keep_alive"] == -1


def test_unlisted_local_model_is_refused():
    assert "qwen3.5:9b" in LOCAL_MODELS
    with pytest.raises(ProviderError, match="unsupported_local_model"):
        OllamaProvider(model="llama3:8b").propose("diagnosis", {}, {"type": "object"})


def test_provider_for_routes_qwen35_to_ollama():
    from algoxray.v4_gemini import provider_for
    p = provider_for("qwen3.5:9b")
    assert isinstance(p, OllamaProvider) and p.model == "qwen3.5:9b"
