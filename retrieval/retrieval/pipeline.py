"""Bounded hybrid retrieval control flow with parallel store queries, live stage callbacks, and non-overlapping timing leaves."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
import logging
from time import perf_counter
from typing import Any, Callable

from retrieval.config import Settings
from retrieval.query.processor import preserves_sanskrit_concepts
from retrieval.retrieval.concept_disambiguation import ConceptDisambiguator
from retrieval.retrieval.rrf import reciprocal_rank_fusion
from retrieval.schemas import CRAGEvaluation, RetrievalResponse


logger = logging.getLogger(__name__)

ProgressCallback = Callable[[dict[str, Any]], None]


class Retriever:
    def __init__(
        self,
        dense_retriever: Any,
        sparse_retriever: Any,
        reranker: Any,
        crag_evaluator: Any,
        query_processor: Any,
        query_expander: Any,
        query_rewriter: Any,
        domain_classifier: Any,
        context_refiner: Any,
        settings: Settings,
        noise_filter: Any = None,
    ):
        self.dense, self.sparse, self.reranker, self.crag = (
            dense_retriever,
            sparse_retriever,
            reranker,
            crag_evaluator,
        )
        self.processor, self.expander, self.rewriter, self.classifier, self.refiner, self.settings = (
            query_processor,
            query_expander,
            query_rewriter,
            domain_classifier,
            context_refiner,
            settings,
        )
        self.noise_filter = noise_filter
        self.concept_disambiguator = ConceptDisambiguator()

    @staticmethod
    def _emit_progress(
        callback: ProgressCallback | None,
        stage: str,
        step: int,
        total_steps: int,
        progress: int,
        message: str,
        detail: str | None = None,
        extra: dict[str, Any] | None = None,
    ) -> None:
        if callback is None:
            return
        try:
            callback(
                {
                    "stage": stage,
                    "step": step,
                    "total_steps": total_steps,
                    "progress": progress,
                    "message": message,
                    "detail": detail,
                    **(extra or {}),
                }
            )
        except Exception:  # Never allow a telemetry listener to break retrieval.
            logger.debug("Progress callback raised an exception for stage=%s", stage, exc_info=True)

    @staticmethod
    def _normalized_query(processed: Any) -> str:
        normalized = getattr(processed, "normalized_query", processed)
        if not isinstance(normalized, str):
            raise TypeError("processor.process() must provide a string normalized_query")
        return normalized

    def _targets_for(self, language: str | None, processed: Any) -> tuple[tuple[str, str], ...]:
        """Search all Qdrant collections and matching Elasticsearch indexes
        for every supported query language.
        """
        return (
            (
                self.settings.qdrant_collection_english,
                self.settings.elasticsearch_index_english,
            ),
            (
                self.settings.qdrant_collection_sanskrit,
                self.settings.elasticsearch_index_sanskrit,
            ),
            (
                self.settings.qdrant_collection_other,
                self.settings.elasticsearch_index_other,
            ),
        )

    @staticmethod
    def _combined_results(result_lists: list[list[Any]]) -> list[Any]:
        combined = {}
        for results in result_lists:
            for result in results:
                if result.chunk_id not in combined or result.score > combined[result.chunk_id].score:
                    combined[result.chunk_id] = result
        return sorted(combined.values(), key=lambda result: result.score, reverse=True)

    @staticmethod
    def _add_timing(timings: dict[str, float], name: str, started: float) -> None:
        timings[name] = round(timings.get(name, 0.0) + (perf_counter() - started) * 1000, 2)

    @staticmethod
    def _result_score(result: Any) -> float:
        value = (result.metadata or {}).get("reranker_score", result.score)
        try:
            score = float(value)
        except (TypeError, ValueError):
            return 0.0
        return min(1.0, max(0.0, score)) if value is not None else 0.0

    @staticmethod
    def _is_sanskrit_query(processed: Any) -> bool:
        return (getattr(processed, "language", "") or "").casefold() in {"sanskrit", "sanskrit_mixed"}

    @staticmethod
    def _query_analysis(processed: Any) -> dict[str, str | None]:
        return {
            "script": getattr(processed, "script", None),
            "language": getattr(processed, "language", None),
            "transliteration": getattr(processed, "transliteration", None),
        }

    def _max_workers(self, task_count: int) -> int:
        configured = getattr(self.settings, "retrieval_max_workers", 8) or 8
        return max(1, min(task_count, int(configured)))

    def _dense_results(
        self,
        variants: list[str],
        targets: tuple[tuple[str, str], ...],
        candidates: int,
        timings: dict[str, float],
        cached_vectors: dict[str, Any] | None = None,
    ) -> list[list[Any]]:
        # Embed each unique variant once across retrieval passes and reuse its vector across collections.
        if hasattr(self.dense, "embed_query") and hasattr(self.dense, "search_vector"):
            embed_started = perf_counter()
            vectors: dict[str, Any] = dict(cached_vectors or {})
            missing = [v for v in variants if v not in vectors]
            if missing:
                if len(missing) > 1 and hasattr(self.dense, "embed_queries") and type(self.dense).__name__ == "DenseRetriever":
                    vectors.update(self.dense.embed_queries(missing))
                else:
                    for variant in missing:
                        vectors[variant] = self.dense.embed_query(variant)
            if cached_vectors is not None:
                cached_vectors.update(vectors)
            self._add_timing(timings, "dense_query_embedding", embed_started)

            search_started = perf_counter()
            routes = [(variant, collection) for variant in variants for collection, _ in targets]
            if len(routes) > 1 and type(self.dense).__name__ == "DenseRetriever":
                with ThreadPoolExecutor(max_workers=self._max_workers(len(routes))) as pool:
                    futures = [
                        pool.submit(self.dense.search_vector, collection, vectors[variant], candidates)
                        for variant, collection in routes
                    ]
                    output = [f.result() for f in futures]
            else:
                output = [
                    self.dense.search_vector(collection, vectors[variant], candidates)
                    for variant, collection in routes
                ]
            self._add_timing(timings, "dense_vector_search", search_started)
            return output

        # Retain compatibility with injected legacy adapters used by integrations.
        search_started = perf_counter()
        output = [self.dense.search(variant, collection, candidates) for variant in variants for collection, _ in targets]
        self._add_timing(timings, "dense_legacy_embed_and_search", search_started)
        return output

    def _sparse_results(
        self,
        variants: list[str],
        targets: tuple[tuple[str, str], ...],
        candidates: int,
        timings: dict[str, float],
    ) -> list[list[Any]]:
        started = perf_counter()
        routes = [(variant, index) for variant in variants for _, index in targets]
        if len(routes) > 1 and type(self.sparse).__name__ == "SparseRetriever":
            with ThreadPoolExecutor(max_workers=self._max_workers(len(routes))) as pool:
                futures = [
                    pool.submit(self.sparse.search, variant, index, candidates)
                    for variant, index in routes
                ]
                output = [f.result() for f in futures]
        else:
            output = [self.sparse.search(variant, index, candidates) for variant, index in routes]
        self._add_timing(timings, "bm25_search", started)
        return output

    @staticmethod
    def _annotate_results(results: list[Any], retriever: str, variant: str, target: str) -> list[Any]:
        """Attach non-sensitive provenance without changing source metadata."""
        origin = {"retriever": retriever, "variant": variant, "target": target}
        return [replace(result, metadata={**(result.metadata or {}), "retrieval_origin": origin}) for result in results]

    @staticmethod
    def _variant_reason(variant: str, processed: Any, position: int) -> str:
        if position == 0:
            return "original_normalized_query"
        if variant == getattr(processed, "transliteration", None):
            return "devanagari_to_iast_search_aid"
        if "agni" in variant.casefold() and "agni" not in Retriever._normalized_query(processed).casefold():
            return "sanskrit_inflection_normalization"
        return "bounded_expansion"

    @staticmethod
    def _merge_rewrite_variants(existing: list[str], rewritten: list[str], maximum: int) -> list[str]:
        """Keep the original eligible while admitting a bounded corrective aid."""
        merged: list[str] = []
        for variant in [*existing[:1], *rewritten, *existing[1:]]:
            if variant and variant.casefold() not in {item.casefold() for item in merged}:
                merged.append(variant)
            if len(merged) >= maximum:
                break
        return merged

    def retrieve(
        self,
        query: str,
        language: str | None = None,
        stage: str = "final",
        k: int | None = None,
        progress_callback: ProgressCallback | None = None,
    ) -> RetrievalResponse:
        if stage not in {"dense", "bm25", "rrf", "reranked", "final"}:
            raise ValueError(f"Unsupported retrieval stage: {stage!r}")
        total_started = perf_counter()
        timings: dict[str, float] = {}
        metadata: dict[str, Any] = {
            "attempts": [],
            "timings_ms": timings,
            "timing_notes": {
                "reranker_compute_score": "FlagEmbedding's public compute_score API combines tokenization and inference; they cannot be split without relying on private implementation details."
            },
        }

        self._emit_progress(
            progress_callback,
            stage="query_processing",
            step=1,
            total_steps=4,
            progress=10,
            message="Step 1/4 • Normalizing query & analyzing language/script...",
            detail=f"Analyzing query ({len(query.strip())} chars)",
        )
        started = perf_counter()
        normalized = self.processor.process(query)
        self._add_timing(timings, "query_processing", started)
        active = self._normalized_query(normalized)
        metadata["query_analysis"] = self._query_analysis(normalized)
        if hasattr(normalized, "supported") and not normalized.supported:
            timings["total_retrieval"] = round((perf_counter() - total_started) * 1000, 2)
            metadata["message"] = "Supported queries must be in English, Sanskrit, or a mixture of English and Sanskrit."
            metadata["unsupported_language"] = True
            return RetrievalResponse(
                query,
                active,
                active,
                [],
                "unsupported_language",
                [],
                CRAGEvaluation("incorrect", 0.0, "The query language is unsupported or uncertain.", "unsupported_language"),
                metadata,
            )

        self._emit_progress(
            progress_callback,
            stage="domain_classification",
            step=1,
            total_steps=4,
            progress=18,
            message="Step 1/4 • Verifying Ayurveda domain scope...",
            detail=f"Detected script: {getattr(normalized, 'script', 'latin')} • language: {getattr(normalized, 'language', 'english')}",
        )
        started = perf_counter()
        domain = self.classifier.classify(active)
        self._add_timing(timings, "domain_classification", started)
        if domain.decision == "out_of_scope":
            timings["total_retrieval"] = round((perf_counter() - total_started) * 1000, 2)
            return RetrievalResponse(
                query,
                active,
                active,
                [active],
                domain.decision,
                [],
                None,
                {**metadata, "message": "This corpus is focused on Ayurveda.", "rewrite_attempts": 0},
            )

        started = perf_counter()
        targets = self._targets_for(language, normalized)
        self._add_timing(timings, "target_routing", started)

        self._emit_progress(
            progress_callback,
            stage="query_expansion",
            step=1,
            total_steps=4,
            progress=26,
            message="Step 1/4 • Expanding query variants & routing domain collections...",
            detail=f"Domain: {domain.decision} • Routing across {len(targets)} collections",
        )
        started = perf_counter()
        variants = self.expander.expand(normalized)
        self._add_timing(timings, "query_expansion", started)

        metadata["retrieval_routes"] = {
            "collections": [collection for collection, _ in targets],
            "indexes": [index for _, index in targets],
        }
        metadata["query_variant_trace"] = [
            {"query": variant, "reason": self._variant_reason(variant, normalized, position), "dense": [], "bm25": []}
            for position, variant in enumerate(variants)
        ]
        candidates, rewrites, broadened = self.settings.candidate_k, 0, False
        evidence_pool: dict[str, Any] = {}
        cached_vectors: dict[str, Any] = {}

        while True:
            pass_num = metadata.get("retrieval_passes", 0) + 1
            self._emit_progress(
                progress_callback,
                stage="hybrid_search",
                step=2,
                total_steps=4,
                progress=45 if pass_num == 1 else 78,
                message=(
                    f"Step 2/4 • Executing hybrid dense vector + BM25 search & RRF fusion..."
                    if pass_num == 1
                    else f"Step 3/4 • Running corrective retrieval pass #{pass_num} (top-{candidates} candidates)..."
                ),
                detail=f"{len(variants)} query variant(s) × {len(targets)} collections (candidate_k={candidates})",
                extra={"pass": pass_num, "variants_count": len(variants), "candidate_k": candidates},
            )

            dense = self._dense_results(variants, targets, candidates, timings, cached_vectors=cached_vectors)
            dense_routes = [(variant, collection) for variant in variants for collection, _ in targets]
            dense = [
                self._annotate_results(items, "dense", variant, collection)
                for items, (variant, collection) in zip(dense, dense_routes)
            ]

            sparse = self._sparse_results(variants, targets, candidates, timings)
            sparse_routes = [(variant, index) for variant in variants for _, index in targets]
            sparse = [
                self._annotate_results(items, "bm25", variant, index)
                for items, (variant, index) in zip(sparse, sparse_routes)
            ]

            for entry in metadata["query_variant_trace"]:
                entry["dense"] = [
                    {"collection": collection, "candidate_count": len(items)}
                    for items, (variant, collection) in zip(dense, dense_routes)
                    if variant == entry["query"]
                ]
                entry["bm25"] = [
                    {"index": index, "candidate_count": len(items)}
                    for items, (variant, index) in zip(sparse, sparse_routes)
                    if variant == entry["query"]
                ]
            fusion_lists = [*dense, *sparse]
            metadata["variant_fusion"] = {"mode": "unweighted_rrf"}
            started = perf_counter()
            fused = reciprocal_rank_fusion(fusion_lists, self.settings.rrf_k)
            self._add_timing(timings, "rrf_fusion", started)

            started = perf_counter()
            metadata["stage_candidates"] = {
                "dense": self._combined_results(dense),
                "bm25": self._combined_results(sparse),
                "rrf": fused,
            }
            self._add_timing(timings, "candidate_transformation", started)
            metadata["retrieval_passes"] = pass_num

            if stage == "dense":
                reranked, evaluation = self._combined_results(dense), None
                break
            if stage == "bm25":
                reranked, evaluation = self._combined_results(sparse), None
                break
            if stage == "rrf":
                reranked, evaluation = fused, None
                break

            reranker_input = fused[: max(1, self.settings.reranker_max_candidates)]
            started = perf_counter()
            if self.noise_filter is not None:
                reranker_input, filter_report = self.noise_filter.filter(reranker_input)
            else:
                filter_report = {
                    "enabled": False,
                    "before": len(reranker_input),
                    "after": len(reranker_input),
                    "reasons": {},
                    "flagged": [],
                }
            metadata["noise_filter"] = {
                **filter_report,
                "flagged": filter_report.get("flagged", [])[: max(0, self.settings.noise_filter_preview_limit)],
            }
            self._add_timing(timings, "noise_filtering", started)
            logger.info(
                "Noise filter candidates: before=%s after=%s dry_run=%s fallback=%s reasons=%s",
                filter_report.get("before"),
                filter_report.get("after"),
                filter_report.get("dry_run"),
                filter_report.get("fallback_used", False),
                filter_report.get("reasons", {}),
            )

            self._emit_progress(
                progress_callback,
                stage="reranking",
                step=3,
                total_steps=4,
                progress=65 if pass_num == 1 else 82,
                message=f"Step 3/4 • Cross-encoder reranking {len(reranker_input)} filtered passages...",
                detail=f"Fused {len(fused)} candidates → {len(reranker_input)} clean passages for BGE reranker",
                extra={"fused_count": len(fused), "reranker_input_count": len(reranker_input)},
            )

            started = perf_counter()
            reranked = self.reranker.rerank(active, reranker_input, self.settings.final_k)
            reranked = sorted(reranked, key=lambda item: item.score, reverse=True)
            self._add_timing(timings, "reranker_total", started)
            timings["reranker_inference"] = timings["reranker_total"]
            for key, attribute in (
                ("reranker_initialization", "last_initialization_ms"),
                ("reranker_compute_score", "last_compute_score_ms"),
                ("reranker_score_mapping", "last_score_mapping_ms"),
            ):
                value = getattr(self.reranker, attribute, None)
                if isinstance(value, (int, float)):
                    timings[key] = round(timings.get(key, 0.0) + value, 2)
            metadata["stage_candidates"]["cross_encoder_reranked_pre_disambiguation"] = reranked

            started = perf_counter()
            reranked, disambiguation_report = self.concept_disambiguator.apply(active, reranked)
            metadata["concept_disambiguation"] = disambiguation_report
            metadata["stage_candidates"]["reranked"] = reranked
            self._add_timing(timings, "concept_disambiguation", started)
            if stage == "reranked":
                evaluation = None
                break

            for result in reranked:
                previous = evidence_pool.get(result.chunk_id)
                if previous is None or self._result_score(result) > self._result_score(previous):
                    evidence_pool[result.chunk_id] = result
            combined_evidence = sorted(
                evidence_pool.values(), key=lambda item: self._result_score(item), reverse=True
            )

            started = perf_counter()
            evaluation = self.crag.evaluate(self._normalized_query(normalized), combined_evidence)
            self._add_timing(timings, "crag_evaluation", started)

            self._emit_progress(
                progress_callback,
                stage="crag_evaluation",
                step=3,
                total_steps=4,
                progress=76 if evaluation.decision == "correct" else 80,
                message=f"Step 3/4 • CRAG grounding check: {evaluation.decision.upper()} (top score: {evaluation.score * 100:.1f}%)...",
                detail=evaluation.reason,
                extra={"crag_decision": evaluation.decision, "crag_score": evaluation.score},
            )

            metadata["stage_candidates"]["combined_evidence"] = combined_evidence
            metadata["attempts"].append(
                {
                    "query": active,
                    "candidate_k": candidates,
                    "crag_decision": evaluation.decision,
                    "diagnostic_reason": getattr(evaluation, "diagnostic_reason", None),
                    "evidence_count": len(combined_evidence),
                }
            )
            reranked = combined_evidence
            if evaluation.decision == "correct":
                break
            # If partial support with strong reranker score is already achieved, avoid slow redundant passes
            if (
                evaluation.decision == "ambiguous"
                and getattr(evaluation, "diagnostic_reason", None) == "partial_support"
                and evaluation.score >= self.settings.crag_correct_threshold
            ):
                break
            if evaluation.decision == "ambiguous" and not broadened:
                candidates += self.settings.ambiguous_additional_k
                broadened = True
                continue
            if evaluation.decision in {"incorrect", "ambiguous"} and rewrites < self.settings.max_rewrite_attempts:
                self._emit_progress(
                    progress_callback,
                    stage="corrective_retrieval",
                    step=3,
                    total_steps=4,
                    progress=83,
                    message="Step 3/4 • Refining query via CRAG corrective rewriter...",
                    detail=f"Attempt {rewrites + 1}/{self.settings.max_rewrite_attempts}",
                )
                started = perf_counter()
                rewritten = self.rewriter.rewrite(active, evaluation, reranked, rewrites)
                self._add_timing(timings, "query_rewrite", started)
                if rewritten:
                    started = perf_counter()
                    processed = self.processor.process(rewritten)
                    self._add_timing(timings, "query_processing", started)
                    if self._is_sanskrit_query(normalized):
                        if getattr(processed, "script", None) != getattr(normalized, "script", None):
                            metadata["rewrite_rejected"] = "script_or_language_mismatch"
                            break
                        if not preserves_sanskrit_concepts(normalized, processed):
                            metadata["rewrite_rejected"] = "required_sanskrit_concept_missing"
                            break
                        if not self._is_sanskrit_query(processed):
                            metadata["rewrite_rejected"] = "script_or_language_mismatch"
                            break
                    active = self._normalized_query(processed)
                    started = perf_counter()
                    rewritten_variants = self.expander.expand(processed)
                    self._add_timing(timings, "query_expansion", started)
                    variants = self._merge_rewrite_variants(
                        variants, rewritten_variants, self.settings.max_query_variants
                    )
                    metadata["query_variant_trace"] = [
                        {
                            "query": variant,
                            "reason": "original_preserved_after_rewrite" if position == 0 else "corrective_rewrite",
                            "dense": [],
                            "bm25": [],
                        }
                        for position, variant in enumerate(variants)
                    ]
                    rewrites += 1
                    continue
            break

        collections, indexes = [collection for collection, _ in targets], [index for _, index in targets]
        started = perf_counter()
        final_results = self.refiner.refine(reranked, k or self.settings.final_k)
        self._add_timing(timings, "final_context_selection", started)
        metadata["final_context_selection"] = getattr(
            self.refiner, "last_report", {"selected": len(final_results)}
        )
        total_ms = round((perf_counter() - total_started) * 1000, 2)
        timings["total_retrieval"] = total_ms
        leaf_names = {
            "query_processing",
            "domain_classification",
            "target_routing",
            "query_expansion",
            "dense_query_embedding",
            "dense_vector_search",
            "dense_legacy_embed_and_search",
            "bm25_search",
            "rrf_fusion",
            "candidate_transformation",
            "noise_filtering",
            "reranker_total",
            "crag_evaluation",
            "query_rewrite",
            "final_context_selection",
        }
        timings["orchestration_unattributed"] = round(
            max(0.0, total_ms - sum(timings.get(name, 0.0) for name in leaf_names)), 2
        )
        metadata["timing_groups"] = {
            "dense_retrieval": [
                "dense_query_embedding",
                "dense_vector_search",
                "dense_legacy_embed_and_search",
            ],
            "reranker_inference": "compatibility alias for reranker_total; do not sum both",
            "reranker_detail": [
                "reranker_initialization",
                "reranker_compute_score",
                "reranker_score_mapping",
            ],
            "total_retrieval": "wall-clock duration of this retrieve() call; do not add overlapping timing groups to it.",
        }
        metadata["stage_candidates"]["final"] = final_results
        metadata.update(
            {
                "rewrite_attempts": rewrites,
                "candidate_broadened": broadened,
                "collection": collections[0],
                "index": indexes[0],
                "collections": collections,
                "indexes": indexes,
                "stage": stage,
            }
        )
        return RetrievalResponse(
            query,
            self._normalized_query(normalized),
            active,
            variants,
            domain.decision,
            final_results,
            evaluation,
            metadata,
        )
