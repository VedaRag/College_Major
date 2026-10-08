"""Dataset validation and duplicate reporting without silent loss."""
from __future__ import annotations

from dataclasses import dataclass, field
import hashlib
import re
from typing import Iterable

from retrieval.schemas import DocumentChunk


@dataclass
class ValidationReport:
    total_records: int = 0
    valid_records: int = 0
    invalid_records: int = 0
    empty_text: int = 0
    duplicate_chunk_ids: list[str] = field(default_factory=list)
    duplicate_text_count: int = 0
    duplicate_source_files: list[str] = field(default_factory=list)
    oversized_records: int = 0
    errors: list[str] = field(default_factory=list)

    # Merge reports collected from independent input files.
    def merge(self, other: "ValidationReport") -> None:
        for field_name in ("total_records", "valid_records", "invalid_records", "empty_text", "duplicate_text_count", "oversized_records"):
            setattr(self, field_name, getattr(self, field_name) + getattr(other, field_name))
        self.duplicate_chunk_ids.extend(other.duplicate_chunk_ids)
        self.duplicate_source_files.extend(other.duplicate_source_files)
        self.errors.extend(other.errors)


# Normalize text before exact duplicate detection.
def normalized_text(text: str) -> str:
    return re.sub(r"\s+", " ", text.casefold()).strip()


# Create a stable hash for normalized duplicate comparisons.
def normalized_text_hash(text: str) -> str:
    return hashlib.sha256(normalized_text(text).encode("utf-8")).hexdigest()


# Estimate tokens conservatively without loading a tokenizer.
def estimate_tokens(text: str) -> int:
    return len(re.findall(r"\S+", text))


# Validate chunks while retaining only the first occurrence of each chunk ID.
def validate_records(records: Iterable[DocumentChunk], max_tokens: int = 6000, seen_chunk_ids: set[str] | None = None, seen_text_hashes: set[str] | None = None) -> tuple[list[DocumentChunk], ValidationReport]:
    report, valid = ValidationReport(), []
    ids, hashes = seen_chunk_ids if seen_chunk_ids is not None else set(), seen_text_hashes if seen_text_hashes is not None else set()
    for chunk in records:
        report.total_records += 1
        if not chunk.chunk_id:
            report.invalid_records += 1
            report.errors.append(f"{chunk.source_file or '<unknown>'}: missing chunk_id")
            continue
        if not isinstance(chunk.text, str) or not chunk.text.strip():
            report.invalid_records += 1
            report.empty_text += 1
            report.errors.append(f"{chunk.chunk_id}: empty text")
            continue
        duplicate_id = chunk.chunk_id in ids
        if duplicate_id:
            report.duplicate_chunk_ids.append(chunk.chunk_id)
        ids.add(chunk.chunk_id)
        text_hash = normalized_text_hash(chunk.text)
        if text_hash in hashes:
            report.duplicate_text_count += 1
            if chunk.source_file:
                report.duplicate_source_files.append(chunk.source_file)
        hashes.add(text_hash)
        if duplicate_id:
            continue
        if estimate_tokens(chunk.text) > max_tokens:
            report.oversized_records += 1
        report.valid_records += 1
        valid.append(chunk)
    return valid, report
