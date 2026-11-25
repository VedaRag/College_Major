"""Lazy BGE-M3 embedding adapter with thread-safe query vector caching and batch query encoding."""
from __future__ import annotations

from collections import OrderedDict
import threading
from typing import Any, Sequence


class BGEM3Embeddings:
    # Store embedding configuration without downloading a model.
    def __init__(
        self,
        model_name: str = "BAAI/bge-m3",
        device: str = "auto",
        batch_size: int = 32,
        model: Any = None,
        cache_size: int = 256,
    ):
        self.model_name = model_name
        self.device = device
        self.batch_size = batch_size
        self._model = model
        self._cache_size = max(0, cache_size)
        self._query_cache: OrderedDict[str, list[float]] = OrderedDict()
        self._lock = threading.RLock()

    # Lazily construct LangChain's configured HuggingFace embedding model.
    @property
    def model(self) -> Any:
        if self._model is None:
            with self._lock:
                if self._model is None:
                    from langchain_huggingface import HuggingFaceEmbeddings

                    device = self.device
                    if device == "auto":
                        try:
                            import torch

                            device = "cuda" if torch.cuda.is_available() else "cpu"
                        except ImportError:
                            device = "cpu"
                    self._model = HuggingFaceEmbeddings(
                        model_name=self.model_name,
                        model_kwargs={"device": device},
                        encode_kwargs={"batch_size": self.batch_size, "normalize_embeddings": True},
                    )
        return self._model

    def _cache_get(self, key: str) -> list[float] | None:
        if not self._cache_size:
            return None
        with self._lock:
            vec = self._query_cache.get(key)
            if vec is not None:
                self._query_cache.move_to_end(key)
                return list(vec)
            return None

    def _cache_put(self, key: str, vector: list[float]) -> None:
        if not self._cache_size:
            return
        with self._lock:
            self._query_cache[key] = list(vector)
            self._query_cache.move_to_end(key)
            while len(self._query_cache) > self._cache_size:
                self._query_cache.popitem(last=False)

    # Embed a batch of document texts.
    def embed_documents(self, texts: Sequence[str]) -> list[list[float]]:
        if not texts:
            return []
        return [list(vector) for vector in self.model.embed_documents(list(texts))]

    # Embed one query with the same BGE-M3 model, using an in-memory LRU cache.
    def embed_query(self, text: str) -> list[float]:
        key = " ".join(text.strip().split())
        cached = self._cache_get(key)
        if cached is not None:
            return cached
        vector = list(self.model.embed_query(text))
        self._cache_put(key, vector)
        return vector

    # Batch-embed multiple query variants in a single model forward pass when possible.
    def embed_queries(self, texts: Sequence[str]) -> dict[str, list[float]]:
        results: dict[str, list[float]] = {}
        missing_texts: list[str] = []
        missing_keys: list[str] = []

        for text in texts:
            if text in results:
                continue
            key = " ".join(text.strip().split())
            cached = self._cache_get(key)
            if cached is not None:
                results[text] = cached
            else:
                missing_texts.append(text)
                missing_keys.append(key)

        if missing_texts:
            if len(missing_texts) > 1 and hasattr(self.model, "embed_documents"):
                vectors = self.embed_documents(missing_texts)
            else:
                vectors = [list(self.model.embed_query(t)) for t in missing_texts]
            for text, key, vec in zip(missing_texts, missing_keys, vectors):
                self._cache_put(key, vec)
                results[text] = vec

        return results

    # Detect the produced vector dimension from a real model response.
    def dimension(self) -> int:
        return len(self.embed_query("dimension probe"))
