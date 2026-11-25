"""Lazy Groq completion provider with a small, testable provider contract."""
from __future__ import annotations

import logging
import os
from typing import Any


logger = logging.getLogger(__name__)


class GroqProvider:
    """Provide ``complete(prompt)`` without importing or contacting Groq at import time."""

    def __init__(self, api_key: str | None = None, model: str = "qwen/qwen3.8-27b", temperature: float = 0.0, max_tokens: int = 512, client: Any = None):
        self.api_key = api_key or os.getenv("GROQ_API_KEY")
        self.model_name, self.temperature, self.max_tokens = model, temperature, max_tokens
        self._client = client
        self.last_error: str | None = None

    @staticmethod
    def _response_text(response: Any) -> str | None:
        choices = getattr(response, "choices", None) or []
        for choice in choices:
            message = getattr(choice, "message", None)
            content = getattr(message, "content", None)
            if isinstance(content, str) and content.strip():
                return content.strip()
            # Be permissive for SDK-compatible mapping mocks.
            if isinstance(message, dict) and isinstance(message.get("content"), str) and message["content"].strip():
                return message["content"].strip()
        return None

    def _client_or_error(self) -> Any | None:
        if self._client is not None:
            return self._client
        try:
            from groq import Groq
        except ImportError:
            self.last_error = "Groq SDK is not installed. Run: python -m pip install -r requirements.txt"
            logger.warning("Groq client initialization failed because the SDK is not installed.")
            return None
        # Cache the initialized SDK client: it owns a reusable HTTP connection pool.
        self._client = Groq(api_key=self.api_key)
        return self._client

    @staticmethod
    def _error_message(error: Exception) -> str:
        status = getattr(error, "status_code", None) or getattr(error, "status", None)
        name = type(error).__name__.casefold()
        if status == 401 or "authentication" in name:
            return "Groq authentication failed. Check GROQ_API_KEY."
        if status == 404 or "notfound" in name:
            return "Groq model was not found or is unavailable to this account. Check GROQ_MODEL."
        if status == 429 or "ratelimit" in name:
            return "Groq rate limit reached. Retry later or review account limits."
        if "timeout" in name or "timed out" in str(error).casefold():
            return "Groq request timed out. Retry the request."
        return f"Groq request failed ({type(error).__name__})."

    def complete(self, prompt: str) -> str | None:
        self.last_error = None
        if not isinstance(prompt, str) or not prompt.strip():
            self.last_error = "The provider received an empty prompt."
            return None
        if not self.api_key:
            self.last_error = "GROQ_API_KEY is not configured."
            return None
        client = self._client_or_error()
        if client is None:
            return None
        try:
            response = client.chat.completions.create(
                model=self.model_name,
                messages=[{"role": "user", "content": prompt}],
                temperature=self.temperature,
                max_tokens=self.max_tokens,
            )
            answer = self._response_text(response)
            if answer is None:
                self.last_error = "The configured Groq model returned no usable text."
            return answer
        except Exception as error:  # SDK errors vary between supported releases.
            self.last_error = self._error_message(error)
            logger.warning("Groq completion failed: %s", type(error).__name__)
            return None
