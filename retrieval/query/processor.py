"""Intent-preserving query analysis for English and Sanskrit retrieval."""
from __future__ import annotations

import re
import unicodedata


_DEVANAGARI = re.compile(r"[\u0900-\u097f]")
_LATIN = re.compile(r"[A-Za-z\u00c0-\u024f]")
_ROMAN_TOKEN = re.compile(r"[a-zāīūṛṝḷḹṅñṭḍṇśṣṃḥ]+", re.IGNORECASE)

# The Sanskrit-only corpus uses IAST (for example ``namaḥ`` and ``śrī``).
# This intentionally small set identifies a Sanskrit *question*, rather than
# treating every Latin-script Ayurveda term as Sanskrit.
_ROMAN_SANSKRIT_SIGNALS = {
    "ayurvede", "agni", "agnau", "agneh", "agneḥ", "agnim", "agnir", "agniḥ",
    "mahatvam", "mahatvaṃ", "mahattvam", "mahattvaṃ", "kim", "katham",
    "kasmat", "kutra", "kada", "bhavati", "bhavanti", "vadati", "ucyate",
    "dosa", "doṣa", "dosah", "doṣaḥ", "vatah", "vātaḥ", "pittam",
    "kaphah", "kaphaḥ", "chikitsayam", "cikitsāyām", "jvarasya",
    "pranasya", "prāṇasya", "dhātūnām", "dhatunam",
}
_ENGLISH_SIGNALS = {
    "what", "why", "how", "when", "where", "who", "explain", "define", "meaning",
    "importance", "role", "does", "the", "and", "for", "with", "in", "of", "is", "are",
}
_DEVANAGARI_SANSKRIT_SIGNALS = {
    "अग्नि", "अग्निः", "अग्नेः", "अग्नौ", "अग्निम्", "आयुर्वेद", "आयुर्वेदे",
    "दोष", "दोषाः", "वात", "वातः", "पित्त", "पित्तम्", "कफ", "कफः",
    "ज्वर", "ज्वरस्य", "चिकित्सा", "चिकित्सायाम्", "धातु", "धातूनाम्",
    "किम्", "कथम्", "कुत्र", "कस्मात्", "भवति", "भवन्ति", "महत्त्वम्",
    "प्राण", "प्राणस्य", "बल", "बलम्", "अम", "आम", "चरक", "सुश्रुत",
    "गुण", "गुणाः", "रस", "रसम्", "मल", "प्रकृति", "प्रकृतिः", "रोग", "रोगः",
    "शरीर", "शरीरस्य", "आहार", "आहारः", "उपचार", "ओजस्", "सत्त्व", "रजस्", "तमस्",
    "आयुः", "स्वास्थ्य", "निद्रा", "त्रिदोष", "अभ्यङ्ग", "कफप्रकोप", "वमन",
    "विरेचन", "संशुद्ध", "अजीर्ण", "जाम्बव", "वीर्य", "विपाक", "प्रभाव",
    "सुश्रुतसंहिता", "संहिता", "प्रसन्नात्मेन्द्रियमनाः", "दीपन", "पाचन", "कर्म",
    "अष्टाङ्गहृदय", "दिनचर्या", "त्रिफला", "चूर्ण", "हरीतकी", "बिभीतकी", "आमलकी",
    "मदनफल", "त्रिवृत", "दन्ती", "बस्ति", "अनुवासन", "मात्राबस्ति", "शिरोधारा",
    "तैल", "तक्र", "क्षीर", "रसधातु", "रक्तधातु", "विसर्प", "कुष्ठ", "मेदोवृद्धि",
    "स्थौल्य", "अस्थिधातु", "मज्जाधातु", "ओजस", "गुग्गुल", "शिलाजतु", "अश्वगन्धा",
    "गुडूची", "तुलसी", "हरिद्रा", "आमवात", "निदान", "सम्प्राप्ति", "ग्रहणी", "प्रमेह",
    "मधुमेह", "खदिर", "शिरोरोग", "मूर्ध्नितैल", "नस्य", "कवल", "गण्डूष", "ऋतुचर्या",
    "हेमन्त", "शिशिर", "जठराग्नि", "ग्रीष्मर्तु", "शिशूनाम्", "बालरोग", "सुवर्णभस्म",
    "वासायाः", "रक्तपित्त", "दशमूलतैल", "वातप्रशमन", "तुलस्य", "ग्रीष्मर्त्तु",
}
_HINDI_MARATHI_MARKERS = {
    # Short particles (का/की/के/में/से/को) also occur in Sanskrit source text.
    # Use unambiguous Hindi/Marathi markers to avoid rejecting Sanskrit compounds.
    "क्या", "है", "हैं", "था", "थी", "थे", "बताइए", "समझाइए", "क्यों", "कैसे",
    "आहे", "आहेत", "काय", "कसे", "कशी", "मध्ये", "साठी", "पासून", "करा", "सांगा", "असते",
}

