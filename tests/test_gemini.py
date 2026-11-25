"""Compatibility check for the retired Gemini test path.

The shipped application configures GroqProvider only (GROQ_API_KEY, Groq
dependency, and build_llm); there is no Gemini setting or SDK dependency. Keep
this test module to make that provider choice explicit instead of importing a
nonexistent and unconfigured Gemini integration.
"""

from retrieval.llm import GroqProvider


def test_current_llm_package_exposes_configured_groq_provider(monkeypatch):
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    provider = GroqProvider(api_key=None)
    assert provider.complete("question") is None
    assert provider.last_error == "GROQ_API_KEY is not configured."
