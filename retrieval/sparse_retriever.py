"""Elasticsearch BM25 retrieval adapter; connection ownership stays external."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from .models import RetrievalResult


class SparseRetriever:
    def __init__(self, elasticsearch_client: Any, text_field: str = "text", **search_kwargs: Any):
        self.elasticsearch_client = elasticsearch_client
        self.text_field = text_field
        self.search_kwargs = search_kwargs

    def search(self, query: str, index_name: str, top_k: int = 20) -> list[RetrievalResult]:
        response = self.elasticsearch_client.search(
            index=index_name,
            body={"size": top_k, "query": {"match": {self.text_field: query}}},
            **self.search_kwargs,
        )
        hits = response.get("hits", {}).get("hits", [])
        return [self._convert_hit(hit) for hit in hits]

    @staticmethod
    def _convert_hit(hit: Mapping[str, Any]) -> RetrievalResult:
        return RetrievalResult.from_payload(
            hit.get("_source"), hit.get("_score", 0.0),
            fallback_chunk_id=str(hit.get("_id") or ""),
        )
