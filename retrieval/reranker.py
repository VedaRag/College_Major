"""Cross-encoder reranking with optional dependency injection."""

from __future__ import annotations

from dataclasses import replace
from typing import Any, Optional

from .models import RetrievalResult


class Reranker:
    def __init__(self, model_name: Optional[str] = None, model: Any = None):
        if model is None and not model_name:
            raise ValueError("provide a cross-encoder model or a model_name")
        self.model_name = model_name
        self._model = model

    @property
    def model(self) -> Any:
        if self._model is None:
            try:
                from sentence_transformers import CrossEncoder
            except ImportError as error:
                raise ImportError("Install sentence-transformers or inject a cross-encoder model.") from error
            self._model = CrossEncoder(self.model_name)
        return self._model

    def rerank(self, query: str, results: list[RetrievalResult], top_k: int = 10) -> list[RetrievalResult]:
        if not results or top_k <= 0:
            return []
        scores = self.model.predict([(query, result.text) for result in results])
        reranked = [replace(result, score=float(score)) for result, score in zip(results, scores)]
        return sorted(reranked, key=lambda result: result.score, reverse=True)[:top_k]