_INDEPENDENT_VOWELS = {
    "अ": "a", "आ": "ā", "इ": "i", "ई": "ī", "उ": "u", "ऊ": "ū",
    "ऋ": "ṛ", "ॠ": "ṝ", "ऌ": "ḷ", "ॡ": "ḹ", "ए": "e", "ऐ": "ai",
    "ओ": "o", "औ": "au",
}
_CONSONANTS = {
    "क": "k", "ख": "kh", "ग": "g", "घ": "gh", "ङ": "ṅ", "च": "c",
    "छ": "ch", "ज": "j", "झ": "jh", "ञ": "ñ", "ट": "ṭ", "ठ": "ṭh",
    "ड": "ḍ", "ढ": "ḍh", "ण": "ṇ", "त": "t", "थ": "th", "द": "d",
    "ध": "dh", "न": "n", "प": "p", "फ": "ph", "ब": "b", "भ": "bh",
    "म": "m", "य": "y", "र": "r", "ल": "l", "व": "v", "श": "ś",
    "ष": "ṣ", "स": "s", "ह": "h", "ळ": "ḷ",
}
_VOWEL_SIGNS = {
    "ा": "ā", "ि": "i", "ी": "ī", "ु": "u", "ू": "ū", "ृ": "ṛ",
    "ॄ": "ṝ", "ॢ": "ḷ", "ॣ": "ḹ", "े": "e", "ै": "ai", "ो": "o", "ौ": "au",
}
_SIGNS = {"ं": "ṃ", "ः": "ḥ", "ँ": "ṃ", "ऽ": "’"}
_VIRAMA = "्"


class ProcessedQuery(str):
    """String-compatible query analysis consumed by the existing retriever.

    It behaves as the prior normalized-string return value for direct callers,
    while carrying the small amount of routing data required by the pipeline.
    """

    def __new__(
        cls,
        original_query: str,
        normalized_query: str,
        script: str,
        language: str | None,
        retrieval_variants: tuple[str, ...],
        transliteration: str | None = None,
        supported: bool = True,
    ) -> "ProcessedQuery":
        value = super().__new__(cls, normalized_query)
        value.original_query = original_query
        value.normalized_query = normalized_query
        value.script = script
        value.language = language
        # Earlier QueryProcessor versions did not route an English query to a
        # single collection. Keep that fan-out behavior while still reporting
        # the detected language in traces.
        value.routing_language = None if language == "english" else language
        value.retrieval_variants = retrieval_variants
        value.transliteration = transliteration
        value.supported = supported
        return value


def transliterate_devanagari(text: str) -> str:
    """Render Devanagari Sanskrit as IAST, the indexed Sanskrit convention.

    This is deliberately a character-level search aid, not a Sanskrit parser or
    translation. Non-Devanagari characters are copied unchanged, so mixed
    queries retain their English terms and the original script remains a route.
    """
    rendered: list[str] = []
    for position, character in enumerate(text):
        if character in _CONSONANTS:
            following = text[position + 1] if position + 1 < len(text) else ""
            rendered.append(_CONSONANTS[character])
            if following not in _VOWEL_SIGNS and following != _VIRAMA:
                rendered.append("a")
        elif character in _INDEPENDENT_VOWELS:
            rendered.append(_INDEPENDENT_VOWELS[character])
        elif character in _VOWEL_SIGNS:
            rendered.append(_VOWEL_SIGNS[character])
        elif character in _SIGNS:
            rendered.append(_SIGNS[character])
        elif character != _VIRAMA:
            rendered.append(character)
    return "".join(rendered)


