"""Lazy BGE-M3 embedding adapter."""
from __future__ import annotations

from typing import Any, Sequence


class BGEM3Embeddings:
    # Store embedding configuration without downloading a model.
    def __init__(self, model_name: str = "BAAI/bge-m3", device: str = "auto", batch_size: int = 32, model: Any = None):
        self.model_name, self.device, self.batch_size, self._model = model_name, device, batch_size, model

    # Lazily construct LangChain's configured HuggingFace embedding model.
    @property
    def model(self) -> Any:
        if self._model is None:
            from langchain_huggingface import HuggingFaceEmbeddings
            device = self.device
            if device == "auto":
                try:
                    import torch
                    device = "cuda" if torch.cuda.is_available() else "cpu"
                except ImportError:
                    device = "cpu"
            self._model = HuggingFaceEmbeddings(model_name=self.model_name, model_kwargs={"device": device}, encode_kwargs={"batch_size": self.batch_size, "normalize_embeddings": True})
        return self._model

    # Embed a batch of document texts.
    def embed_documents(self, texts: Sequence[str]) -> list[list[float]]:
        return [list(vector) for vector in self.model.embed_documents(list(texts))]

    # Embed one query with the same BGE-M3 model.
    def embed_query(self, text: str) -> list[float]:
        return list(self.model.embed_query(text))

    # Detect the produced vector dimension from a real model response.
    def dimension(self) -> int:
        return len(self.embed_query("dimension probe"))
