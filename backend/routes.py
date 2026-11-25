"""Modular HTTP and SSE route handlers for the VedaRAG backend service."""
from __future__ import annotations

import asyncio
import inspect
import json
import logging
import queue
import threading
from typing import Any, Callable
import uuid

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import StreamingResponse

from backend.schemas import (
    CancelRequestResponse,
    ChatRequest,
    ChatResponse,
    PipelineStageDefinition,
    RequestStatusResponse,
)
from backend.status_tracker import CANONICAL_PIPELINE_STAGES, PipelineStatusTracker
from retrieval.config import Settings


logger = logging.getLogger(__name__)


def _invoke_service_chat(
    svc: Any,
    query: str,
    top_k: int,
    verbose: bool,
    language: str | None,
    progress_callback: Callable[[dict[str, Any]], None] | None = None,
) -> Any:
    """Invoke `service().chat(...)`, passing `progress_callback` when supported by the service."""
    if progress_callback is not None:
        try:
            sig = inspect.signature(svc.chat)
            if "progress_callback" in sig.parameters or any(
                p.kind == inspect.Parameter.VAR_KEYWORD for p in sig.parameters.values()
            ):
                return svc.chat(
                    query,
                    top_k,
                    verbose,
                    language,
                    progress_callback=progress_callback,
                )
        except (TypeError, ValueError):
            pass
    return svc.chat(query, top_k, verbose, language)


