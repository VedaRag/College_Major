"""Shared application service used by both CLI and HTTP adapters."""
from __future__ import annotations

from dataclasses import dataclass
import inspect
import logging
from typing import Any, Callable

from retrieval.config import Settings
from retrieval.generation.answer_generator import AnswerGenerator
from retrieval.schemas import RetrievalResponse, RetrievalResult


logger = logging.getLogger(__name__)

ProgressCallback = Callable[[dict[str, Any]], None]


@dataclass(frozen=True)
class ChatResult:
    query: str
    answer: str
    status: str
    citations: list[dict[str, Any]]
    retrieved_chunks: list[dict[str, Any]]
    trace: dict[str, Any]
    error: str | None = None

    # Convert the result into the stable wire format shared by CLI and API adapters.
    def to_dict(self) -> dict[str, Any]:
        return {name: getattr(self, name) for name in self.__dataclass_fields__}


class RAGApplicationService:
    # Compose a tested retriever and answer generator at the application boundary.
    def __init__(self, retriever: Any, answer_generator: AnswerGenerator, settings: Settings):
        self.retriever, self.answer_generator, self.settings = retriever, answer_generator, settings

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
        except Exception:
            logger.debug("Progress callback failed on stage=%s", stage, exc_info=True)

    # Preserve actual available chunk fields while avoiding invented API metadata.
    @staticmethod
    def _chunk_record(result: RetrievalResult, retrieval_stage: str | None = None) -> dict[str, Any]:
        metadata = result.metadata or {}
        record = {
            "chunk_id": result.chunk_id,
            "document_id": result.document_id,
            "text": result.text,
            "score": result.score,
            "title": metadata.get("title"),
            "author": metadata.get("author"),
            "file_name": metadata.get("file_name") or metadata.get("pdf_name") or metadata.get("source_file"),
            "page_number": metadata.get("page_number"),
            "chapter": metadata.get("chapter"),
            "section": metadata.get("section"),
            "language": metadata.get("language"),
            "source_url": metadata.get("source_url"),
            "retrieval_stage": retrieval_stage,
        }
        return record

    # Serialize a concise trace, retaining candidate evidence only when requested.
    def _trace(self, response: RetrievalResponse, verbose: bool) -> dict[str, Any]:
        metadata = response.retrieval_metadata or {}
        trace = {
            "domain_decision": response.domain_decision,
            "normalized_query": response.normalized_query,
            "final_query": response.final_query,
            "query_variants": response.query_variants,
            "query_analysis": metadata.get("query_analysis", {}),
            "retrieval_routes": metadata.get("retrieval_routes", {}),
            "variant_fusion": metadata.get("variant_fusion", {}),
            "rewrite_rejected": metadata.get("rewrite_rejected"),
            "crag": None
            if response.crag_evaluation is None
            else {
                "decision": response.crag_evaluation.decision,
                "score": response.crag_evaluation.score,
                "reason": response.crag_evaluation.reason,
                "diagnostic_reason": response.crag_evaluation.diagnostic_reason,
            },
            "rewrite_attempts": metadata.get("rewrite_attempts", 0),
            "candidate_broadened": metadata.get("candidate_broadened", False),
            "timings_ms": metadata.get("timings_ms", {}),
            "timing_groups": metadata.get("timing_groups", {}),
            "timing_notes": metadata.get("timing_notes", {}),
            "noise_filter": {
                key: value for key, value in metadata.get("noise_filter", {}).items() if key != "flagged"
            },
            "concept_disambiguation": metadata.get("concept_disambiguation", {}),
            "reranker_fallback": metadata.get("reranker_fallback"),
        }
        if verbose:
            trace["stages"] = {
                stage: [self._chunk_record(item, stage) for item in values]
                for stage, values in metadata.get("stage_candidates", {}).items()
            }
            trace["attempts"] = metadata.get("attempts", [])
            trace["noise_filter_flagged"] = metadata.get("noise_filter", {}).get("flagged", [])
        return trace

    def _call_retrieve(
        self,
        query: str,
        language: str | None,
        selected_k: int,
        progress_callback: ProgressCallback | None,
    ) -> RetrievalResponse:
        if progress_callback is not None:
            try:
                sig = inspect.signature(self.retriever.retrieve)
                if "progress_callback" in sig.parameters or any(
                    p.kind == inspect.Parameter.VAR_KEYWORD for p in sig.parameters.values()
                ):
                    return self.retriever.retrieve(
                        query,
                        language=language,
                        stage="final",
                        k=selected_k,
                        progress_callback=progress_callback,
                    )
            except (TypeError, ValueError):
                pass
        return self.retriever.retrieve(query, language=language, stage="final", k=selected_k)

    # Run retrieval once, enforce evidence abstention, and use only final chunks for generation.
    def chat(
        self,
        query: str,
        top_k: int | None = None,
        verbose: bool = False,
        language: str | None = None,
        progress_callback: ProgressCallback | None = None,
    ) -> ChatResult:
        if not isinstance(query, str) or not query.strip():
            return ChatResult(str(query or ""), "", "error", [], [], {}, "Query must not be empty.")

        selected_k = min(top_k or self.settings.max_context_chunks, self.settings.max_context_chunks)
        response = self._call_retrieve(query, language, selected_k, progress_callback)
        trace = self._trace(response, verbose)
        chunks = [self._chunk_record(item, "final") for item in response.results]

        if response.domain_decision == "out_of_scope":
            self._emit_progress(
                progress_callback,
                stage="completed",
                step=4,
                total_steps=4,
                progress=100,
                message="Step 4/4 • Query classified as out of scope for Ayurveda corpus.",
            )
            return ChatResult(
                query,
                "",
                "out_of_scope",
                [],
                chunks,
                trace,
                "This corpus is focused on Ayurveda education, so I cannot answer that request from its sources.",
            )

        evaluation = response.crag_evaluation
        evidence_ok = bool(
            response.results
            and evaluation is not None
            and (
                evaluation.decision == "correct"
                or (
                    evaluation.decision == "ambiguous"
                    and getattr(evaluation, "diagnostic_reason", None) == "partial_support"
                    and evaluation.score >= self.settings.crag_ambiguous_threshold
                )
            )
        )
        refusal = None if evidence_ok else "The available retrieved passages were not sufficient for a grounded answer."

        self._emit_progress(
            progress_callback,
            stage="answer_generation",
            step=4,
            total_steps=4,
            progress=90,
            message=(
                f"Step 4/4 • Synthesizing grounded answer from {len(response.results)} verified passages..."
                if evidence_ok
                else "Step 4/4 • Finalizing CRAG grounding report..."
            ),
            detail=f"{len(response.results)} final passage(s) selected",
            extra={"chunks_count": len(response.results), "evidence_ok": evidence_ok},
        )

        generated = self.answer_generator.generate(query, response.results, evidence_ok, refusal, language)

        self._emit_progress(
            progress_callback,
            stage="completed",
            step=4,
            total_steps=4,
            progress=100,
            message="Step 4/4 • Complete.",
        )

        if generated.provider_error:
            logger.warning("Answer generation unavailable: %s", generated.provider_error)
            return ChatResult(
                query,
                "",
                "error",
                [citation.to_dict() for citation in generated.citations],
                chunks,
                trace,
                generated.provider_error,
            )
        if not generated.sufficient_evidence:
            return ChatResult(query, "", "abstained", [], chunks, trace, generated.refusal_reason)
        return ChatResult(
            query,
            generated.answer,
            "answered",
            [citation.to_dict() for citation in generated.citations],
            chunks,
            trace,
        )
