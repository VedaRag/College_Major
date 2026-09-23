"""Shared data models for the retrieval pipeline."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Mapping, Optional


@dataclass(frozen=True)
class ChunkMetadata:
    document_id: str = ""
    chunk_id: str = ""
    pdf_name: str = ""
    title: Optional[str] = None
    author: Optional[str] = None
    page_number: Optional[int] = None
    chunk_index: Optional[int] = None
    chapter: Optional[str] = None
    section: Optional[str] = None
    language: Optional[str] = None
    script: Optional[str] = None
    extraction_method: Optional[str] = None
    ocr_confidence: Optional[float] = None
    text: str = ""
    extra: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_payload(
        cls,
        payload: Mapping[str, Any] | None,
        *,
        fallback_chunk_id: str | None = None,
    ) -> "ChunkMetadata":
        """Safely convert a Qdrant/Elasticsearch payload into chunk metadata."""
        data = dict(payload or {})
        known_fields = {
            "document_id", "chunk_id", "pdf_name", "title", "author",
            "page_number", "chunk_index", "chapter", "section", "language",
            "script", "extraction_method", "ocr_confidence", "text",
        }
        return cls(
            document_id=str(data.get("document_id") or ""),
            chunk_id=str(data.get("chunk_id") or fallback_chunk_id or ""),
            pdf_name=str(data.get("pdf_name") or ""),
            title=data.get("title"),
            author=data.get("author"),
            page_number=_as_int(data.get("page_number")),
            chunk_index=_as_int(data.get("chunk_index")),
            chapter=data.get("chapter"),
            section=data.get("section"),
            language=data.get("language"),
            script=data.get("script"),
            extraction_method=data.get("extraction_method"),
            ocr_confidence=_as_float(data.get("ocr_confidence")),
            text=str(data.get("text") or ""),
            extra={key: value for key, value in data.items() if key not in known_fields},
        )

    from_dict = from_payload

    def to_payload(self) -> dict[str, Any]:
        payload = {
            "document_id": self.document_id, "chunk_id": self.chunk_id,
            "pdf_name": self.pdf_name, "title": self.title, "author": self.author,
            "page_number": self.page_number, "chunk_index": self.chunk_index,
            "chapter": self.chapter, "section": self.section,
            "language": self.language, "script": self.script,
            "extraction_method": self.extraction_method,
            "ocr_confidence": self.ocr_confidence, "text": self.text,
        }
        return {**payload, **self.extra}


@dataclass(frozen=True)
class RetrievalResult:
    chunk_id: str
    text: str
    score: float
    metadata: ChunkMetadata

    @classmethod
    def from_payload(
        cls,
        payload: Mapping[str, Any] | None,
        score: float,
        *,
        fallback_chunk_id: str | None = None,
    ) -> "RetrievalResult":
        metadata = ChunkMetadata.from_payload(payload, fallback_chunk_id=fallback_chunk_id)
        return cls(metadata.chunk_id, metadata.text, float(score), metadata)


def _as_int(value: Any) -> Optional[int]:
    try:
        return int(value) if value is not None else None
    except (TypeError, ValueError):
        return None


def _as_float(value: Any) -> Optional[float]:
    try:
        return float(value) if value is not None else None
    except (TypeError, ValueError):
        return None
