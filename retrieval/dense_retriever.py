"""Qdrant dense retrieval adapter; no client is created during import."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from .models import RetrievalResult


class DenseRetriever:
    def __init__(self, embedding_model: Any, qdrant_client: Any, **search_kwargs: Any):
        self.embedding_model = embedding_model
        self.qdrant_client = qdrant_client
        self.search_kwargs = search_kwargs

    def search(self, query: str, collection_name: str, top_k: int = 20) -> list[RetrievalResult]:
        vector = self.embedding_model.encode(query)
        if hasattr(vector, "tolist"):
            vector = vector.tolist()
        if hasattr(self.qdrant_client, "search"):
            points = self.qdrant_client.search(
                collection_name=collection_name, query_vector=vector, limit=top_k,
                **self.search_kwargs,
            )
        elif hasattr(self.qdrant_client, "query_points"):
            response = self.qdrant_client.query_points(
                collection_name=collection_name, query=vector, limit=top_k,
                **self.search_kwargs,
            )
            points = getattr(response, "points", response)
        else:
            raise TypeError("qdrant_client must provide search() or query_points()")
        return [self._convert_point(point) for point in points]

    @staticmethod
    def _convert_point(point: Any) -> RetrievalResult:
        if isinstance(point, Mapping):
            payload, score, point_id = point.get("payload"), point.get("score", 0.0), point.get("id")
        else:
            payload, score, point_id = getattr(point, "payload", None), getattr(point, "score", 0.0), getattr(point, "id", None)
        return RetrievalResult.from_payload(payload, score, fallback_chunk_id=str(point_id or ""))
