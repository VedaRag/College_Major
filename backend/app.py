"""FastAPI adapter for the shared VedaRAG application service."""
from __future__ import annotations

from functools import lru_cache
import logging
from typing import Any, Callable

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from backend.middleware import RequestContextMiddleware, register_exception_handlers
from backend.routes import build_router
from backend.schemas import ChatRequest, ChatResponse
from backend.status_tracker import PipelineStatusTracker
from retrieval.config import Settings
from retrieval.dependencies import build_application


logger = logging.getLogger(__name__)


# Check the lightweight Groq SDK dependency without initializing a client or calling the network.
def _groq_sdk_available() -> bool:
    try:
        from groq import Groq  # noqa: F401
        return True
    except ImportError:
        return False


# Build an app with injectable dependencies while lazily retaining one service instance per process.
def create_app(
    service_factory: Callable[[], Any] | None = None,
    settings: Settings | None = None,
) -> FastAPI:
    active_settings = settings or Settings()
    factory = service_factory or (lambda: build_application(active_settings))

    # Cache expensive models and clients only after the first chat request.
    @lru_cache(maxsize=1)
    def service() -> Any:
        return factory()

    tracker = PipelineStatusTracker()

    app = FastAPI(
        title="VedaRAG API",
        version="2.0.0",
        description="Industry-standard Ayurvedic RAG API with real-time pipeline stage streaming and CRAG verification.",
    )

    allowed_origins = list(active_settings.cors_origins) if active_settings.cors_origins else ["*"]
    app.add_middleware(
        CORSMiddleware,
        allow_origins=allowed_origins,
        allow_credentials=False,
        allow_methods=["GET", "POST", "OPTIONS", "DELETE"],
        allow_headers=["*"],
        expose_headers=["X-Request-ID", "X-Response-Time-Ms"],
    )
    app.add_middleware(RequestContextMiddleware)
    register_exception_handlers(app)

    app.state.status_tracker = tracker
    app.state.settings = active_settings

    router = build_router(
        service_getter=service,
        active_settings=active_settings,
        tracker=tracker,
        groq_sdk_checker=lambda: _groq_sdk_available(),
    )
    app.include_router(router)

    return app


app = create_app()
