"""Elasticsearch BM25 sparse retrieval adapter."""
from __future__ import annotations

from typing import Any


class SparseRetriever:
    # Receive the Elasticsearch store through constructor injection.
    def __init__(self, store: Any):
        self.store = store

    # Search text through Elasticsearch's configured BM25 index.
    def search(self, query: str, index: str, top_k: int):
        return self.store.search(index, query, top_k)
