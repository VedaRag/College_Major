"""Final context cleanup that does not discard chunk metadata."""

from __future__ import annotations

from collections.abc import Iterable

from .models import RetrievalResult


class ContextRefiner:
    def refine(self, results: Iterable[RetrievalResult], limit: int | None = None) -> list[RetrievalResult]:
        seen: set[str] = set()
        refined: list[RetrievalResult] = []
        for result in results:
            if not result.chunk_id or result.chunk_id in seen:
                continue
            seen.add(result.chunk_id)
            refined.append(result)
            if limit is not None and len(refined) >= limit:
                break
        return refined
