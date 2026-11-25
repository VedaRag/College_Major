"""Canonical data schemas shared by ingestion, retrieval, and evaluation."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Literal


@dataclass
class DocumentChunk:
    document_id: str | None = None
    chunk_id: str | None = None
    pdf_name: str | None = None
    title: str | None = None
    author: str | None = None
    page_number: int | None = None
    chapter: str | None = None
    section: str | None = None
    language: str | None = None
    script: str | None = None
    extraction_method: str | None = None
    ocr_confidence: float | None = None
    chunk_index: int | None = None
    text: str = ""
    source_file: str | None = None
    source_url: str | None = None
    source_type: str | None = None
    parent_chunk_id: str | None = None
    extra_metadata: dict[str, Any] = field(default_factory=dict)

    # Preserve all known and source-specific metadata for storage.
    def to_payload(self) -> dict[str, Any]:
        known = {name: getattr(self, name) for name in self.__dataclass_fields__ if name != "extra_metadata"}
        return {**known, **self.extra_metadata}

    # Build a chunk while retaining unknown source fields.
    @classmethod
    def from_record(cls, record: dict[str, Any], source_file: str | None = None) -> "DocumentChunk":
        names = set(cls.__dataclass_fields__) - {"extra_metadata"}
        values = {name: record.get(name) for name in names if name in record}
        values["source_file"] = record.get("source_file") or source_file
        values["extra_metadata"] = {key: value for key, value in record.items() if key not in names}
        return cls(**values)


@dataclass
class RetrievalResult:
    chunk_id: str
    document_id: str | None
    text: str
    score: float
    metadata: dict[str, Any] = field(default_factory=dict)

    # Return a serializable, fully attributed result record.
    def to_dict(self) -> dict[str, Any]:
        return {"chunk_id": self.chunk_id, "document_id": self.document_id, "text": self.text, "score": self.score, **self.metadata}


@dataclass(frozen=True)
class CRAGEvaluation:
    decision: Literal["correct", "ambiguous", "incorrect"]
    score: float
    reason: str
    diagnostic_reason: str | None = None

    # Retain the legacy confidence name for existing callers.
    @property
    def confidence(self) -> float:
        return self.score


@dataclass(frozen=True)
class DomainEvaluation:
    decision: Literal["in_scope", "out_of_scope", "ambiguous_query"]
    reason: str


@dataclass
class RetrievalResponse:
    original_query: str
    normalized_query: str
    final_query: str
    query_variants: list[str]
    domain_decision: str
    results: list[RetrievalResult]
    crag_evaluation: CRAGEvaluation | None
    retrieval_metadata: dict[str, Any] = field(default_factory=dict)
