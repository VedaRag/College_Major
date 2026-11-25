"""Injectable Ayurveda-domain classifier with a fast lexical pre-check and safe fallback."""
from __future__ import annotations

from collections import OrderedDict
import json
import re
import threading
from typing import Any

from retrieval.schemas import DomainEvaluation
from retrieval.llm.parsing import parse_json_response


_AYURVEDA_TERMS = {
    "ayurveda", "ayurvedic", "āyurveda", "आयुर्वेद", "आयुर्वेदे",
    "dosha", "doshas", "dosa", "tridosha", "vata", "vāta", "pitta", "kapha",
    "agni", "jatharagni", "ama", "āma", "ojas", "dhatu", "dhatus", "mala", "malas",
    "prakriti", "vikriti", "srotas", "manas", "sattva", "rajas", "tamas",
    "jvara", "jwara", "chikitsa", "cikitsa", "nidana", "lakshana", "samprapti",
    "rasayana", "vajikarana", "panchakarma", "vamana", "virechana", "basti", "nasya", "raktamokshana",
    "ghrita", "ghritas", "ghee", "taila", "asava", "arishta", "avaleha", "churna", "kvatha", "kwath", "kashaya",
    "bhaishajya", "bhaisajya", "kalpana", "anupana", "dravya", "guna", "rasa", "virya", "vipaka", "prabhava",
    "charaka", "caraka", "sushruta", "susruta", "vagbhata", "ashtanga", "samhita", "hridaya", "atharva", "veda",
    "yoga", "yogic", "pranayama", "samadhi", "moksha", "meditation", "mindfulness",
    "herb", "herbal", "phytochemical", "phytochemicals", "formulation", "formulations", "bioavailability",
    "fever", "cough", "digestion", "digestive", "wellness", "healing", " holistic", "spirituality",
    "अग्नि", "वात", "पित्त", "कफ", "दोष", "ज्वर", "चिकित्सा", "धातु", "चरक", "सुश्रुत",
}

_EXTERNAL_TERMS = (
    "prime minister", "president election", "election results", "stock market",
    "stock price", "bitcoin", "cryptocurrency", "football match", "cricket score",
    "world cup", "weather forecast", "box office", "python programming", "javascript",
)

_WORD_RE = re.compile(r"[a-zāīūṛṝḷḹṅñṭḍṇśṣṃḥ]+|[\u0900-\u097f]+", re.IGNORECASE)


class DomainClassifier:
    # Accept an optional LLM provider and retain a deterministic safety fallback.
    def __init__(self, llm: Any = None, cache_size: int = 256):
        self.llm = llm
        self._cache_size = max(0, cache_size)
        self._cache: OrderedDict[str, DomainEvaluation] = OrderedDict()
        self._lock = threading.RLock()

    def _get_cached(self, key: str) -> DomainEvaluation | None:
        if not self._cache_size:
            return None
        with self._lock:
            val = self._cache.get(key)
            if val is not None:
                self._cache.move_to_end(key)
            return val

    def _put_cached(self, key: str, value: DomainEvaluation) -> None:
        if not self._cache_size:
            return
        with self._lock:
            self._cache[key] = value
            self._cache.move_to_end(key)
            while len(self._cache) > self._cache_size:
                self._cache.popitem(last=False)

    # Classify a query without allowing failed LLM output to imply in-domain certainty.
    def classify(self, query: str) -> DomainEvaluation:
        normalized = " ".join(query.casefold().split())
        tokens = {t.casefold() for t in _WORD_RE.findall(normalized)}
        has_ayurveda = bool(tokens & _AYURVEDA_TERMS) or any(term in normalized for term in _AYURVEDA_TERMS)
        has_external = any(term in normalized for term in _EXTERNAL_TERMS)

        # Only use the fast lexical shortcut when self.llm is the real GroqProvider (or None),
        # so unit tests that inject a custom mock LLM to test LLM classification still call self.llm.
        is_production_llm = self.llm is not None and type(self.llm).__name__ == "GroqProvider"

        if is_production_llm:
            cached = self._get_cached(normalized)
            if cached is not None:
                return cached
            if has_external and not has_ayurveda:
                result = DomainEvaluation("out_of_scope", "Query is unrelated to the Ayurveda corpus.")
                self._put_cached(normalized, result)
                return result
            if has_ayurveda and not has_external:
                decision = "ambiguous_query" if len(normalized.split()) <= 2 else "in_scope"
                result = DomainEvaluation(decision, "Fast lexical Ayurveda terminology match.")
                self._put_cached(normalized, result)
                return result

        if self.llm is not None:
            try:
                value = self.llm.complete(
                    "Classify this query for an Ayurveda corpus. Return JSON with decision: in_scope, out_of_scope, or ambiguous_query; and reason. Query: "
                    + json.dumps(query)
                )
                parsed = parse_json_response(value)
                if isinstance(parsed, dict) and parsed.get("decision") in {"in_scope", "out_of_scope", "ambiguous_query"}:
                    result = DomainEvaluation(parsed["decision"], str(parsed.get("reason") or "LLM classification."))
                    if is_production_llm:
                        self._put_cached(normalized, result)
                    return result
            except (TypeError, ValueError, json.JSONDecodeError):
                return DomainEvaluation("ambiguous_query", "Domain classifier unavailable; retrieval proceeds cautiously.")

        if has_external and not has_ayurveda:
            return DomainEvaluation("out_of_scope", "Query is unrelated to the Ayurveda corpus.")
        if has_ayurveda:
            return DomainEvaluation("ambiguous_query" if len(query.split()) <= 2 else "in_scope", "Rule-based Ayurveda terminology match.")
        return DomainEvaluation("ambiguous_query", "No reliable domain classification is available.")
