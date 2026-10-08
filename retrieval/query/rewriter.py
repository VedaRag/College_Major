"""Evidence-aware single-query rewriting."""
from __future__ import annotations

import json
from typing import Any, Sequence

from retrieval.schemas import CRAGEvaluation, RetrievalResult
from retrieval.llm.qwen_openrouter import parse_json_response


class QueryRewriter:
    # Receive an optional injectable LLM completion provider.
    def __init__(self, llm: Any = None):
        self.llm = llm

    # Return one concise revised retrieval query or no rewrite.
    def rewrite(self, query: str, evaluation: CRAGEvaluation, results: Sequence[RetrievalResult], attempt: int) -> str | None:
        if self.llm is None:
            return None
        snippets = [result.text[:400] for result in results[:3]]
        prompt = "Return JSON object {\"query\": string|null} for one improved Ayurveda retrieval query, never an answer. Preserve intent; do not invent facts. Current query: " + json.dumps(query) + "; CRAG reason: " + json.dumps(evaluation.reason) + "; snippets: " + json.dumps(snippets) + "; attempt: " + str(attempt)
        try:
            response = parse_json_response(self.llm.complete(prompt))
            candidate = response.get("query") if isinstance(response, dict) else None
            return candidate.strip() if isinstance(candidate, str) and candidate.strip() and candidate.casefold() != query.casefold() else None
        except (TypeError, ValueError):
            return None
