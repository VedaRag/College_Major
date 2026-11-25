"""Metadata-preserving final evidence selection."""
from __future__ import annotations

import re
from typing import Iterable

from retrieval.schemas import RetrievalResult


class ContextRefiner:
    _TOKEN = re.compile(r"[\w\u0900-\u097f]+", re.UNICODE)
    _COMMON = {"the", "and", "for", "with", "that", "this", "from", "into", "are", "was", "were", "have", "has", "had", "will", "shall", "also", "their", "there", "which", "about"}

    def __init__(self, near_duplicate_threshold: float = 0.85, relative_reranker_floor: float = 0.5):
        self.near_duplicate_threshold = near_duplicate_threshold
        self.relative_reranker_floor = relative_reranker_floor
        self.last_report: dict[str, object] = {"exact_duplicates": 0, "near_duplicates": 0, "low_score_excluded": 0, "selected": 0}

    @classmethod
    def _terms(cls, text: str) -> set[str]:
        return {token.casefold() for token in cls._TOKEN.findall(text) if len(token) > 2 and token.casefold() not in cls._COMMON}

    # Deduplicate IDs and highly overlapping chunks from the same source.
    def refine(self, results: Iterable[RetrievalResult], limit: int) -> list[RetrievalResult]:
        ranked = list(results)
        reranker_scores = [float(item.metadata["reranker_score"]) for item in ranked if "reranker_score" in (item.metadata or {})]
        score_floor = max(reranker_scores) * self.relative_reranker_floor if reranker_scores else None
        selected, seen, exact_duplicates, near_duplicates, low_score_excluded = [], set(), 0, 0, 0
        for result in ranked:
            reranker_score = (result.metadata or {}).get("reranker_score")
            if score_floor is not None and reranker_score is not None and float(reranker_score) < score_floor:
                low_score_excluded += 1
                continue
            if not result.chunk_id or result.chunk_id in seen:
                exact_duplicates += 1
                continue
            source = result.document_id or (result.metadata or {}).get("source_file")
            terms = self._terms(result.text)
            is_near_duplicate = False
            for selected_result in selected:
                selected_source = selected_result.document_id or (selected_result.metadata or {}).get("source_file")
                if not source or source != selected_source:
                    continue
                selected_terms = self._terms(selected_result.text)
                overlap = len(terms & selected_terms) / len(terms | selected_terms) if terms or selected_terms else 0.0
                if overlap >= self.near_duplicate_threshold:
                    is_near_duplicate = True
                    near_duplicates += 1
                    break
            if is_near_duplicate:
                continue
            selected.append(result)
            seen.add(result.chunk_id)
            if len(selected) >= limit:
                break
        self.last_report = {"exact_duplicates": exact_duplicates, "near_duplicates": near_duplicates, "low_score_excluded": low_score_excluded, "selected": len(selected)}
        return selected
