"""Query normalization with room for language and script detection later."""

from __future__ import annotations

from dataclasses import dataclass, field
import re
import unicodedata
from typing import Any, Optional


@dataclass(frozen=True)
class ProcessedQuery:
    original_query: str
    normalized_query: str
    language: Optional[str] = None
    script: Optional[str] = None
    attributes: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "original_query": self.original_query,
            "normalized_query": self.normalized_query,
            "language": self.language,
            "script": self.script,
            "attributes": dict(self.attributes),
        }


class QueryProcessor:
    def process(
        self,
        query: str,
        *,
        language: Optional[str] = None,
        script: Optional[str] = None,
        attributes: Optional[dict[str, Any]] = None,
    ) -> ProcessedQuery:
        if not isinstance(query, str):
            raise TypeError("query must be a string")
        normalized = re.sub(r"\s+", " ", unicodedata.normalize("NFKC", query)).strip()
        if not normalized:
            raise ValueError("query must not be empty")
        return ProcessedQuery(
            original_query=query,
            normalized_query=normalized.casefold(),
            language=language,
            script=script,
            attributes=dict(attributes or {}),
        )
