"""Interactive CLI for selecting human relevance labels from retrieved chunks."""
from __future__ import annotations
import argparse
import json
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from retrieval.config import Settings
from retrieval.dependencies import build_retriever
from retrieval.evaluation.dataset import load_queries
from retrieval.evaluation.pooling import STAGES, pool_candidates, reviewed_rows_to_gold, write_review_csv

# Collect manually selected relevant chunk IDs for each supplied query.
def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("queries")
    parser.add_argument("--output", default="data/evaluation/review_pool.jsonl")
    parser.add_argument("--k", type=int, default=20)
    parser.add_argument("--csv-output", help="Optional annotator-friendly CSV export alongside the JSONL review pool.")
    parser.add_argument("--convert-reviewed", action="store_true", help="Convert reviewed pool JSONL into compatible gold JSONL.")
    args = parser.parse_args()
    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    rows = load_queries(args.queries)
    if args.convert_reviewed:
        output.write_text("".join(json.dumps(row, ensure_ascii=False) + "\n" for row in reviewed_rows_to_gold(rows)), encoding="utf-8")
        return
    retriever = build_retriever(Settings())
    pooled = []
    with output.open("w", encoding="utf-8") as handle:
        for row in rows:
            stage_results = {stage: retriever.retrieve(row["query"], stage=stage, k=args.k).results for stage in STAGES}
            review_row = pool_candidates(row, stage_results)
            pooled.append(review_row)
            handle.write(json.dumps(review_row, ensure_ascii=False) + "\n")
    if args.csv_output:
        write_review_csv(pooled, args.csv_output)

if __name__ == "__main__":
    main()
