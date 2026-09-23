"""Configurable baseline CRAG decision layer."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal, Sequence

from .models import RetrievalResult

CRAGDecision = Literal["correct", "ambiguous", "incorrect"]


@dataclass(frozen=True)
class CRAGEvaluation:
    decision: CRAGDecision
    confidence: float
    reason: str


class CRAGEvaluator:
    def __init__(self, correct_threshold: float = 0.70, ambiguous_threshold: float = 0.40):
        if ambiguous_threshold > correct_threshold:
            raise ValueError("ambiguous_threshold must not exceed correct_threshold")
        self.correct_threshold = correct_threshold
        self.ambiguous_threshold = ambiguous_threshold

    def evaluate(self, query: str, results: Sequence[RetrievalResult]) -> CRAGEvaluation:
        if not results:
            return CRAGEvaluation("incorrect", 0.0, "No retrieved chunks are available.")
        score = float(results[0].score)
        if score >= self.correct_threshold:
            decision: CRAGDecision = "correct"
        elif score >= self.ambiguous_threshold:
            decision = "ambiguous"
        else:
            decision = "incorrect"
        return CRAGEvaluation(
            decision, score,
            "Baseline decision from the top reranker score; calibrate for production.",
        )
