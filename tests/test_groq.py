import sys
from types import SimpleNamespace

from retrieval.config import Settings
from retrieval.dependencies import build_llm
from retrieval.llm.groq import GroqProvider


def _response(text):
    return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=text))])


def test_groq_provider_extracts_full_response_and_reuses_injected_client():
    calls = []

    class Completions:
        def create(self, **kwargs):
            calls.append(kwargs)
            return _response("A complete grounded answer.\n\nSecond paragraph.")

    client = SimpleNamespace(chat=SimpleNamespace(completions=Completions()))
    provider = GroqProvider(api_key="test-key", model="qwen/qwen3.8-27b", client=client, max_tokens=321)
    assert provider.complete("question") == "A complete grounded answer.\n\nSecond paragraph."
    assert calls[0]["model"] == "qwen/qwen3.8-27b"
    assert calls[0]["max_tokens"] == 321
    assert "test-key" not in str(calls)


def test_groq_provider_reports_missing_key_without_importing_sdk(monkeypatch):
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    provider = GroqProvider(api_key=None)
    assert provider.complete("question") is None
    assert provider.last_error == "GROQ_API_KEY is not configured."


def test_groq_provider_classifies_rate_limit_and_does_not_log_secret(caplog):
    class RateLimitError(Exception):
        status_code = 429

    class Completions:
        def create(self, **kwargs):
            raise RateLimitError("key=test-key")

    provider = GroqProvider(api_key="test-key", client=SimpleNamespace(chat=SimpleNamespace(completions=Completions())))
    assert provider.complete("question") is None
    assert provider.last_error == "Groq rate limit reached. Retry later or review account limits."
    assert "test-key" not in caplog.text


def test_groq_provider_constructs_one_sdk_client(monkeypatch):
    created = []

    class Completions:
        def create(self, **kwargs):
            return _response("ok")

    class Client:
        def __init__(self, api_key):
            created.append(api_key)
            self.chat = SimpleNamespace(completions=Completions())

    monkeypatch.setitem(sys.modules, "groq", SimpleNamespace(Groq=Client))
    provider = GroqProvider(api_key="test-key")
    assert provider.complete("one") == "ok"
    assert provider.complete("two") == "ok"
    assert created == ["test-key"]


def test_default_dependency_builder_selects_groq_not_gemini():
    provider = build_llm(Settings(groq_api_key="test-key"))
    assert isinstance(provider, GroqProvider)
    assert provider.model_name == "qwen/qwen3.8-27b"
