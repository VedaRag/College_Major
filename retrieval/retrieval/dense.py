"""BGE-M3 to Qdrant dense retrieval adapter."""
from __future__ import annotations

from typing import Any, Sequence


class DenseRetriever:
    # Receive embedding and Qdrant adapters through constructor injection.
    def __init__(self, embedding_model: Any, store: Any):
        self.embedding_model, self.store = embedding_model, store

    # Expose the two expensive operations separately so one query embedding can
    # serve every language collection in a retrieval pass.
    def embed_query(self, query: str):
        return self.embedding_model.embed_query(query)

    # Batch-embed multiple query variants in one call when supported by the embedding model.
    def embed_queries(self, queries: Sequence[str]) -> dict[str, Any]:
        if hasattr(self.embedding_model, "embed_queries"):
            return self.embedding_model.embed_queries(queries)
        return {variant: self.embed_query(variant) for variant in queries}

    def search_vector(self, collection: str, vector: Any, top_k: int):
        return self.store.search(collection, vector, top_k)

    # Embed and search a language collection for dense candidates.
    def search(self, query: str, collection: str, top_k: int):
        return self.search_vector(collection, self.embed_query(query), top_k)
