"""BGE-M3 to Qdrant dense retrieval adapter."""
from __future__ import annotations

from typing import Any


class DenseRetriever:
    # Receive embedding and Qdrant adapters through constructor injection.
    def __init__(self, embedding_model: Any, store: Any):
        self.embedding_model, self.store = embedding_model, store

    # Embed and search a language collection for dense candidates.
    def search(self, query: str, collection: str, top_k: int):
        return self.store.search(collection, self.embedding_model.embed_query(query), top_k)