def build_router(
    service_getter: Callable[[], Any],
    active_settings: Settings,
    tracker: PipelineStatusTracker,
    groq_sdk_checker: Callable[[], bool],
) -> APIRouter:
    router = APIRouter()

    def _health_payload() -> dict[str, Any]:
        cache_info = getattr(service_getter, "cache_info", None)
        initialized = bool(cache_info().currsize == 1) if callable(cache_info) else False
        return {
            "status": "configured",
            "version": "2.0.0",
            "service_initialized": initialized,
            "active_requests": tracker.active_count(),
            "dependencies": {
                "qdrant": "configured" if active_settings.qdrant_url else "missing_configuration",
                "elasticsearch": "configured" if active_settings.elasticsearch_url else "missing_configuration",
                "groq": "configured" if active_settings.groq_api_key else "missing_configuration",
            },
            "dependency_checks": "not_run",
            "capabilities": {
                "streaming_sse": True,
                "status_polling": True,
                "request_cancellation": True,
                "max_top_k": 20,
                "supported_languages": ["english", "sanskrit"],
            },
        }

    @router.get("/health")
    @router.get("/api/health")
    def health() -> dict[str, Any]:
        return _health_payload()

    @router.get("/api/pipeline/stages", response_model=list[PipelineStageDefinition])
    def get_pipeline_stages() -> list[PipelineStageDefinition]:
        return list(CANONICAL_PIPELINE_STAGES)

    @router.get("/api/chat/active", response_model=list[RequestStatusResponse])
    def list_active_requests() -> list[RequestStatusResponse]:
        return tracker.list_active()

    @router.get("/api/chat/status/{request_id}", response_model=RequestStatusResponse)
    def get_request_status(request_id: str) -> RequestStatusResponse:
        status = tracker.get_status(request_id)
        if status is None:
            raise HTTPException(
                status_code=404,
                detail=f"No active or recent chat request found for request_id={request_id!r}.",
            )
        return status

    @router.post("/api/chat/cancel/{request_id}", response_model=CancelRequestResponse)
    def cancel_chat_request(request_id: str) -> CancelRequestResponse:
        cancelled = tracker.cancel_request(request_id)
        if cancelled is None:
            raise HTTPException(
                status_code=404,
                detail=f"No chat request found for request_id={request_id!r}.",
            )
        return CancelRequestResponse(
            request_id=request_id,
            cancelled=cancelled.state == "cancelled",
            state=cancelled.state,
            message=cancelled.message,
        )

    def _validate_prerequisites() -> None:
        if not active_settings.groq_api_key:
            raise HTTPException(status_code=503, detail="GROQ_API_KEY is not configured on the server.")
        if not groq_sdk_checker():
            raise HTTPException(
                status_code=503,
                detail="Groq SDK is not installed. Run: python -m pip install -r requirements.txt",
            )

    def _execute_chat_with_tracking(request: ChatRequest, req_id: str) -> dict[str, Any]:
        tracker.start_request(req_id, request.query)

        def on_progress(stage_payload: dict[str, Any]) -> None:
            if tracker.is_cancelled(req_id):
                raise RuntimeError("Request cancelled by client.")
            tracker.update_stage(req_id, stage_payload)

        try:
            result = _invoke_service_chat(
                service_getter(),
                request.query,
                request.top_k,
                request.verbose,
                request.language,
                progress_callback=on_progress,
            )
            payload = dict(result.to_dict())
            payload["request_id"] = req_id
            chat_response = ChatResponse(**payload)
            tracker.complete_request(req_id, chat_response)
            return payload
        except ValueError as error:
            tracker.fail_request(req_id, str(error))
            raise HTTPException(status_code=503, detail=str(error)) from error
        except HTTPException:
            raise
        except Exception as error:
            logger.exception("VedaRAG chat request failed: %s", type(error).__name__)
            msg = "VedaRAG retrieval is currently unavailable. Check server logs and service configuration."
            tracker.fail_request(req_id, msg)
            raise HTTPException(status_code=503, detail=msg) from None

    @router.post("/api/chat", response_model=ChatResponse)
    def chat(request: ChatRequest, http_request: Request) -> dict[str, Any]:
        _validate_prerequisites()
        req_id = (
            request.request_id
            or getattr(http_request.state, "request_id", None)
            or str(uuid.uuid4())
        )
        return _execute_chat_with_tracking(request, req_id)

    @router.post("/api/chat/stream")
    async def chat_stream(request: ChatRequest, http_request: Request) -> StreamingResponse:
        """Stream real-time RAG pipeline stage transitions via Server-Sent Events (SSE),
        followed by the final `result` event containing the full ChatResponse JSON.
        """
        _validate_prerequisites()
        req_id = (
            request.request_id
            or getattr(http_request.state, "request_id", None)
            or str(uuid.uuid4())
        )
        tracker.start_request(req_id, request.query)
        subscriber = tracker.subscribe(req_id)
        if subscriber is None:
            raise HTTPException(status_code=500, detail="Failed to initialize request stream.")

        def worker() -> None:
            def on_progress(stage_payload: dict[str, Any]) -> None:
                if tracker.is_cancelled(req_id):
                    raise RuntimeError("Request cancelled by client.")
                tracker.update_stage(req_id, stage_payload)

            try:
                result = _invoke_service_chat(
                    service_getter(),
                    request.query,
                    request.top_k,
                    request.verbose,
                    request.language,
                    progress_callback=on_progress,
                )
                payload = dict(result.to_dict())
                payload["request_id"] = req_id
                chat_response = ChatResponse(**payload)
                tracker.complete_request(req_id, chat_response)
            except ValueError as error:
                tracker.fail_request(req_id, str(error))
            except Exception as error:
                logger.exception("VedaRAG streaming chat request failed: %s", type(error).__name__)
                tracker.fail_request(
                    req_id,
                    "VedaRAG retrieval is currently unavailable. Check server logs and service configuration.",
                )

        thread = threading.Thread(target=worker, daemon=True, name=f"vedarag-stream-{req_id[:8]}")
        thread.start()

        async def event_generator():
            try:
                while True:
                    if await http_request.is_disconnected():
                        tracker.cancel_request(req_id)
                        break
                    try:
                        item = await asyncio.to_thread(subscriber.get, True, 0.25)
                    except queue.Empty:
                        yield ": keepalive\n\n"
                        continue

                    event_type = item.get("event", "stage")
                    data_json = json.dumps(item.get("data", {}), ensure_ascii=False)
                    yield f"event: {event_type}\ndata: {data_json}\n\n"

                    if event_type in {"result", "error"}:
                        break
            finally:
                tracker.unsubscribe(req_id, subscriber)

        return StreamingResponse(
            event_generator(),
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-cache, no-transform",
                "Connection": "keep-alive",
                "X-Accel-Buffering": "no",
                "X-Request-ID": req_id,
            },
        )

    return router
