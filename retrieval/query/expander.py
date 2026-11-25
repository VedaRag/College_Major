"""Bounded, provider-based retrieval-query expansion with built-in terminology and caching."""
from __future__ import annotations

from collections import OrderedDict
import json
import re
import threading
import unicodedata
from pathlib import Path
from typing import Any, Iterable

from retrieval.llm.parsing import parse_json_response
from retrieval.query.processor import sanskrit_search_variants


_BUILTIN_AYURVEDA_TERMS: dict[str, list[str]] = {
    "agni": ["digestive fire", "jatharagni"],
    "digestive fire": ["agni", "jatharagni"],
    "ama": ["undigested metabolic toxins", "āma"],
    "vata": ["vāta dosha", "vayu"],
    "pitta": ["pitta dosha", "biliary humor"],
    "kapha": ["kapha dosha", "phlegm humor"],
    "tridosha": ["vata pitta kapha", "three doshas"],
    "ghrita": ["medicated ghee", "clarified butter"],
    "ghritas": ["medicated ghee", "clarified butter formulations"],
    "asava": ["fermented herbal infusion", "arishta sandhana kalpana"],
    "arishta": ["fermented decoction", "asava sandhana kalpana"],
    "avaleha": ["semi-solid herbal confection", "leha kalpana"],
    "anupana": ["adjunct vehicle", "carrier substance drug delivery"],
    "jvara": ["fever", "jwara chikitsa"],
    "fever": ["jvara", "jwara"],
    "ojas": ["vital essence", "immunity bala"],
    "prakriti": ["body constitution", "dosha prakriti"],
    "rasayana": ["rejuvenation therapy", "longevity therapy"],
}


class OriginalQueryProvider:
    # Return the input query as the mandatory first retrieval variant.
    def expand(self, query: str) -> list[str]:
        return [query]


class AyurvedaTerminologyProvider:
    # Load terminology from a configurable resource with a built-in fallback dictionary.
    def __init__(self, path: str | Path | None = None):
        explicit_path = path is not None
        resolved = Path(path) if path is not None else Path(__file__).resolve().parents[2] / "data" / "ayurveda_terms.json"
        try:
            loaded = json.loads(resolved.read_text(encoding="utf-8"))
            self.terms = loaded if isinstance(loaded, dict) else {}
        except (OSError, json.JSONDecodeError):
            # When an explicit path is passed in tests and fails to load, keep empty dict;
            # when using default missing path in production, fall back to built-in terms.
            self.terms = {} if explicit_path else dict(_BUILTIN_AYURVEDA_TERMS)

    # Generate term-substitution variants grounded in the configured resource.
    def expand(self, query: str) -> list[str]:
        variants = []
        for term, translations in sorted(self.terms.items(), key=lambda item: (-len(item[0]), item[0].casefold())):
            if not isinstance(term, str) or not term.strip() or not isinstance(translations, list):
                continue
            pattern = re.compile(rf"(?<!\w){re.escape(term)}(?!\w)", re.IGNORECASE | re.UNICODE)
            if pattern.search(query):
                variants.extend(pattern.sub(str(value).strip(), query) for value in translations if str(value).strip())
        return variants


class LLMExpansionProvider:
    # Use an injected LLM to create concise search alternatives instead of answers.
    def __init__(self, llm: Any, cache_size: int = 256):
        self.llm = llm
        self._cache_size = max(0, cache_size)
        self._cache: OrderedDict[str, list[str]] = OrderedDict()
        self._lock = threading.RLock()

    # Parse up to the requested number of LLM-generated retrieval queries.
    def expand(self, query: str) -> list[str]:
        if self.llm is None:
            return []
        is_production_llm = type(self.llm).__name__ == "GroqProvider"
        norm_key = " ".join(query.strip().casefold().split())
        if is_production_llm and self._cache_size:
            with self._lock:
                cached = self._cache.get(norm_key)
                if cached is not None:
                    self._cache.move_to_end(norm_key)
                    return list(cached)

        prompt = (
            "Return JSON array of up to two concise Ayurveda retrieval queries, never an answer. "
            "Preserve intent and do not invent facts. Query: " + json.dumps(query)
        )
        try:
            response = parse_json_response(self.llm.complete(prompt))
            result = [value.strip() for value in response if isinstance(value, str) and value.strip()] if isinstance(response, list) else []
            if is_production_llm and self._cache_size and result:
                with self._lock:
                    self._cache[norm_key] = list(result)
                    self._cache.move_to_end(norm_key)
                    while len(self._cache) > self._cache_size:
                        self._cache.popitem(last=False)
            return result
        except (TypeError, ValueError):
            return []


class QueryExpander:
    # Compose providers while always preserving the original query first.
    def __init__(self, providers: Iterable[Any] | None = None, max_variants: int = 3, skip_llm_when_covered: bool = False):
        self.providers = list(providers or [OriginalQueryProvider(), AyurvedaTerminologyProvider()])
        self.max_variants = max(1, max_variants)
        self.skip_llm_when_covered = skip_llm_when_covered

    @staticmethod
    def _key(value: str) -> str:
        # Keep Sanskrit diacritics meaningful while collapsing Unicode and whitespace variants.
        return " ".join(unicodedata.normalize("NFKC", value).casefold().split())

    # Produce unique bounded variants suitable for parallel retrieval.
    def expand(self, query: str | Any) -> list[str]:
        normalized = getattr(query, "normalized_query", query)
        if not isinstance(normalized, str):
            raise TypeError("query expansion requires a string normalized_query")
        supplied = getattr(query, "retrieval_variants", (normalized,))
        variants, seen = [], set()
        for variant in supplied:
            if isinstance(variant, str) and variant.strip() and self._key(variant) not in seen:
                clean = variant.strip()
                variants.append(clean)
                seen.add(self._key(clean))
            if len(variants) >= self.max_variants:
                return variants

        streams: list[list[str]] = []
        morphology: list[str] = []
        for variant in tuple(variants):
            morphology.extend(sanskrit_search_variants(variant, self.max_variants))
        if morphology:
            streams.append(morphology)

        deterministic_count = len(variants) + len(morphology)
        for provider in self.providers:
            if isinstance(provider, OriginalQueryProvider):
                continue
            if isinstance(provider, AyurvedaTerminologyProvider):
                values = provider.expand(normalized)
                if values:
                    streams.append(values)
                    deterministic_count += len(values)
                continue
            if (
                self.skip_llm_when_covered
                and isinstance(provider, LLMExpansionProvider)
                and deterministic_count >= self.max_variants
            ):
                continue
            values = provider.expand(normalized)
            if values:
                streams.append(values)

        positions = [0] * len(streams)
        while len(variants) < self.max_variants and any(index < len(stream) for index, stream in zip(positions, streams)):
            for stream_index, stream in enumerate(streams):
                while positions[stream_index] < len(stream):
                    value = stream[positions[stream_index]]
                    positions[stream_index] += 1
                    if isinstance(value, str) and value.strip() and self._key(value) not in seen:
                        clean = value.strip()
                        variants.append(clean)
                        seen.add(self._key(clean))
                        break
                if len(variants) >= self.max_variants:
                    return variants
        return variants