def _script_for(text: str) -> str:
    devanagari, latin = bool(_DEVANAGARI.search(text)), bool(_LATIN.search(text))
    if devanagari and latin:
        return "mixed"
    if devanagari:
        return "devanagari"
    if latin:
        return "latin"
    return "other"


def _looks_like_roman_sanskrit(text: str) -> bool:
    tokens = {token.casefold() for token in _ROMAN_TOKEN.findall(text)}
    # Diacritics are a strong IAST cue.  For common keyboard-only input, pair
    # a Sanskrit interrogative with an inflection-like form; this avoids
    # classifying ordinary English solely because it happens to mention Agni.
    if any(character in text for character in "āīūṛṝḷḹṅñṭḍṇśṣṃḥ"):
        return True
    signals = len(tokens & _ROMAN_SANSKRIT_SIGNALS)
    interrogative = bool(tokens & {"kim", "katham", "kutra", "kasmat", "kada"})
    inflected = any(re.search(r"(?:asya|e[hḥ]|am|ena|āya|āḥ|āṃ|āni|e|au)$", token) for token in tokens)
    return signals >= 2 or (interrogative and (signals >= 1 or inflected))


def _looks_like_english(text: str) -> bool:
    return bool({token.casefold() for token in _ROMAN_TOKEN.findall(text)} & _ENGLISH_SIGNALS)


def _looks_like_devanagari_sanskrit(text: str) -> bool:
    tokens = set(re.findall(r"[\u0900-\u097f]+", text))
    if tokens & _HINDI_MARATHI_MARKERS:
        return False
    if tokens & _DEVANAGARI_SANSKRIT_SIGNALS:
        return True
    # Only recognize conventional Sanskrit nominal/verbal endings when the
    # query also contains a domain term. This avoids treating Devanagari alone
    # as language identification.
    domain = _DEVANAGARI_SANSKRIT_SIGNALS
    has_domain = any(token.startswith(tuple(domain)) for token in tokens)
    has_sanskrit_ending = any(token.endswith(("स्य", "ः", "म्", "ं", "ति", "न्ति", "त्वम्", "नाम्", "ाः", "ाणाम्", "िः", "ेषु", "ौ", "त्तौ")) for token in tokens)
    return has_domain and has_sanskrit_ending


