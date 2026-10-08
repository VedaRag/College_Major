"""Ranking-only reciprocal rank fusion."""
from __future__ import annotations

from dataclasses import replace
from typing import Iterable

from retrieval.schemas import RetrievalResult


# Fuse ranked result lists without comparing incompatible raw store scores.
def reciprocal_rank_fusion(result_lists: Iterable[Iterable[RetrievalResult]], k: int = 60) -> list[RetrievalResult]:
    scores, lookup = {}, {}
    for results in result_lists:
        for rank, result in enumerate(results, 1):
            if not result.chunk_id:
                continue
            scores[result.chunk_id] = scores.get(result.chunk_id, 0.0) + 1.0 / (k + rank)
            lookup.setdefault(result.chunk_id, result)
    return [replace(lookup[chunk_id], score=score, metadata={**lookup[chunk_id].metadata, "rrf_score": score}) for chunk_id, score in sorted(scores.items(), key=lambda item: item[1], reverse=True)]
