"""Lightweight, configurable separation of corpus-domain and retrieval decisions."""

from __future__ import annotations

from dataclasses import dataclass
import re
from typing import Iterable, Literal

from .query_processor import ProcessedQuery

DomainDecision = Literal["IN_SCOPE", "OUT_OF_SCOPE", "AMBIGUOUS_QUERY"]


@dataclass(frozen=True)
class DomainEvaluation:
    decision: DomainDecision
    reason: str


class AyurvedaDomainDetector:
    """Keyword-based guardrail, independent of CRAG retrieval quality."""

    def __init__(self, *, domain_terms: Iterable[str] | None = None, out_of_scope_terms: Iterable[str] | None = None, ambiguous_word_count: int = 4):
        self.domain_terms = _normalise_terms(domain_terms or _DEFAULT_DOMAIN_TERMS)
        self.out_of_scope_terms = _normalise_terms(out_of_scope_terms or _DEFAULT_OUT_OF_SCOPE_TERMS)
        self.ambiguous_word_count = ambiguous_word_count

    def evaluate(self, query: ProcessedQuery) -> DomainEvaluation:
        text = query.normalized_query
        domain_hits = _matching_terms(text, self.domain_terms)
        out_hits = _matching_terms(text, self.out_of_scope_terms)
        if out_hits and not domain_hits:
            return DomainEvaluation("OUT_OF_SCOPE", "No Ayurveda-domain terms were found; matched: " + ", ".join(out_hits))
        if not domain_hits:
            return DomainEvaluation("OUT_OF_SCOPE", "The query does not appear related to the configured Ayurveda corpus.")
        word_count = len(re.findall(r"\w+", text, flags=re.UNICODE))
        if word_count <= self.ambiguous_word_count and not any(marker in text for marker in ("treatment", "manage", "cause", "diagnos", "what is")):
            return DomainEvaluation("AMBIGUOUS_QUERY", "The query is Ayurveda-related but underspecified.")
        return DomainEvaluation("IN_SCOPE", "Matched configured Ayurveda-domain terminology: " + ", ".join(domain_hits))


def _normalise_terms(terms: Iterable[str]) -> tuple[str, ...]:
    return tuple(term.casefold().strip() for term in terms if isinstance(term, str) and term.strip())


def _matching_terms(text: str, terms: Iterable[str]) -> list[str]:
    return [term for term in terms if re.search(r"(?<!\w)" + re.escape(term) + r"(?!\w)", text)]


_DEFAULT_DOMAIN_TERMS = ("ayurveda", "ayurvedic", "dosha", "vata", "pitta", "kapha", "jvara", "chikitsa", "bala", "kaumarabhritya", "agni", "ajirna", "kasa", "pratishyaya", "herbal", "fever", "cough", "digestion", "indigestion", "child", "children")
_DEFAULT_OUT_OF_SCOPE_TERMS = ("prime minister", "president", "election", "stock price", "weather", "football", "cricket")
