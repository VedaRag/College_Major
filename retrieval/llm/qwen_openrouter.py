"""Small, dependency-free OpenRouter client for Qwen retrieval helpers."""

from __future__ import annotations

from dataclasses import dataclass
import json
import os
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


@dataclass(frozen=True)
class OpenRouterQwenConfig:
    model: str = "qwen/qwen3.8-27b:free"
    api_key_env: str = "OPENROUTER_API_KEY"
    base_url: str = "https://openrouter.ai/api/v1/chat/completions"
    temperature: float = 0.1
    max_tokens: int = 300
    timeout_seconds: float = 20.0


class QwenOpenRouterProvider:
    """Return completion text; optional LLM failures never interrupt retrieval."""

    def __init__(self, config: OpenRouterQwenConfig | None = None):
        self.config = config or OpenRouterQwenConfig()

    def complete(self, prompt: str, *, max_tokens: int | None = None) -> str | None:
        api_key = os.getenv(self.config.api_key_env)
        if not api_key or not isinstance(prompt, str) or not prompt.strip():
            return None
        body = {"model": self.config.model, "messages": [{"role": "user", "content": prompt}], "temperature": self.config.temperature, "max_tokens": max_tokens or self.config.max_tokens}
        request = Request(self.config.base_url, data=json.dumps(body).encode("utf-8"), headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}, method="POST")
        try:
            with urlopen(request, timeout=self.config.timeout_seconds) as response:
                payload: dict[str, Any] = json.loads(response.read().decode("utf-8"))
        except (HTTPError, URLError, TimeoutError, OSError, UnicodeDecodeError, json.JSONDecodeError):
            # Includes rate limits and malformed upstream responses; never log credentials.
            return None
        try:
            content = payload["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError):
            return None
        return content.strip() if isinstance(content, str) and content.strip() else None
