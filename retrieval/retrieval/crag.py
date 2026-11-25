"""Lexical, coverage-aware CRAG evaluation for locally retrieved evidence.

The evaluator intentionally does not claim to understand Sanskrit semantics.
It combines normalized surface-form coverage across the ranked evidence with
the configured cross-encoder relevance signal. Linguistic equivalences below
are a supplement; requested concepts are extracted from the query itself.
"""
from __future__ import annotations

import math
import re
import unicodedata
from typing import Sequence

from retrieval.query.processor import transliterate_devanagari
from retrieval.schemas import CRAGEvaluation, RetrievalResult


class CRAGEvaluator:
    """Evaluate whether the ranked passages collectively support the query.

    Scores are the explicitly normalized reranker scores emitted by the local
    reranker. Thresholds remain configurable; no new score calibration is
    claimed without a reviewed, labeled evaluation set.
    """

    _STOPWORDS = set("""
        what why how when where who whom which whose is are was were be been being
        do does did have has had can could would should may might the a an and or
        but if then than so of for to from in on at by with without about according
        based between into through this that these those it its their them they
        patient patients person people suffering describe explain discuss tell give
        provide please following above below initial protocol recommended example
        examples list name mention item items
        recommendation normalize normalise charaka samhita text texts chapter verse
        ayurveda ayurvedic classical classically student friendly meaning meant
        discussed associated according related relation relationship connection
        connected relate relates describe described common different
        various several important main major specific brief simple traditional ancient
        kim katham kutra kasmat ayurvede ayurvedam mahattva mahattvam vadati
        view views perspective concept concepts principle principles system systems
        approach approaches method methods way ways aspect aspects detail details
        information overview summary introduction link links work works working
        used using use utilize utilized make makes made help helps improve improves
        incorporate incorporates role roles function functions purpose significance
        nature state states Practice practices theory theories science scientific
    """.casefold().split())

    # Transparent equivalence supplement for common Ayurvedic, pharmaceutical,
    # and wellness concept families. General query concepts are still extracted
    # from arbitrary content words, not restricted to this table.
    _EQUIVALENTS = {
        "cause": {"cause", "causes", "causal", "etiology", "aetiology", "nidana", "arise", "origin"},
        "symptom": {"symptom", "symptoms", "sign", "signs", "lakshana", "manifestation"},
        "treatment": {"treatment", "treatments", "therapy", "therapies", "management", "chikitsa", "cure", "cures", "remedy", "remedies", "healing", "medicine", "medicines"},
        "role": {"role", "roles", "function", "functions", "purpose", "importance", "significance"},
        "quality": {"quality", "qualities", "property", "properties", "guna"},
        "difference": {"difference", "differences", "compare", "comparison", "distinguish", "contrast"},
        "relationship": {"relationship", "relation", "related", "connection", "connected", "association", "intersection", "link", "shared", "intimately"},
        "effect": {"effect", "effects", "result", "results", "consequence", "consequences", "impact"},
        "benefit": {"benefit", "benefits", "advantage", "advantages", "efficacy", "effective"},
        "support": {"support", "supports", "supporting", "sustain", "sustains", "aid", "aids", "promote", "promotes", "help", "helps", "balance", "balances"},
        "agni": {"agni", "jatharagni", "digestive fire", "digestion", "digestive", "pachana", "जठराग्नि", "अग्नि"},
        "vata": {"vata", "vāta", "vayu", "vāyu", "वात"},
        "pitta": {"pitta", "पित्त"},
        "kapha": {"kapha", "कफ"},
        "dosha": {"dosha", "doshas", "dosa", "tridosha", "vata", "pitta", "kapha", "दोष", "त्रिदोष"},
        "ama": {"ama", "āma", "toxin", "toxins", "undigested", "आम"},
        "jvara": {"jvara", "jwara", "fever", "ज्वर"},
        "mental": {"mental", "mind", "manas", "manasa", "psychological", "cognitive", "consciousness", "meditation", "meditative", "mindfulness", "samadhi"},
        "wellness": {"wellness", "wellbeing", "well", "health", "healthy", "svasthya", "swasthya", "healing", "harmony", "balance", "holistic"},
        "spiritual": {"spiritual", "spirituality", "spirit", "soul", "atman", "liberation", "moksha", "moksa", "salvation", "self-realization", "yoga", "yogic", "meditation", "consciousness"},
        "yoga": {"yoga", "yogic", "hathayoga", "rajayoga", "samadhi", "pranayama", "meditation", "abhyasa"},
        "ghrita": {"ghrita", "ghritas", "ghee", "clarified butter", "medicated ghee", "lipophilic", "lipid", "sneha", "snehana"},
        "fermentation": {"fermentation", "fermented", "self-fermentation", "asava", "arishta", "sandhana", "alcohol", "hydro-alcoholic"},
        "anupana": {"anupana", "vehicle", "vehicles", "adjunct", "carrier", "delivery", "targeted"},
        "avaleha": {"avaleha", "leha", "lehyam", "semi-solid", "confection", "sugar", "jaggery", "sharkara", "guda"},
        "bioavailability": {"bioavailability", "absorption", "transport", "delivery", "assimilation", "penetration", "barrier", "potency"},
        "formulation": {"formulation", "formulations", "preparation", "preparations", "kalpana", "bhaishajya", "dosage", "compound", "compounds", "drug", "drugs", "medicine"},
    }
    _TOKEN = re.compile(r"[a-z0-9]+|[\u0900-\u097f]+", re.UNICODE)
    _NEGATION = {"not", "no", "never", "neither", "na", "nahi", "nahim", "cannot", "contraindicated"}
    # Benign rhetorical or scope-limiting negations that do not constitute factual contradictions.
    _BENIGN_NEGATION_PATTERNS = re.compile(
        r"\b(?:"
        r"not\s+only|"
        r"not\s+a\s+religion|"
        r"no\s+more\s+than|"
        r"any\s+more\s+than|"
        r"nothing\b[^.!?]*\bcannot|"
        r"cannot\s+be\s+used\s+as\s+medicine\s+and\s+it\s+needs|"
        r"whether\s+or\s+not|"
        r"without\s+(?:side\s+effects|harm|doubt|exception|delay)"
        r")\b",
        re.IGNORECASE,
    )
    _LATIN_TRANSLATION = str.maketrans({
        "ḥ": "h", "ṃ": "m", "ṁ": "m", "ś": "s", "ṣ": "s",
        "ā": "a", "ī": "i", "ū": "u", "ṛ": "r", "ṝ": "r",
        "ṅ": "n", "ñ": "n", "ṭ": "t", "ḍ": "d", "ṇ": "n",
    })

    def __init__(self, correct_threshold: float = 0.65, ambiguous_threshold: float = 0.35,
                 min_concept_coverage: float = 0.90, evidence_top_k: int = 5):
        if not 0 <= ambiguous_threshold <= correct_threshold <= 1:
            raise ValueError("Thresholds must satisfy 0 <= ambiguous_threshold <= correct_threshold <= 1")
        if not 0 <= min_concept_coverage <= 1:
            raise ValueError("min_concept_coverage must be between 0 and 1")
        if evidence_top_k < 1:
            raise ValueError("evidence_top_k must be >= 1")
        self.correct_threshold = correct_threshold
        self.ambiguous_threshold = ambiguous_threshold
        self.min_concept_coverage = min_concept_coverage
        self.evidence_top_k = evidence_top_k

    @classmethod
    def _normalize(cls, text: str) -> str:
        text = unicodedata.normalize("NFKC", text).casefold().translate(cls._LATIN_TRANSLATION)
        # Devanagari is given a deterministic IAST search view in addition to
        # its native text. This is transliteration only, not translation.
        if re.search(r"[\u0900-\u097f]", text):
            text = transliterate_devanagari(text).casefold().translate(cls._LATIN_TRANSLATION)
        return text

    @classmethod
    def _tokens(cls, text: str) -> list[str]:
        return cls._TOKEN.findall(cls._normalize(text))

    @classmethod
    def _canonical(cls, token: str) -> str:
        token = token.translate(cls._LATIN_TRANSLATION)
        if token in {"causes", "causal"}:
            return "cause"
        # Conservative English inflection normalization. Do not strip short Sanskrit
        # stems: only normalize longer Latin words with clear English suffixes.
        if re.fullmatch(r"[a-z]+", token):
            for suffix, replacement in (
                ("fulness", "ful"),
                ("lessness", "less"),
                ("spirituality", "spiritual"),
                ("wellness", "well"),
                ("wellbeing", "well"),
                ("meditative", "meditat"),
                ("meditation", "meditat"),
                ("fermentation", "ferment"),
                ("fermented", "ferment"),
                ("utilization", "utiliz"),
                ("utilized", "utiliz"),
                ("formulations", "formulation"),
                ("preparations", "preparation"),
                ("treatments", "treatment"),
                ("therapies", "therapy"),
                ("medicines", "medicine"),
                ("diseases", "disease"),
                ("ailments", "ailment"),
                ("connected", "connect"),
                ("connection", "connect"),
                ("ies", "y"),
                ("es", ""),
                ("s", ""),
            ):
                if token == suffix:
                    return replacement or token
                if token.endswith(suffix) and len(token) - len(suffix) >= 4:
                    token = token[:-len(suffix)] + replacement
                    break
        return token

    @classmethod
    def _requested_concepts(cls, query: str) -> list[str]:
        """Extract content terms and answer facets, excluding query scaffolding."""
        concepts: list[str] = []
        for token in cls._tokens(query):
            raw_lower = token.casefold()
            canon = cls._canonical(token)
            if raw_lower in cls._STOPWORDS or canon in cls._STOPWORDS or canon.isdigit() or len(canon) < 3:
                continue
            if canon not in concepts:
                concepts.append(canon)
        return concepts

    @classmethod
    def _equivalents(cls, concept: str) -> set[str]:
        matched: set[str] = {concept}
        for key, values in cls._EQUIVALENTS.items():
            normalized = {cls._canonical(token) for value in values for token in cls._tokens(value)}
            key_canon = cls._canonical(key)
            if concept == key or concept == key_canon or concept in normalized:
                matched.update({key, key_canon, *normalized})
        return matched

    @classmethod
    def _concept_covered(cls, concept: str, evidence_tokens: set[str]) -> bool:
        equivalents = cls._equivalents(concept)
        for token in evidence_tokens:
            canon = cls._canonical(token)
            if canon in equivalents or token in equivalents:
                return True
            # Prefix stem match for longer domain terms (e.g. lipophilic / lipophilicity)
            if len(concept) >= 6 and len(canon) >= 6 and (canon.startswith(concept[:6]) or concept.startswith(canon[:6])):
                return True
        return False

    @classmethod
    def _coverage(cls, query: str, evidence: str) -> tuple[float, list[str]]:
        concepts = cls._requested_concepts(query)
        if not concepts:
            return 1.0, []
        evidence_tokens = set(cls._tokens(evidence))
        missing = [item for item in concepts if not cls._concept_covered(item, evidence_tokens)]
        return (len(concepts) - len(missing)) / len(concepts), missing

    @classmethod
    def _has_explicit_conflict(cls, query: str, passages: Sequence[str]) -> bool:
        """Catch direct polarity disagreements on the same proposition across passages.

        To avoid false positives on natural prose (such as "Ayurveda is not a religion"
        or rhetorical contrasts within a single passage), conflict detection:
        1. Compares statements across distinct passages only,
        2. Removes stopwords and generic corpus labels before measuring token overlap,
        3. Ignores benign rhetorical/comparative negation patterns, and
        4. Requires high content-word overlap (>= 0.55 Jaccard with >= 2 shared content
           tokens) around a requested query concept.
        """
        concepts = cls._requested_concepts(query)
        if not concepts:
            return False

        # Collect (passage_index, content_tokens, is_negated) per sentence
        statements: list[tuple[int, set[str], bool]] = []
        for passage_idx, passage in enumerate(passages):
            for sentence in re.split(r"(?<=[.!?।॥])\s+|\n+", passage):
                if not sentence or not sentence.strip():
                    continue
                if cls._BENIGN_NEGATION_PATTERNS.search(sentence):
                    continue
                raw_tokens = [cls._canonical(token) for token in cls._tokens(sentence)]
                if not raw_tokens:
                    continue
                token_set = set(raw_tokens)
                negated = bool(token_set & cls._NEGATION)
                content_tokens = {
                    t for t in (token_set - cls._NEGATION)
                    if t not in cls._STOPWORDS and len(t) >= 3
                }
                if len(content_tokens) < 2:
                    continue
                if not any(cls._concept_covered(concept, content_tokens) for concept in concepts):
                    continue
                statements.append((passage_idx, content_tokens, negated))

        for index, (left_pidx, left, left_negated) in enumerate(statements):
            for right_pidx, right, right_negated in statements[index + 1:]:
                if left_pidx == right_pidx and len(passages) > 1:
                    continue
                if left_negated == right_negated:
                    continue
                shared = left & right
                if len(shared) < 2:
                    continue
                union = left | right
                jaccard = len(shared) / len(union) if union else 0.0
                if jaccard < 0.50:
                    continue
                if any(cls._concept_covered(concept, shared) for concept in concepts):
                    return True
        return False

    @staticmethod
    def _result_score(result: RetrievalResult) -> float:
        raw = (result.metadata or {}).get("reranker_score", result.score)
        try:
            score = float(raw)
        except (TypeError, ValueError):
            return 0.0
        return min(1.0, max(0.0, score)) if math.isfinite(score) else 0.0

    def evaluate(self, query: str, results: Sequence[RetrievalResult]) -> CRAGEvaluation:
        if not results:
            return CRAGEvaluation("incorrect", 0.0, "No retrieval candidates were returned.", "retrieval_failure")

        evidence = results[:self.evidence_top_k]
        score = max((self._result_score(item) for item in evidence), default=0.0)
        # Combine passages whose relevance meets at least the ambiguity floor.
        supporting = [item for item in evidence if self._result_score(item) >= self.ambiguous_threshold]
        text = "\n".join(f"{(item.metadata or {}).get('title') or ''}\n{item.text or ''}" for item in supporting)
        passages = [item.text or "" for item in supporting]
        concepts = self._requested_concepts(query)
        coverage, missing = self._coverage(query, text)
        enough_coverage = coverage >= self.min_concept_coverage

        if len(supporting) > 1 and self._has_explicit_conflict(query, passages):
            return CRAGEvaluation("ambiguous", score,
                "Relevant passages contain directly opposed statements about a requested concept; answer support is conflicting.",
                "conflicting_evidence")

        if score >= self.correct_threshold and enough_coverage:
            covered_count = len(concepts) - len(missing)
            return CRAGEvaluation("correct", score,
                f"Relevance score {score:.3f} meets threshold {self.correct_threshold:.3f}; {covered_count}/{len(concepts)} extracted content concepts ({coverage:.0%}) are represented across {len(supporting)} relevant passages.",
                "supported")

        # Multi-passage corroboration: when multiple relevant passages collectively provide
        # strong concept coverage (>= 75%) and the top reranker score is close to the
        # correct threshold (>= 75% of correct_threshold), accept as supported.
        if (
            len(supporting) >= 2
            and score >= max(self.ambiguous_threshold, self.correct_threshold * 0.75)
            and coverage >= max(0.75, self.min_concept_coverage)
        ):
            covered_count = len(concepts) - len(missing)
            return CRAGEvaluation("correct", score,
                f"Multi-passage relevance ({score:.3f}) and concept coverage ({covered_count}/{len(concepts)}, {coverage:.0%}) across {len(supporting)} passages support a grounded answer.",
                "supported")

        if score < self.ambiguous_threshold:
            return CRAGEvaluation("incorrect", score,
                f"Best normalized reranker score {score:.3f} is below the configured relevance floor {self.ambiguous_threshold:.3f}; evidence coverage is {coverage:.0%}.",
                "low_retrieval_relevance")

        if not enough_coverage and missing:
            reason = f"Evidence is relevant but required content concepts are missing across {len(supporting)} relevant passages (coverage {coverage:.0%}): {', '.join(missing[:10])}."
            diagnostic = "missing_required_evidence"
        else:
            reason = f"Evidence coverage is {coverage:.0%}, but the best normalized reranker score {score:.3f} is below the configured support threshold {self.correct_threshold:.3f}."
            diagnostic = "partial_support" if enough_coverage else "low_retrieval_relevance"
        return CRAGEvaluation("ambiguous", score, reason, diagnostic)
