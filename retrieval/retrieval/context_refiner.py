"""Metadata-preserving final evidence selection."""
from __future__ import annotations

from typing import Iterable

from retrieval.schemas import RetrievalResult


class ContextRefiner:
    # Deduplicate chunk IDs while retaining the existing rank and evidence text.
    def refine(self, results: Iterable[RetrievalResult], limit: int) -> list[RetrievalResult]:
        selected, seen = [], set()
        for result in results:
            if result.chunk_id and result.chunk_id not in seen:
                selected.append(result)
                seen.add(result.chunk_id)
            if len(selected) >= limit:
                break
        return selected
