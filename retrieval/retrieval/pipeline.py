"""Bounded hybrid retrieval control flow."""
from __future__ import annotations

from typing import Any

from retrieval.config import Settings
from retrieval.schemas import RetrievalResponse
from retrieval.retrieval.rrf import reciprocal_rank_fusion


class Retriever:
    # Inject all retrieval stages to make production and tests independently configurable.
    def __init__(self, dense_retriever: Any, sparse_retriever: Any, reranker: Any, crag_evaluator: Any, query_processor: Any, query_expander: Any, query_rewriter: Any, domain_classifier: Any, context_refiner: Any, settings: Settings):
        self.dense, self.sparse, self.reranker, self.crag = dense_retriever, sparse_retriever, reranker, crag_evaluator
        self.processor, self.expander, self.rewriter, self.classifier, self.refiner, self.settings = query_processor, query_expander, query_rewriter, domain_classifier, context_refiner, settings

    # Retrieve evidence with one ambiguous broadening pass and bounded incorrect rewrites.
    def retrieve(self, query: str, language: str | None = None, stage: str = "final", k: int | None = None) -> RetrievalResponse:
        normalized = self.processor.process(query)
        domain = self.classifier.classify(normalized)
        if domain.decision == "out_of_scope":
            return RetrievalResponse(query, normalized, normalized, [normalized], domain.decision, [], None, {"message": "This corpus is focused on Ayurveda.", "rewrite_attempts": 0})
        collection, index = self.settings.collections_for(language)
        active, variants, candidates, rewrites, broadened, metadata = normalized, self.expander.expand(normalized), self.settings.candidate_k, 0, False, {"attempts": []}
        while True:
            dense = [self.dense.search(variant, collection, candidates) for variant in variants]
            sparse = [self.sparse.search(variant, index, candidates) for variant in variants]
            fused = reciprocal_rank_fusion([*dense, *sparse], self.settings.rrf_k)
            if stage == "dense":
                reranked, evaluation = (dense[0] if dense else []), None
                break
            if stage == "bm25":
                reranked, evaluation = (sparse[0] if sparse else []), None
                break
            if stage == "rrf":
                reranked, evaluation = fused, None
                break
            reranked = self.reranker.rerank(active, fused, self.settings.final_k)
            if stage == "reranked":
                evaluation = None
                break
            evaluation = self.crag.evaluate(active, reranked)
            metadata["attempts"].append({"query": active, "candidate_k": candidates, "crag_decision": evaluation.decision})
            if evaluation.decision == "correct":
                break
            if evaluation.decision == "ambiguous" and not broadened:
                candidates += self.settings.ambiguous_additional_k
                broadened = True
                continue
            if evaluation.decision == "incorrect" and rewrites < self.settings.max_rewrite_attempts:
                rewritten = self.rewriter.rewrite(active, evaluation, reranked, rewrites)
                if rewritten:
                    active = self.processor.process(rewritten)
                    variants = self.expander.expand(active)
                    rewrites += 1
                    continue
            break
        metadata.update({"rewrite_attempts": rewrites, "candidate_broadened": broadened, "collection": collection, "index": index, "stage": stage})
        return RetrievalResponse(query, normalized, active, variants, domain.decision, self.refiner.refine(reranked, k or self.settings.final_k), evaluation, metadata)
