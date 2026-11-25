"""Thread-safe live pipeline status tracker and SSE event broker for VedaRAG requests."""
from __future__ import annotations

from collections import OrderedDict
from datetime import datetime, timezone
import queue
import threading
from time import perf_counter
from typing import Any

from backend.schemas import (
    ChatResponse,
    PipelineStageDefinition,
    PipelineStageEvent,
    RequestStatusResponse,
)


CANONICAL_PIPELINE_STAGES: tuple[PipelineStageDefinition, ...] = (
    PipelineStageDefinition(
        stage="query_processing",
        step=1,
        total_steps=4,
        default_progress=12,
        title="Query Normalization & Script Analysis",
        description="Normalizes Unicode, detects Devanagari/IAST/English script, and validates language support.",
    ),
    PipelineStageDefinition(
        stage="domain_classification",
        step=1,
        total_steps=4,
        default_progress=20,
        title="Ayurveda Domain Classification",
        description="Verifies that the research query falls within the Ayurvedic & allied sciences scope.",
    ),
    PipelineStageDefinition(
        stage="query_expansion",
        step=1,
        total_steps=4,
        default_progress=28,
        title="Query Expansion & Collection Routing",
        description="Generates Sanskrit morphology and Ayurvedic terminology variants across target collections.",
    ),
    PipelineStageDefinition(
        stage="hybrid_search",
        step=2,
        total_steps=4,
        default_progress=50,
        title="Parallel Hybrid Dense + BM25 Search & RRF Fusion",
        description="Executes concurrent BGE-M3 vector search in Qdrant and BM25 lexical search in Elasticsearch, fused via Reciprocal Rank Fusion.",
    ),
    PipelineStageDefinition(
        stage="reranking",
        step=3,
        total_steps=4,
        default_progress=68,
        title="Web Noise Filtering & Cross-Encoder Reranking",
        description="Strips web scraper boilerplate and scores candidate passages with BAAI/bge-reranker-v2-m3.",
    ),
    PipelineStageDefinition(
        stage="crag_evaluation",
        step=3,
        total_steps=4,
        default_progress=80,
        title="CRAG Grounding & Coverage Evaluation",
        description="Verifies concept coverage, relevance thresholds, and multi-passage consistency before synthesis.",
    ),
    PipelineStageDefinition(
        stage="answer_generation",
        step=4,
        total_steps=4,
        default_progress=92,
        title="Grounded Answer Synthesis & Citation Attribution",
        description="Synthesizes a scholarly answer strictly grounded in verified passages with inline citations.",
    ),
)


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _dump_model(model: Any) -> dict[str, Any]:
    if hasattr(model, "model_dump"):
        return model.model_dump()
    return model.dict()


def _copy_model(model: Any, update: dict[str, Any]) -> Any:
    if hasattr(model, "model_copy"):
        return model.model_copy(update=update)
    return model.copy(update=update)



class _TrackedRequest:
    def __init__(self, request_id: str, query: str):
        self.request_id = request_id
        self.query = query
        self.state: str = "queued"
        self.current_stage: str = "initializing"
        self.step: int = 1
        self.total_steps: int = 4
        self.progress: int = 5
        self.message: str = "Initializing VedaRAG pipeline..."
        self.detail: str | None = "Preparing request context"
        self.started_perf: float = perf_counter()
        self.started_at: str = _utc_now_iso()
        self.updated_at: str = self.started_at
        self.elapsed_ms: float = 0.0
        self.stages: list[PipelineStageEvent] = []
        self.result: ChatResponse | None = None
        self.error: str | None = None
        self.cancelled: bool = False
        self.subscribers: list[queue.Queue[dict[str, Any]]] = []

    def to_response(self) -> RequestStatusResponse:
        elapsed = (
            self.elapsed_ms
            if self.state in {"completed", "failed", "cancelled"}
            else round((perf_counter() - self.started_perf) * 1000, 2)
        )
        return RequestStatusResponse(
            request_id=self.request_id,
            query=self.query,
            state=self.state,  # type: ignore[arg-type]
            current_stage=self.current_stage,
            step=self.step,
            total_steps=self.total_steps,
            progress=self.progress,
            message=self.message,
            detail=self.detail,
            elapsed_ms=elapsed,
            stages=list(self.stages),
            result=self.result,
            error=self.error,
            started_at=self.started_at,
            updated_at=self.updated_at,
        )


