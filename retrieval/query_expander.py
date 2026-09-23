"""Extension point for optional terminology and translation expansion."""

from __future__ import annotations

from collections.abc import Callable, Iterable

from .query_processor import ProcessedQuery

ExpansionProvider = Callable[[ProcessedQuery], Iterable[str]]


class QueryExpander:
    def __init__(self, providers: Iterable[ExpansionProvider] | None = None):
        self.providers = list(providers or [])

    def expand(self, processed_query: ProcessedQuery) -> list[str]:
        """Return retrieval variants, always retaining the normalized original."""
        variants = [processed_query.normalized_query]
        for provider in self.providers:
            for variant in provider(processed_query) or []:
                if isinstance(variant, str) and variant.strip():
                    variants.append(variant.strip())
        return _unique_variants(variants)


def _unique_variants(variants: Iterable[str]) -> list[str]:
    unique: list[str] = []
    seen: set[str] = set()
    for variant in variants:
        key = variant.casefold()
        if key not in seen:
            seen.add(key)
            unique.append(variant)
    return unique
