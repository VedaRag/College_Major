"""Small parsing helpers shared by language-model-backed retrieval stages."""
from __future__ import annotations

import json
import re


# Parse raw or Markdown-fenced JSON returned by an LLM without raising.
def parse_json_response(value: object) -> object | None:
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
