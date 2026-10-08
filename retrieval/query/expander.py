"""Bounded, provider-based retrieval-query expansion."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Iterable

from retrieval.llm.qwen_openrouter import parse_json_response


class OriginalQueryProvider:
    # Return the input query as the mandatory first retrieval variant.
    def expand(self, query: str) -> list[str]:
        return [query]


class AyurvedaTerminologyProvider:
    # Load terminology from a configurable resource instead of code constants.
    def __init__(self, path: str | Path | None = None):
        path = path or Path(__file__).resolve().parents[2] / "data" / "ayurveda_terms.json"
        try:
            self.terms = json.loads(Path(path).read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            self.terms = {}

    # Generate term-substitution variants grounded in the configured resource.
    def expand(self, query: str) -> list[str]:
        variants = []
        for term, translations in self.terms.items():
            if term.casefold() in query.casefold() and isinstance(translations, list):
                variants.extend(query.replace(term, str(value)) for value in translations if str(value).strip())
        return variants


class QwenExpansionProvider:
    # Use an injected LLM to create concise search alternatives instead of answers.
    def __init__(self, llm: Any):
        self.llm = llm

    # Parse up to the requested number of LLM-generated retrieval queries.
    def expand(self, query: str) -> list[str]:
        prompt = "Return JSON array of up to two concise Ayurveda retrieval queries, never an answer. Preserve intent and do not invent facts. Query: " + json.dumps(query)
        try:
            response = parse_json_response(self.llm.complete(prompt))
            return [value.strip() for value in response if isinstance(value, str) and value.strip()] if isinstance(response, list) else []
        except (TypeError, ValueError):
            return []


class QueryExpander:
    # Compose providers while always preserving the original query first.
    def __init__(self, providers: Iterable[Any] | None = None, max_variants: int = 3):
        self.providers, self.max_variants = list(providers or [OriginalQueryProvider()]), max_variants

    # Produce unique bounded variants suitable for parallel retrieval.
    def expand(self, query: str) -> list[str]:
        variants, seen = [query], {query.casefold()}
        for provider in self.providers:
            for variant in provider.expand(query):
                clean = variant.strip()
                if clean and clean.casefold() not in seen:
                    variants.append(clean)
                    seen.add(clean.casefold())
                if len(variants) >= self.max_variants:
                    return variants
        return variants
