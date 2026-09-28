"""Bounded query rewriting; retry ownership remains in :class:`Retriever`."""

from __future__ import annotations

from collections.abc import Callable, Sequence
import inspect
import json
import re
from typing import Optional, Protocol

from .crag_evaluator import CRAGEvaluation
from .llm.qwen_openrouter import QwenOpenRouterProvider
from .models import RetrievalResult

RewriteProvider = Callable[..., Optional[str]]


class SupportsRewrite(Protocol):
    name: str

    def rewrite(self, query: str, evaluation: CRAGEvaluation | None, results: Sequence[RetrievalResult], attempt: int) -> Optional[str]: ...


class QwenRewriteProvider:
    """Ask Qwen for one evidence-aware recovery query, never an answer."""

    name = "qwen_openrouter"

    def __init__(self, llm: QwenOpenRouterProvider, *, max_snippets: int = 3, max_snippet_chars: int = 400):
        self.llm = llm
        self.max_snippets = max_snippets
        self.max_snippet_chars = max_snippet_chars

    def rewrite(self, query: str, evaluation: CRAGEvaluation | None, results: Sequence[RetrievalResult], attempt: int) -> Optional[str]:
        if evaluation is None:
            return None
        snippets = [result.text[: self.max_snippet_chars] for result in results[: self.max_snippets] if result.text]
        prompt = (
            "Rewrite one retrieval query for an Ayurveda knowledge-base after poor retrieval. Return only JSON "
            "in the form {\"query\": \"...\"}, or {\"query\": null} if no meaningful rewrite is possible. "
            "You are producing a search query, not an answer. Preserve the user's intent. Use the CRAG failure "
            "reason and retrieved snippets only when useful. Do not invent medical facts, unsupported Ayurvedic "
            "terminology, or force an out-of-domain question into Ayurveda.\n"
            f"Current query: {query!r}\nCRAG decision: {evaluation.decision}\nCRAG reason: {evaluation.reason}\n"
            f"Rewrite attempt: {attempt}\nRetrieved snippets: {json.dumps(snippets, ensure_ascii=False)}"
        )
        return _parse_single_query(self.llm.complete(prompt))


class QueryRewriter:
    def __init__(self, provider: RewriteProvider | SupportsRewrite | None = None):
        self.provider = provider

    def rewrite(self, query: str, evaluation: CRAGEvaluation | None = None, attempt: int = 0, results: Sequence[RetrievalResult] | None = None) -> Optional[str]:
        """Return one replacement query, or ``None`` when recovery is unavailable.

        Three-argument callables remain supported for existing integrations.
        """
        if not self.provider:
            return None
        evidence = results or ()
        try:
            provider = self.provider
            if hasattr(provider, "rewrite"):
                value = provider.rewrite(query, evaluation, evidence, attempt)
            elif _accepts_four_arguments(provider):
                value = provider(query, evaluation, evidence, attempt)
            else:
                value = provider(query, evaluation, attempt)
        except Exception:
            return None
        return _clean_distinct_query(value, query)


def _accepts_four_arguments(provider: RewriteProvider) -> bool:
    try:
        signature = inspect.signature(provider)
        return any(param.kind == param.VAR_POSITIONAL for param in signature.parameters.values()) or len(signature.parameters) >= 4
    except (TypeError, ValueError):
        return False


def _parse_single_query(value: str | None) -> Optional[str]:
    if not value:
        return None
    try:
        parsed = json.loads(value)
        if isinstance(parsed, dict):
            value = parsed.get("query")
    except json.JSONDecodeError:
        value = value.splitlines()[0].strip()
    return value.strip() if isinstance(value, str) else None


def _clean_distinct_query(value: object, original: str) -> Optional[str]:
    if not isinstance(value, str):
        return None
    clean = re.sub(r"\s+", " ", value).strip().strip('"')
    if not clean or clean.casefold() == original.casefold():
        return None
    return clean
