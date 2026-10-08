"""Lazy OpenRouter Qwen provider using LangChain's ChatOpenAI adapter."""
from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class OpenRouterQwenConfig:
    model: str = "qwen/qwen3.8-27b:free"
    api_key_env: str = "OPENROUTER_API_KEY"
    base_url: str = "https://openrouter.ai/api/v1"
    temperature: float = 0.0
    max_tokens: int = 512
    timeout_seconds: float = 20.0


def parse_json_response(value: object) -> object | None:
    """Parse raw or Markdown-fenced JSON returned by an LLM without raising."""
    if not isinstance(value, str):
        return None
    text = value.strip()
    fenced = re.fullmatch(r"```(?:json)?\s*(.*?)\s*```", text, flags=re.IGNORECASE | re.DOTALL)
    if text.startswith("```"):
        if fenced is None:
            return None
        text = fenced.group(1).strip()
    try:
        return json.loads(text)
    except (TypeError, ValueError, json.JSONDecodeError):
        return None


class QwenOpenRouterProvider:
    # Store OpenRouter configuration without requiring credentials or network access.
    def __init__(self, api_key: str | None = None, base_url: str = "https://openrouter.ai/api/v1", model: str = "qwen/qwen3.8-27b:free", temperature: float = 0.0, max_tokens: int = 512, timeout: float = 20.0, client: Any = None, config: OpenRouterQwenConfig | None = None):
        if config:
            api_key, base_url, model, temperature, max_tokens, timeout = api_key or os.getenv(config.api_key_env), config.base_url, config.model, config.temperature, config.max_tokens, config.timeout_seconds
        self.api_key, self.base_url, self.model_name, self.temperature, self.max_tokens, self.timeout, self._client = api_key or os.getenv("OPENROUTER_API_KEY"), base_url.rstrip("/"), model, temperature, max_tokens, timeout, client

    # Lazily construct the OpenAI-compatible LangChain chat adapter.
    @property
    def client(self) -> Any:
        if self._client is None:
            if not self.api_key:
                return None
            from langchain_openai import ChatOpenAI
            self._client = ChatOpenAI(api_key=self.api_key, base_url=self.base_url, model=self.model_name, temperature=self.temperature, max_tokens=self.max_tokens, timeout=self.timeout)
        return self._client

    # Return completion text while treating provider failures as unavailable.
    def complete(self, prompt: str) -> str | None:
        if not prompt.strip() or self.client is None:
            return None
        try:
            message = self.client.invoke(prompt)
            content = getattr(message, "content", message)
            return content.strip() if isinstance(content, str) and content.strip() else None
        except Exception:
            return None
