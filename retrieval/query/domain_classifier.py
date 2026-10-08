"""Injectable Ayurveda-domain classifier with a safe unavailable fallback."""
from __future__ import annotations

import json
from typing import Any

from retrieval.schemas import DomainEvaluation
from retrieval.llm.qwen_openrouter import parse_json_response


class DomainClassifier:
    # Accept an optional LLM provider and retain a deterministic safety fallback.
    def __init__(self, llm: Any = None):
        self.llm = llm

    # Classify a query without allowing failed LLM output to imply in-domain certainty.
    def classify(self, query: str) -> DomainEvaluation:
        if self.llm is not None:
            try:
                value = self.llm.complete("Classify this query for an Ayurveda corpus. Return JSON with decision: in_scope, out_of_scope, or ambiguous_query; and reason. Query: " + json.dumps(query))
                parsed = parse_json_response(value)
                if isinstance(parsed, dict) and parsed.get("decision") in {"in_scope", "out_of_scope", "ambiguous_query"}:
                    return DomainEvaluation(parsed["decision"], str(parsed.get("reason") or "LLM classification."))
            except (TypeError, ValueError, json.JSONDecodeError):
                return DomainEvaluation("ambiguous_query", "Domain classifier unavailable; retrieval proceeds cautiously.")
        terms = ("ayurveda", "ayurvedic", "jvara", "chikitsa", "dosha", "vata", "pitta", "kapha", "agni", "herb", "fever", "cough")
        external = ("prime minister", "election", "stock", "football", "cricket", "weather")
        if any(term in query for term in external) and not any(term in query for term in terms):
            return DomainEvaluation("out_of_scope", "Query is unrelated to the Ayurveda corpus.")
        if any(term in query for term in terms):
            return DomainEvaluation("ambiguous_query" if len(query.split()) <= 2 else "in_scope", "Rule-based Ayurveda terminology match.")
        return DomainEvaluation("ambiguous_query", "No reliable domain classification is available.")
