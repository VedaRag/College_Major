"""Direct Qdrant collection management and batch upserts."""
from __future__ import annotations

import hashlib
from typing import Any, Sequence

from retrieval.schemas import DocumentChunk, RetrievalResult


class QdrantStore:
    # Keep a client supplied by the composition root.
    def __init__(self, client: Any):
        self.client = client

    # Return a stable UUID-shaped point identifier for each chunk id.
    def point_id(self, chunk_id: str) -> str:
        return str(__import__("uuid").UUID(bytes=hashlib.md5(chunk_id.encode("utf-8")).digest()))

    # Create a collection or reject a mismatched existing vector size.
    def ensure_collection(self, name: str, dimension: int, recreate: bool = False) -> None:
        from qdrant_client.models import Distance, VectorParams
        exists = self.client.collection_exists(name) if hasattr(self.client, "collection_exists") else False
        if exists:
            info = self.client.get_collection(name)
            vectors = getattr(getattr(info, "config", None), "params", None)
            current = getattr(getattr(vectors, "vectors", None), "size", None)
            if current is not None and current != dimension:
                if not recreate:
                    raise ValueError(f"Qdrant collection {name!r} has dimension {current}, expected {dimension}; use --recreate explicitly.")
                self.client.recreate_collection(name, vectors_config=VectorParams(size=dimension, distance=Distance.COSINE))
            return
        self.client.create_collection(name, vectors_config=VectorParams(size=dimension, distance=Distance.COSINE))

    # Upsert chunks and vectors into one logical language collection.
    def upsert(self, collection: str, chunks: Sequence[DocumentChunk], vectors: Sequence[Sequence[float]]) -> None:
        from qdrant_client.models import PointStruct
        if len(chunks) != len(vectors):
            raise ValueError("chunk and vector counts must match")
        points = [PointStruct(id=self.point_id(str(chunk.chunk_id)), vector=list(vector), payload=chunk.to_payload()) for chunk, vector in zip(chunks, vectors)]
        if points:
            self.client.upsert(collection_name=collection, points=points, wait=True)

    # Search one Qdrant collection using a supplied query vector.
    def search(self, collection: str, vector: Sequence[float], limit: int) -> list[RetrievalResult]:
        response = self.client.query_points(collection_name=collection, query=list(vector), limit=limit) if hasattr(self.client, "query_points") else self.client.search(collection_name=collection, query_vector=list(vector), limit=limit)
        points = getattr(response, "points", response)
        results = []
        for point in points:
            payload = dict(_field(point, "payload", {}) or {})
            results.append(RetrievalResult(str(payload.get("chunk_id") or _field(point, "id", "")), payload.get("document_id"), payload.get("text", ""), float(_field(point, "score", 0.0)), payload))
        return results


def _field(value: Any, name: str, default: Any) -> Any:
    """Read Qdrant objects and mapping-shaped client responses uniformly."""
    return value.get(name, default) if isinstance(value, dict) else getattr(value, name, default)
