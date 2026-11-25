"""Inspect pre-chunked JSON data without modifying any index."""
from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from retrieval.ingestion.loader import discover_json_files, load_json_chunks
from retrieval.ingestion.validator import estimate_tokens, validate_records
from retrieval.schemas import DocumentChunk


# Build a serializable dataset quality report.
def inspect(data_dir: str) -> dict:
    files, chunks, errors = list(discover_json_files(data_dir)), [], []
    for path in files:
        try:
            chunks.extend(DocumentChunk.from_record(row, str(path)) for row in load_json_chunks(path, errors))
        except (OSError, ValueError, json.JSONDecodeError) as error:
            errors.append(f"{path}: {error}")
    valid, report = validate_records(chunks)
    lengths, tokens = [len(chunk.text) for chunk in valid], [estimate_tokens(chunk.text) for chunk in valid]
    return {"total_files": len(files), "total_records": report.total_records, "valid_records": report.valid_records, "invalid_records": report.invalid_records, "empty_text": report.empty_text, "duplicate_chunk_ids": report.duplicate_chunk_ids, "duplicate_normalized_text": report.duplicate_text_count, "duplicate_source_files": report.duplicate_source_files, "records_by_language": dict(Counter(chunk.language or "unknown" for chunk in valid)), "records_by_script": dict(Counter(chunk.script or "unknown" for chunk in valid)), "records_by_extraction_method": dict(Counter(chunk.extraction_method or "unknown" for chunk in valid)), "min_text_length": min(lengths, default=0), "max_text_length": max(lengths, default=0), "average_text_length": sum(lengths) / len(lengths) if lengths else 0, "token_length_distribution": {"min": min(tokens, default=0), "max": max(tokens, default=0), "average": sum(tokens) / len(tokens) if tokens else 0}, "oversized_records": report.oversized_records, "errors": errors + report.errors}


# Run the read-only inspection CLI.
def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--data-dir", default="data/final_jsonl")
    parser.add_argument("--report", nargs="?", const="data/dataset_report.json")
    args = parser.parse_args()
    report = inspect(args.data_dir)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    if args.report:
        Path(args.report).write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
