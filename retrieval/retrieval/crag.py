"""Engineering-threshold CRAG-style retrieval evaluation."""
from __future__ import annotations

from typing import Sequence

from retrieval.schemas import CRAGEvaluation, RetrievalResult


class CRAGEvaluator:
    # Configure engineering thresholds that evaluation data can later tune.
    def __init__(self, correct_threshold: float = 0.80, ambiguous_threshold: float = 0.40):
        if not 0 <= ambiguous_threshold <= correct_threshold <= 1:
            raise ValueError("CRAG thresholds must satisfy 0 <= ambiguous <= correct <= 1")
        self.correct_threshold, self.ambiguous_threshold = correct_threshold, ambiguous_threshold

    # Classify reranked evidence from the top normalized relevance score.
    def evaluate(self, query: str, results: Sequence[RetrievalResult]) -> CRAGEvaluation:
        score = float(results[0].metadata.get("reranker_score", results[0].score)) if results else 0.0
        decision = "correct" if score >= self.correct_threshold else "ambiguous" if score >= self.ambiguous_threshold else "incorrect"
        reason = "Top normalized reranker score meets the configured engineering threshold." if results else "No reranked candidates were returned."
        return CRAGEvaluation(decision, score, reason)
