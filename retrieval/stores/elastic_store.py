"""Direct Elasticsearch BM25 index management and batch indexing."""
from __future__ import annotations

from typing import Any, Sequence

from retrieval.schemas import DocumentChunk, RetrievalResult


class ElasticsearchStore:
    # Keep an Elasticsearch client supplied by the composition root.
    def __init__(self, client: Any):
        self.client = client

    # Create a text-only BM25 index when it is absent.
    def ensure_index(self, index: str, recreate: bool = False) -> None:
        if self.client.indices.exists(index=index):
            if not recreate:
                return
            self.client.indices.delete(index=index)
        body = {"settings": {"similarity": {"default": {"type": "BM25"}}}, "mappings": {"properties": {"text": {"type": "text"}, "chunk_id": {"type": "keyword"}, "document_id": {"type": "keyword"}, "language": {"type": "keyword"}, "metadata": {"type": "object", "enabled": True}}}}
        self.client.indices.create(index=index, **body)

    # Index chunks in one bulk request with their original payloads.
    def upsert(self, index: str, chunks: Sequence[DocumentChunk]) -> None:
        from elasticsearch.helpers import bulk
        actions = [{"_op_type": "index", "_index": index, "_id": str(chunk.chunk_id), "_source": chunk.to_payload()} for chunk in chunks]
        if actions:
            bulk(self.client, actions)

    # Run an Elasticsearch match query using its BM25 scorer.
    def search(self, index: str, query: str, limit: int) -> list[RetrievalResult]:
        response = self.client.search(index=index, size=limit, query={"match": {"text": query}})
        return [RetrievalResult(str(hit["_source"].get("chunk_id") or hit.get("_id")), hit["_source"].get("document_id"), hit["_source"].get("text", ""), float(hit.get("_score", 0.0)), dict(hit["_source"])) for hit in response.get("hits", {}).get("hits", [])]
