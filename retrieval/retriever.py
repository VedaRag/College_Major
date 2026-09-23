"""Orchestration for the configurable hybrid VedaRAG retrieval pipeline."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Optional

from .context_refiner import ContextRefiner
from .crag_evaluator import CRAGEvaluation
from .models import RetrievalResult
from .query_expander import QueryExpander
from .query_processor import QueryProcessor
from .query_rewriter import QueryRewriter
from .rrf_fusion import reciprocal_rank_fusion


@dataclass(frozen=True)
class RetrievalConfig:
    dense_collection: Optional[str] = None
    sparse_index: Optional[str] = None
    candidate_k: int = 50
    final_k: int = 10
    rrf_k: int = 60
    max_rewrite_attempts: int = 1
    ambiguous_additional_k: int = 25


@dataclass(frozen=True)
class RetrievalResponse:
    original_query: str
    final_query: str
    query_variants: list[str]
    results: list[RetrievalResult]
    crag_evaluation: CRAGEvaluation
    retrieval_metadata: dict[str, Any] = field(default_factory=dict)

    @property
    def crag_decision(self) -> str:
        return self.crag_evaluation.decision

    def to_dict(self) -> dict[str, Any]:
        return {
            "original_query": self.original_query,
            "final_query": self.final_query,
            "query_variants": list(self.query_variants),
            "results": list(self.results),
            "crag_evaluation": self.crag_evaluation,
            "crag_decision": self.crag_decision,
            "retrieval_metadata": dict(self.retrieval_metadata),
        }

    def __getitem__(self, key: str) -> Any:
        """Compatibility for callers using the original dict-style result."""
        return self.to_dict()[key]


class Retriever:
    def __init__(
        self,
        dense_retriever: Any,
        sparse_retriever: Any,
        reranker: Any,
        crag_evaluator: Any,
        *,
        config: RetrievalConfig | None = None,
        query_processor: QueryProcessor | None = None,
        query_expander: QueryExpander | None = None,
        query_rewriter: QueryRewriter | None = None,
        context_refiner: ContextRefiner | None = None,
    ):
        self.dense = dense_retriever
        self.sparse = sparse_retriever
        self.reranker = reranker
        self.crag = crag_evaluator
        self.config = config or RetrievalConfig()
        self.query_processor = query_processor or QueryProcessor()
        self.query_expander = query_expander or QueryExpander()
        self.query_rewriter = query_rewriter or QueryRewriter()
        self.context_refiner = context_refiner or ContextRefiner()

    def retrieve(
        self,
        query: str,
        dense_collection: str | None = None,
        sparse_index: str | None = None,
        candidate_k: int | None = None,
        final_k: int | None = None,
    ) -> RetrievalResponse:
        collection = dense_collection or self.config.dense_collection
        index = sparse_index or self.config.sparse_index
        if not collection or not index:
            raise ValueError("dense_collection and sparse_index must be supplied by configuration")

        candidate_limit = candidate_k or self.config.candidate_k
        result_limit = final_k or self.config.final_k
        processed = self.query_processor.process(query)
        active_query = processed.normalized_query
        variants = self.query_expander.expand(processed)
        debug: dict[str, Any] = {"attempts": [], "collection": collection, "index": index}
        rewrite_attempts = 0
        used_ambiguous_expansion = False

        while True:
            reranked, counts = self._search_and_rerank(
                active_query, variants, collection, index, candidate_limit, result_limit
            )
            evaluation = self.crag.evaluate(active_query, reranked)
            debug["attempts"].append({
                "query": active_query,
                "variants": list(variants),
                "candidate_k": candidate_limit,
                "dense_count": counts["dense"],
                "sparse_count": counts["sparse"],
                "fused_count": counts["fused"],
                "reranked_count": len(reranked),
                "crag_decision": evaluation.decision,
            })

            if evaluation.decision == "ambiguous" and not used_ambiguous_expansion:
                used_ambiguous_expansion = True
                candidate_limit += self.config.ambiguous_additional_k
                continue

            if evaluation.decision != "incorrect" or rewrite_attempts >= self.config.max_rewrite_attempts:
                break

            rewritten = self.query_rewriter.rewrite(active_query, evaluation, rewrite_attempts)
            if not rewritten or rewritten.casefold().strip() == active_query.casefold().strip():
                debug["rewrite_stopped"] = "No distinct rewrite was supplied."
                break
            rewrite_attempts += 1
            processed = self.query_processor.process(rewritten)
            active_query = processed.normalized_query
            variants = self.query_expander.expand(processed)

        context = self.context_refiner.refine(reranked, limit=result_limit)
        debug["rewrite_attempts"] = rewrite_attempts
        debug["ambiguous_expansion_used"] = used_ambiguous_expansion
        return RetrievalResponse(
            original_query=query,
            final_query=active_query,
            query_variants=variants,
            results=context,
            crag_evaluation=evaluation,
            retrieval_metadata=debug,
        )

    def _search_and_rerank(
        self,
        query: str,
        variants: list[str],
        collection: str,
        index: str,
        candidate_k: int,
        final_k: int,
    ) -> tuple[list[RetrievalResult], dict[str, int]]:
        dense_lists = [self.dense.search(variant, collection, candidate_k) for variant in variants]
        sparse_lists = [self.sparse.search(variant, index, candidate_k) for variant in variants]
        fused = reciprocal_rank_fusion([*dense_lists, *sparse_lists], k=self.config.rrf_k)
        reranked = self.reranker.rerank(query, fused, final_k)
        return reranked, {
            "dense": sum(len(results) for results in dense_lists),
            "sparse": sum(len(results) for results in sparse_lists),
            "fused": len(fused),
        }
