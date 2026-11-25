"""Pydantic v2 API schemas for the VedaRAG backend service."""
from __future__ import annotations

from typing import Annotated, Any, Literal
from pydantic import BaseModel, Field


class ChatRequest(BaseModel):
    query: Annotated[str, Field(min_length=1, max_length=4000, description="Research query in English or Sanskrit")]
    top_k: Annotated[int, Field(ge=1, le=20, description="Number of top retrieved chunks to return")] = 5
    verbose: bool = Field(default=False, description="Include full stage-by-stage retrieval candidate trace")
    language: str | None = Field(default=None, description="Optional target query/answer language")
    request_id: str | None = Field(default=None, description="Optional client-generated request ID for live status tracking")


class PipelineStageEvent(BaseModel):
    request_id: str
    stage: str
    step: int = Field(ge=1, le=10)
    total_steps: int = Field(default=4, ge=1, le=10)
    progress: int = Field(ge=0, le=100)
    status: Literal["running", "completed", "failed", "cancelled"] = "running"
    message: str
    detail: str | None = None
    elapsed_ms: float = 0.0
    timestamp: str
    metadata: dict[str, Any] = Field(default_factory=dict)


class ChatResponse(BaseModel):
    request_id: str | None = None
    query: str
    answer: str
    status: str
    citations: list[dict[str, Any]]
    retrieved_chunks: list[dict[str, Any]]
    trace: dict[str, Any]
    error: str | None = None


class RequestStatusResponse(BaseModel):
    request_id: str
    query: str
    state: Literal["queued", "running", "completed", "failed", "cancelled"]
    current_stage: str
    step: int
    total_steps: int
    progress: int
    message: str
    detail: str | None = None
    elapsed_ms: float
    stages: list[PipelineStageEvent] = Field(default_factory=list)
    result: ChatResponse | None = None
    error: str | None = None
    started_at: str
    updated_at: str


class PipelineStageDefinition(BaseModel):
    stage: str
    step: int
    total_steps: int
    default_progress: int
    title: str
    description: str


class HealthResponse(BaseModel):
    status: str
    version: str = "2.0.0"
    service_initialized: bool
    active_requests: int = 0
    dependencies: dict[str, str]
    dependency_checks: str = "not_run"
    capabilities: dict[str, Any] = Field(
        default_factory=lambda: {
            "streaming_sse": True,
            "status_polling": True,
            "request_cancellation": True,
            "max_top_k": 20,
            "supported_languages": ["english", "sanskrit"],
        }
    )


class CancelRequestResponse(BaseModel):
    request_id: str
    cancelled: bool
    state: str
    message: str
