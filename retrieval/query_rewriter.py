"""Bounded-query-rewrite extension point; retry ownership belongs to Retriever."""

from __future__ import annotations

from collections.abc import Callable
from typing import Optional

from .crag_evaluator import CRAGEvaluation

RewriteProvider = Callable[[str, CRAGEvaluation | None, int], Optional[str]]


class QueryRewriter:
    def __init__(self, provider: RewriteProvider | None = None):
        self.provider = provider

    def rewrite(self, query: str, evaluation: CRAGEvaluation | None = None, attempt: int = 0) -> Optional[str]:
        """Return a replacement query, or ``None`` when no rewrite is available."""
        return self.provider(query, evaluation, attempt) if self.provider else None
