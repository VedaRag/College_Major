"""Optional oversized-chunk splitting that preserves chunk lineage."""
from __future__ import annotations

from dataclasses import replace
import re

from retrieval.schemas import DocumentChunk


# Split only an oversized chunk into whitespace-token windows.
def rechunk_if_oversized(chunk: DocumentChunk, max_tokens: int, overlap_tokens: int) -> list[DocumentChunk]:
    tokens = re.findall(r"\S+", chunk.text)
    if len(tokens) <= max_tokens:
        return [chunk]
    if max_tokens < 1 or overlap_tokens >= max_tokens:
        raise ValueError("chunk overlap must be smaller than chunk max tokens")
    children, start, part = [], 0, 1
    while start < len(tokens):
        text = " ".join(tokens[start:start + max_tokens])
        children.append(replace(chunk, text=text, parent_chunk_id=chunk.chunk_id, chunk_id=f"{chunk.chunk_id}::part-{part}", chunk_index=(chunk.chunk_index or 0) * 100000 + part))
        start += max_tokens - overlap_tokens
        part += 1
    return children
