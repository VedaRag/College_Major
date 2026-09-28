"""Orchestration for the configurable hybrid VedaRAG retrieval pipeline."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Optional

from .context_refiner import ContextRefiner
from .crag_evaluator import CRAGEvaluation
from .domain_detector import AyurvedaDomainDetector, DomainEvaluation
from .models import RetrievalResult
from .query_expander import QueryExpander
from .query_processor import QueryProcessor
from .query_rewriter import QwenRewriteProvider, QueryRewriter
from .llm.qwen_openrouter import QwenOpenRouterProvider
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
    crag_evaluation: CRAGEvaluation | None
    retrieval_metadata: dict[str, Any] = field(default_factory=dict)
    normalized_query: str = ""
    domain_evaluation: DomainEvaluation | None = None

    @property
    def crag_decision(self) -> str | None:
        return self.crag_evaluation.decision if self.crag_evaluation else None

    @property
    def domain_decision(self) -> str:
        return self.domain_evaluation.decision if self.domain_evaluation else "IN_SCOPE"

    def to_dict(self) -> dict[str, Any]:
        return {
            "original_query": self.original_query,
            "normalized_query": self.normalized_query,
            "final_query": self.final_query,
            "query_variants": list(self.query_variants),
            "results": list(self.results),
            "crag_evaluation": self.crag_evaluation,
            "crag_decision": self.crag_decision,
            "domain_decision": self.domain_decision,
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
        domain_detector: AyurvedaDomainDetector | None = None,
    ):
        self.dense = dense_retriever
        self.sparse = sparse_retriever
        self.reranker = reranker
        self.crag = crag_evaluator
        self.config = config or RetrievalConfig()
        self.query_processor = query_processor or QueryProcessor()
        self.query_expander = query_expander or QueryExpander()
        # The provider is optional at runtime: absent credentials/service failure returns None.
        self.query_rewriter = query_rewriter or QueryRewriter(QwenRewriteProvider(QwenOpenRouterProvider()))
        self.context_refiner = context_refiner or ContextRefiner()
        self.domain_detector = domain_detector or AyurvedaDomainDetector()

    def retrieve(
        self,
        query: str,
        dense_collection: str | None = None,
        sparse_index: str | None = None,
        candidate_k: int | None = None,
        final_k: int | None = None,
    ) -> RetrievalResponse:
        processed = self.query_processor.process(query)
        domain = self.domain_detector.evaluate(processed)
        if domain.decision == "OUT_OF_SCOPE":
            return self._out_of_scope_response(processed, domain)

        collection = dense_collection or self.config.dense_collection
        index = sparse_index or self.config.sparse_index
        if not collection or not index:
            raise ValueError("dense_collection and sparse_index must be supplied by configuration")

        candidate_limit = candidate_k or self.config.candidate_k
        result_limit = final_k or self.config.final_k
        active_query = processed.normalized_query
        expansion = self.query_expander.expand_with_metadata(processed)
        variants = expansion.variants
        debug: dict[str, Any] = {
            "attempts": [], "collection": collection, "index": index,
            "original_query": processed.original_query, "normalized_query": processed.normalized_query,
            "domain_decision": domain.decision, "domain_reason": domain.reason,
            "expansion_providers": [expansion.provider_info],
        }
        rewrite_attempts = 0
        rewrite_applied = False
        used_ambiguous_expansion = False
        if domain.decision == "AMBIGUOUS_QUERY":
            candidate_limit += self.config.ambiguous_additional_k
            debug["domain_ambiguity_expansion_used"] = True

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
                "crag_reason": evaluation.reason,
            })

            if evaluation.decision == "ambiguous" and not used_ambiguous_expansion:
                used_ambiguous_expansion = True
                candidate_limit += self.config.ambiguous_additional_k
                continue

            if evaluation.decision != "incorrect" or rewrite_attempts >= self.config.max_rewrite_attempts:
                break

            rewritten = self.query_rewriter.rewrite(active_query, evaluation, rewrite_attempts, results=reranked)
            if not rewritten:
                debug["rewrite_stopped"] = "No distinct rewrite was supplied."
                break
            rewrite_attempts += 1
            rewrite_applied = True
            processed = self.query_processor.process(rewritten)
            active_query = processed.normalized_query
            expansion = self.query_expander.expand_with_metadata(processed)
            variants = expansion.variants
            debug["expansion_providers"].append(expansion.provider_info)

        context = self.context_refiner.refine(reranked, limit=result_limit)
        debug["rewrite_attempts"] = rewrite_attempts
        debug["rewrite_applied"] = rewrite_applied
        debug["ambiguous_expansion_used"] = used_ambiguous_expansion
        debug["final_query"] = active_query
        debug["query_variants"] = list(variants)
        debug["crag_decision"] = evaluation.decision
        debug["crag_reason"] = evaluation.reason
        return RetrievalResponse(
            original_query=query,
            final_query=active_query,
            query_variants=variants,
            results=context,
            crag_evaluation=evaluation,
            retrieval_metadata=debug,
            normalized_query=self.query_processor.process(query).normalized_query,
            domain_evaluation=domain,
        )

    def _out_of_scope_response(self, processed: Any, domain: DomainEvaluation) -> RetrievalResponse:
        """Stop before every retrieval and rewriting component for external questions."""
        metadata = {
            "attempts": [], "original_query": processed.original_query,
            "normalized_query": processed.normalized_query, "final_query": processed.normalized_query,
            "query_variants": [processed.normalized_query], "domain_decision": domain.decision,
            "domain_reason": domain.reason, "crag_decision": None, "crag_reason": None,
            "rewrite_attempts": 0, "rewrite_applied": False, "expansion_providers": [],
            "message": "This corpus is focused on Ayurveda and cannot answer out-of-domain questions.",
        }
        return RetrievalResponse(
            original_query=processed.original_query, final_query=processed.normalized_query,
            query_variants=[processed.normalized_query], results=[], crag_evaluation=None,
            retrieval_metadata=metadata, normalized_query=processed.normalized_query,
            domain_evaluation=domain,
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
