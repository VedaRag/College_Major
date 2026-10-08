"""Lazy FlagEmbedding multilingual reranking adapter."""
from __future__ import annotations

from dataclasses import replace
import math
from typing import Any, Sequence

from retrieval.schemas import RetrievalResult


class BGEReranker:
    # Store reranker configuration without importing or downloading the model.
    def __init__(self, model_name: str = "BAAI/bge-reranker-v2-m3", device: str = "auto", batch_size: int = 16, model: Any = None):
        self.model_name, self.device, self.batch_size, self._model = model_name, device, batch_size, model

    # Resolve auto safely so CPU-only hosts never attempt FP16 inference.
    @property
    def resolved_device(self) -> str:
        if self.device != "auto":
            return self.device
        try:
            import torch
            return "cuda" if torch.cuda.is_available() else "cpu"
        except ImportError:
            return "cpu"

    # Lazily load FlagEmbedding's multilingual flag reranker.
    @property
    def model(self) -> Any:
        if self._model is None:
            from FlagEmbedding import FlagReranker
            device = self.resolved_device
            try:
                self._model = FlagReranker(self.model_name, use_fp16=device == "cuda", devices=device)
            except TypeError:  # Compatibility with older FlagEmbedding releases.
                self._model = FlagReranker(self.model_name, use_fp16=device == "cuda")
        return self._model

    # Rerank candidates and retain their independent RRF scores.
    def rerank(self, query: str, results: Sequence[RetrievalResult], top_k: int) -> list[RetrievalResult]:
        if not results:
            return []
        pairs = [[query, result.text] for result in results]
        try:
            scores = self.model.compute_score(pairs, normalize=True, batch_size=self.batch_size)
        except TypeError:
            scores = self.model.compute_score(pairs)
        if not isinstance(scores, list):
            scores = [scores]
        ranked = []
        for result, score in zip(results, scores):
            normalized = float(score)
            if normalized < 0.0 or normalized > 1.0:
                normalized = 1.0 / (1.0 + math.exp(-normalized))
            ranked.append(replace(result, score=normalized, metadata={**result.metadata, "rrf_score": result.metadata.get("rrf_score", result.score), "reranker_score": normalized}))
        return sorted(ranked, key=lambda item: item.score, reverse=True)[:top_k]
