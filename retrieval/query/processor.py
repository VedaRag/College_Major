"""Intent-preserving query normalization."""
from __future__ import annotations

import re
import unicodedata


class QueryProcessor:
    # Normalize Unicode, whitespace, and case without changing query intent.
    def process(self, query: str) -> str:
        if not isinstance(query, str):
            raise TypeError("query must be a string")
        normalized = re.sub(r"\s+", " ", unicodedata.normalize("NFKC", query)).strip().casefold()
        if not normalized:
            raise ValueError("query must not be empty")
        return normalized
