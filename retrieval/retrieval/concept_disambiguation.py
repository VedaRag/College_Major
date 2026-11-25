"""Narrow, deterministic guard for clear acronym/entity mismatches.

This is deliberately separate from webpage-noise filtering. Cross-encoder
scores remain the primary relevance signal; this guard applies only to a
definition-style Ayurveda concept query with an unmistakable programme page.
"""
from __future__ import annotations

from dataclasses import replace
from typing import Sequence

from retrieval.schemas import RetrievalResult


class ConceptDisambiguator:
    _CONCEPT_TERMS = ("digestive", "digestion", "digestive fire", "jatharagni", "koshtagni", "pachana", "transformation", "metabolism")
    _PROGRAM_TERMS = ("initiative", "implementation", "how to apply", "webinar", "ccras", "ministry of ayush", "programme", "program")

    @staticmethod
    def _definition_query(query: str) -> bool:
        normalized = " ".join(query.casefold().split())
        asks_about_agni = "agni" in normalized or "अग्न" in normalized
        ayurvedic_context = any(term in normalized for term in ("ayurveda", "āyurveda", "आयुर्वेद", "digestive", "digestion"))
        asks_for_explanation = any(phrase in normalized for phrase in ("what is", "define", "meaning of", "role of", "explain", "importance", "mahatvam", "महत्त्व"))
        return asks_about_agni and ayurvedic_context and asks_for_explanation and "initiative" not in normalized

    def apply(self, query: str, results: Sequence[RetrievalResult]) -> tuple[list[RetrievalResult], dict]:
        original = list(results)
        if not self._definition_query(query):
            return original, {"applied": False, "deprioritized_chunk_ids": [], "fallback_used": False}
        relevant, mismatched = [], []
        for result in original:
            metadata = result.metadata or {}
            document = f"{metadata.get('title') or ''}\n{result.text}".casefold()
            is_program = any(term in document for term in self._PROGRAM_TERMS)
            is_concept = any(term in document for term in self._CONCEPT_TERMS)
            if is_program and not is_concept:
                mismatched.append(replace(result, metadata={**metadata, "concept_disambiguation": "programme_entity_mismatch"}))
            else:
                relevant.append(result)
        # Do not eliminate all evidence merely because a query is ambiguous.
        if not relevant:
            return original, {"applied": True, "deprioritized_chunk_ids": [item.chunk_id for item in mismatched], "fallback_used": True}
        return relevant, {"applied": bool(mismatched), "deprioritized_chunk_ids": [item.chunk_id for item in mismatched], "fallback_used": False}
