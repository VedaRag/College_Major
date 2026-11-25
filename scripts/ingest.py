"""CLI for validated batch ingestion into Qdrant and Elasticsearch."""
from __future__ import annotations
import argparse
import logging
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from retrieval.config import Settings
from retrieval.dependencies import build_stores
from retrieval.ingestion.ingestor import IngestionService

# Run ingestion without implicitly downloading or indexing on import.
def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--recreate", action="store_true")
    parser.add_argument("--language")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--target", choices=["both", "qdrant", "elastic"], default="both")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    settings = Settings()
    logging.info("ingestion target=%s", args.target)
    # A dry run only reads and validates local JSON; it must not create clients,
    # connect to stores, or load the embedding model.
    embedding, vector, sparse = build_stores(settings, args.target) if not args.dry_run else (None, None, None)
    report = IngestionService(embedding, vector, sparse, settings, args.target).ingest(args.language, args.dry_run, args.recreate)
    print(f"valid={report.valid_records} invalid={report.invalid_records} empty={report.empty_text} duplicate_chunk_ids={len(report.duplicate_chunk_ids)} duplicate_text={report.duplicate_text_count}")

if __name__ == "__main__":
    main()