class PipelineStatusTracker:
    """Maintain real-time pipeline execution state per request_id with bounded memory."""

    def __init__(self, max_history: int = 200):
        self._max_history = max(16, max_history)
        self._requests: OrderedDict[str, _TrackedRequest] = OrderedDict()
        self._lock = threading.RLock()

    def start_request(self, request_id: str, query: str) -> RequestStatusResponse:
        with self._lock:
            tracked = _TrackedRequest(request_id, query)
            tracked.state = "running"
            now = _utc_now_iso()
            initial_event = PipelineStageEvent(
                request_id=request_id,
                stage="initializing",
                step=1,
                total_steps=4,
                progress=5,
                status="running",
                message="Step 1/4 • Initializing VedaRAG retrieval pipeline...",
                detail="Connecting to query processor",
                elapsed_ms=0.0,
                timestamp=now,
            )
            tracked.stages.append(initial_event)
            self._requests[request_id] = tracked
            self._requests.move_to_end(request_id)
            while len(self._requests) > self._max_history:
                self._requests.popitem(last=False)
            return tracked.to_response()

    def subscribe(self, request_id: str) -> queue.Queue[dict[str, Any]] | None:
        with self._lock:
            tracked = self._requests.get(request_id)
            if tracked is None:
                return None
            q: queue.Queue[dict[str, Any]] = queue.Queue()
            for existing in tracked.stages:
                q.put({"event": "stage", "data": _dump_model(existing)})
            if tracked.state == "completed" and tracked.result is not None:
                q.put({"event": "result", "data": _dump_model(tracked.result)})
            elif tracked.state in {"failed", "cancelled"}:
                q.put(
                    {
                        "event": "error",
                        "data": {
                            "request_id": request_id,
                            "error": tracked.error or "Request failed",
                            "state": tracked.state,
                        },
                    }
                )
            else:
                tracked.subscribers.append(q)
            return q

    def unsubscribe(self, request_id: str, subscriber: queue.Queue[dict[str, Any]]) -> None:
        with self._lock:
            tracked = self._requests.get(request_id)
            if tracked and subscriber in tracked.subscribers:
                tracked.subscribers.remove(subscriber)

    def update_stage(self, request_id: str, payload: dict[str, Any]) -> PipelineStageEvent | None:
        with self._lock:
            tracked = self._requests.get(request_id)
            if tracked is None or tracked.cancelled:
                return None
            now = _utc_now_iso()
            elapsed = round((perf_counter() - tracked.started_perf) * 1000, 2)
            stage_name = str(payload.get("stage") or "processing")
            step = int(payload.get("step") or tracked.step or 1)
            total_steps = int(payload.get("total_steps") or tracked.total_steps or 4)
            progress = max(0, min(100, int(payload.get("progress") or tracked.progress)))
            message = str(payload.get("message") or f"Executing {stage_name}...")
            detail = payload.get("detail")
            extra_meta = {
                k: v
                for k, v in payload.items()
                if k not in {"stage", "step", "total_steps", "progress", "message", "detail"}
            }

            for idx, prev in enumerate(tracked.stages):
                if prev.status == "running":
                    tracked.stages[idx] = _copy_model(prev, {"status": "completed"})

            event_status = "completed" if stage_name == "completed" else "running"
            event = PipelineStageEvent(
                request_id=request_id,
                stage=stage_name,
                step=step,
                total_steps=total_steps,
                progress=progress,
                status=event_status,  # type: ignore[arg-type]
                message=message,
                detail=str(detail) if detail is not None else None,
                elapsed_ms=elapsed,
                timestamp=now,
                metadata=extra_meta,
            )
            tracked.current_stage = stage_name
            tracked.step = step
            tracked.total_steps = total_steps
            tracked.progress = progress
            tracked.message = message
            tracked.detail = str(detail) if detail is not None else None
            tracked.elapsed_ms = elapsed
            tracked.updated_at = now
            tracked.stages.append(event)

            for sub in list(tracked.subscribers):
                sub.put({"event": "stage", "data": _dump_model(event)})
            return event

    def complete_request(self, request_id: str, response: ChatResponse) -> RequestStatusResponse | None:
        with self._lock:
            tracked = self._requests.get(request_id)
            if tracked is None:
                return None
            now = _utc_now_iso()
            elapsed = round((perf_counter() - tracked.started_perf) * 1000, 2)
            for idx, prev in enumerate(tracked.stages):
                if prev.status == "running":
                    tracked.stages[idx] = _copy_model(prev, {"status": "completed"})
            tracked.state = "completed"
            tracked.current_stage = "completed"
            tracked.step = tracked.total_steps
            tracked.progress = 100
            tracked.message = "Completed"
            tracked.elapsed_ms = elapsed
            tracked.updated_at = now
            tracked.result = response

            for sub in list(tracked.subscribers):
                sub.put({"event": "result", "data": _dump_model(response)})
            tracked.subscribers.clear()
            return tracked.to_response()

    def fail_request(self, request_id: str, error_message: str) -> RequestStatusResponse | None:
        with self._lock:
            tracked = self._requests.get(request_id)
            if tracked is None:
                return None
            now = _utc_now_iso()
            elapsed = round((perf_counter() - tracked.started_perf) * 1000, 2)
            for idx, prev in enumerate(tracked.stages):
                if prev.status == "running":
                    tracked.stages[idx] = _copy_model(prev, {"status": "failed"})
            tracked.state = "failed"
            tracked.current_stage = "failed"
            tracked.message = error_message
            tracked.error = error_message
            tracked.elapsed_ms = elapsed
            tracked.updated_at = now

            for sub in list(tracked.subscribers):
                sub.put(
                    {
                        "event": "error",
                        "data": {
                            "request_id": request_id,
                            "error": error_message,
                            "state": "failed",
                        },
                    }
                )
            tracked.subscribers.clear()
            return tracked.to_response()

    def cancel_request(self, request_id: str) -> RequestStatusResponse | None:
        with self._lock:
            tracked = self._requests.get(request_id)
            if tracked is None:
                return None
            if tracked.state in {"completed", "failed", "cancelled"}:
                return tracked.to_response()
            now = _utc_now_iso()
            elapsed = round((perf_counter() - tracked.started_perf) * 1000, 2)
            tracked.cancelled = True
            tracked.state = "cancelled"
            tracked.current_stage = "cancelled"
            tracked.message = "Request cancelled by client."
            tracked.error = "Request cancelled by client."
            tracked.elapsed_ms = elapsed
            tracked.updated_at = now
            for sub in list(tracked.subscribers):
                sub.put(
                    {
                        "event": "error",
                        "data": {
                            "request_id": request_id,
                            "error": "Request cancelled by client.",
                            "state": "cancelled",
                        },
                    }
                )
            tracked.subscribers.clear()
            return tracked.to_response()

    def is_cancelled(self, request_id: str) -> bool:
        with self._lock:
            tracked = self._requests.get(request_id)
            return bool(tracked and tracked.cancelled)

    def get_status(self, request_id: str) -> RequestStatusResponse | None:
        with self._lock:
            tracked = self._requests.get(request_id)
            return tracked.to_response() if tracked is not None else None

    def list_active(self) -> list[RequestStatusResponse]:
        with self._lock:
            return [
                tracked.to_response()
                for tracked in self._requests.values()
                if tracked.state in {"queued", "running"}
            ]

    def active_count(self) -> int:
        with self._lock:
            return sum(1 for tracked in self._requests.values() if tracked.state in {"queued", "running"})