_AGNI_FORMS = re.compile(r"\b(?:agni|agnir|agniḥ|agnim|agnina|agnaye|agnau|agne|agneh|agneḥ)\b", re.IGNORECASE)
_CORPUS_ATTESTED_HEADWORDS = (
    # Surface forms checked against the current JSONL corpus: pittam/pittasya,
    # jvaram/jvarasya, balam/balasya, and vate occur alongside these headwords.
    (re.compile(r"\b(?:pittam|pittasya)\b", re.IGNORECASE), "pitta"),
    (re.compile(r"\b(?:jvaram|jvarasya)\b", re.IGNORECASE), "jvara"),
    (re.compile(r"\b(?:balam|balasya)\b", re.IGNORECASE), "bala"),
    (re.compile(r"\b(?:vāte|vate)\b", re.IGNORECASE), "vata"),
)
_SANSKRIT_CONCEPTS = {
    "agni": re.compile(r"\bagn(?:i|ir|iḥ|im|ina|aye|au|e|eh|eḥ)\b|अग्न\w*", re.IGNORECASE),
    "ama": re.compile(r"\b(?:āma|ama)\b|आम\w*", re.IGNORECASE),
    "vata": re.compile(r"\b(?:vāta|vata|vātaḥ|vātam|vātasya)\b|वात\w*", re.IGNORECASE),
    "pitta": re.compile(r"\b(?:pitta|pittam|pittasya)\b|पित्त\w*", re.IGNORECASE),
    "kapha": re.compile(r"\b(?:kapha|kaphaḥ|kaphasya)\b|कफ\w*", re.IGNORECASE),
    "jvara": re.compile(r"\b(?:jvara|jvaram|jvarasya)\b|ज्वर\w*", re.IGNORECASE),
    "dosha": re.compile(r"\b(?:doṣa|dosha|doṣasya)\b|दोष\w*", re.IGNORECASE),
    "dhatu": re.compile(r"\b(?:dhātu|dhatu|dhātūnām|dhatunam)\b|धातु\w*", re.IGNORECASE),
    "bala": re.compile(r"\b(?:bala|balam|balasya)\b|बल\w*", re.IGNORECASE),
    "chikitsa": re.compile(r"\b(?:cikitsā|chikitsa|cikitsāyām)\b|चिकित्स\w*", re.IGNORECASE),
    "prana": re.compile(r"\b(?:prāṇa|prana|prāṇasya)\b|प्राण\w*", re.IGNORECASE),
}


def sanskrit_search_variants(query: str, maximum: int = 1) -> list[str]:
    """Return bounded morphology bridges for corpus search, never a rewrite.

    The indexed material uses both plain Latin Sanskrit labels (``Agni``) and
    IAST-like forms.  The bridge only normalizes a known inflection family in
    the *same query*, so question wording and surrounding entities survive.
    """
    if maximum < 1:
        return []
    variants: list[str] = []
    roman = _AGNI_FORMS.sub("agni", query)
    if roman != query:
        variants.append(roman)
    for pattern, headword in _CORPUS_ATTESTED_HEADWORDS:
        normalized = pattern.sub(headword, query)
        if normalized != query and normalized not in variants:
            variants.append(normalized)
    return variants[:maximum]


def preserves_sanskrit_concepts(original: object, candidate: object) -> bool:
    """Reject corrective rewrites that discard an identified Sanskrit entity."""
    original_text = " ".join(
        str(value) for value in (
            getattr(original, "normalized_query", original),
            getattr(original, "transliteration", ""),
        ) if value
    ).casefold()
    candidate_text = " ".join(
        str(value) for value in (
            getattr(candidate, "normalized_query", candidate),
            getattr(candidate, "transliteration", ""),
        ) if value
    ).casefold()
    required = [pattern for pattern in _SANSKRIT_CONCEPTS.values() if pattern.search(original_text)]
    return all(pattern.search(candidate_text) for pattern in required)


class QueryProcessor:
    # Normalize Unicode and whitespace without replacing user intent.
    def process(self, query: str) -> ProcessedQuery:
        if not isinstance(query, str):
            raise TypeError("query must be a string")
        normalized = re.sub(r"\s+", " ", unicodedata.normalize("NFKC", query)).strip().casefold()
        if not normalized:
            raise ValueError("query must not be empty")

        script = _script_for(normalized)
        transliteration = transliterate_devanagari(normalized) if script in {"devanagari", "mixed"} else None
        if script == "devanagari":
            language = "sanskrit" if _looks_like_devanagari_sanskrit(normalized) else None
        elif script == "mixed":
            # Latin parentheticals often give a common name or translation for a
            # Sanskrit query; they do not make the query unsupported.
            language = "sanskrit_mixed" if _looks_like_devanagari_sanskrit(normalized) else None
        elif script == "latin" and _looks_like_roman_sanskrit(normalized):
            language = "sanskrit"
        elif script == "latin" and _looks_like_english(normalized):
            language = "english"
        else:
            language = None

        variants: list[str] = [normalized]
        if transliteration and transliteration.casefold() != normalized.casefold():
            variants.append(transliteration)
        return ProcessedQuery(query, normalized, script, language, tuple(variants), transliteration, language is not None)
