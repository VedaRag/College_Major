"""Ranking-only reciprocal rank fusion."""
from __future__ import annotations

from dataclasses import replace
import math
from typing import Iterable, Sequence

from retrieval.schemas import RetrievalResult


# Fuse ranked result lists without comparing incompatible raw store scores.
def reciprocal_rank_fusion(
    result_lists: Iterable[Iterable[RetrievalResult]], k: int = 60, weights: Sequence[float] | None = None
) -> list[RetrievalResult]:
    if not isinstance(k, int) or k <= 0:
        raise ValueError("RRF k must be a positive integer")
    scores, lookup = {}, {}
    lists = list(result_lists)
    if weights is not None and len(weights) != len(lists):
        raise ValueError("RRF weights must match the number of result lists")
    normalized_weights = [1.0] * len(lists) if weights is None else [float(value) for value in weights]
    if any(not math.isfinite(weight) or weight < 0 for weight in normalized_weights):
        raise ValueError("RRF weights must be finite and non-negative")
    for list_index, results in enumerate(lists):
        weight = normalized_weights[list_index]
        seen_in_list = set()
        for rank, result in enumerate(results, 1):
            if not result.chunk_id or result.chunk_id in seen_in_list:
                continue
            seen_in_list.add(result.chunk_id)
            scores[result.chunk_id] = scores.get(result.chunk_id, 0.0) + weight / (k + rank)
            existing = lookup.get(result.chunk_id)
            origin = (result.metadata or {}).get("retrieval_origin")
            if existing is None:
                lookup[result.chunk_id] = replace(
                    result,
                    metadata={**(result.metadata or {}), "retrieval_origins": [origin] if origin else []},
                )
            elif origin:
                origins = existing.metadata.get("retrieval_origins", [])
                if origin not in origins:
                    lookup[result.chunk_id] = replace(existing, metadata={**existing.metadata, "retrieval_origins": [*origins, origin]})
    ranked_ids = sorted(scores, key=lambda chunk_id: (-scores[chunk_id], chunk_id))
    return [replace(lookup[chunk_id], score=scores[chunk_id], metadata={**lookup[chunk_id].metadata, "rrf_score": scores[chunk_id]}) for chunk_id in ranked_ids]
