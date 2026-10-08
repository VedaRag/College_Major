"""Batch ingestion from validated JSON chunks into dense and sparse stores."""
from __future__ import annotations

import logging
from pathlib import Path
from typing import Any, Iterable

from retrieval.config import Settings
from retrieval.ingestion.chunker import rechunk_if_oversized
from retrieval.ingestion.loader import discover_json_files, load_json_chunks
from retrieval.ingestion.validator import ValidationReport, normalized_text_hash, validate_records
from retrieval.schemas import DocumentChunk

logger = logging.getLogger(__name__)


class IngestionService:
    # Receive every costly dependency from the composition root.
    def __init__(self, embedding_model: Any, vector_store: Any, sparse_store: Any, settings: Settings):
        self.embedding_model, self.vector_store, self.sparse_store, self.settings = embedding_model, vector_store, sparse_store, settings

    # Scan input files, validate chunks, and optionally write batched indexes.
    def ingest(self, language: str | None = None, dry_run: bool = False, recreate: bool = False) -> ValidationReport:
        report, chunks, seen_ids, seen_hashes = ValidationReport(), [], set(), set()
        for path in discover_json_files(self.settings.data_dir):
            try:
                load_errors: list[str] = []
                raw = load_json_chunks(path, load_errors)
                report.invalid_records += len(load_errors)
                report.errors.extend(load_errors)
                source_chunks = [DocumentChunk.from_record(record, str(path)) for record in raw]
                valid, file_report = validate_records(source_chunks, self.settings.chunk_max_tokens, seen_ids, seen_hashes)
                report.merge(file_report)
                chunks.extend(valid)
                logger.info("processed %s with %d valid chunks", path, len(valid))
            except (OSError, ValueError, UnicodeDecodeError) as error:
                report.invalid_records += 1
                report.errors.append(f"{path}: {error}")
                logger.error("failed to process %s: %s", path, error)
        if language:
            chunks = [chunk for chunk in chunks if (chunk.language or "").casefold() == language.casefold()]
        if self.settings.deduplicate:
            chunks = self._deduplicate(chunks)
        if self.settings.auto_rechunk:
            chunks = [child for chunk in chunks for child in rechunk_if_oversized(chunk, self.settings.chunk_max_tokens, self.settings.chunk_overlap_tokens)]
        if not dry_run:
            self._write_by_language(chunks, recreate)
        return report

    # Remove exact duplicate text only when configuration explicitly permits it.
    def _deduplicate(self, chunks: Iterable[DocumentChunk]) -> list[DocumentChunk]:
        retained, seen = [], set()
        for chunk in chunks:
            digest = normalized_text_hash(chunk.text)
            if digest not in seen:
                retained.append(chunk)
                seen.add(digest)
        return retained

    # Embed and index chunks in language-specific batches.
    def _write_by_language(self, chunks: list[DocumentChunk], recreate: bool) -> None:
        grouped: dict[tuple[str, str], list[DocumentChunk]] = {}
        for chunk in chunks:
            grouped.setdefault(self.settings.collections_for(chunk.language), []).append(chunk)
        dimension = self.embedding_model.dimension()
        for (collection, index), group in grouped.items():
            self.vector_store.ensure_collection(collection, dimension, recreate)
            self.sparse_store.ensure_index(index, recreate)
            for start in range(0, len(group), self.settings.embedding_batch_size):
                batch = group[start:start + self.settings.embedding_batch_size]
                vectors = self.embedding_model.embed_documents([chunk.text for chunk in batch])
                self.vector_store.upsert(collection, batch, vectors)
                self.sparse_store.upsert(index, batch)
                logger.info("indexed %d/%d chunks into %s and %s", start + len(batch), len(group), collection, index)
