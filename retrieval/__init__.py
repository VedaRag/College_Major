"""Canonical VedaRAG retrieval package."""

from .retrieval.pipeline import Retriever
from .retrieval.rrf import reciprocal_rank_fusion

__all__ = ["Retriever", "reciprocal_rank_fusion"]
