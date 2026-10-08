"""Evaluate live retrieval only against manually labeled ground truth."""
from __future__ import annotations
import argparse
import csv
import json
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from retrieval.config import Settings
from retrieval.dependencies import build_retriever
from retrieval.evaluation.dataset import load_gold
from retrieval.evaluation.metrics import evaluate_rankings

# Run selected retrieval-stage evaluation and save detailed results.
def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--gold", default="data/evaluation/gold.jsonl")
    parser.add_argument("--k", type=int, default=10)
    parser.add_argument("--stage", choices=["dense", "bm25", "rrf", "reranked", "final"], default="final")
    args = parser.parse_args()
    gold = load_gold(args.gold)
    if not gold or not any(row.get("relevant_chunk_ids") for row in gold.values()):
        raise SystemExit("No manually labeled relevant_chunk_ids found; metrics cannot be measured.")
    retriever, rankings, rows = build_retriever(Settings()), {}, []
    for query, label in gold.items():
        results = retriever.retrieve(query, stage=args.stage, k=args.k).results
        rankings[query] = [result.chunk_id for result in results]
        for rank, result in enumerate(results, 1):
            rows.append({"query": query, "rank": rank, "chunk_id": result.chunk_id, "retrieved_score": result.score, "relevant": result.chunk_id in set(label.get("relevant_chunk_ids", [])), "source_file": result.metadata.get("source_file"), "title": result.metadata.get("title"), "language": result.metadata.get("language")})
    summary, details = evaluate_rankings(rankings, gold)
    print(f"Queries evaluated: {len(gold)}")
    for metric, value in summary.items(): print(f"{metric}: {value:.4f}")
    destination = Path("data/evaluation")
    destination.mkdir(parents=True, exist_ok=True)
    (destination / "results.json").write_text(json.dumps({"stage": args.stage, "summary": summary, "per_query": details, "rows": rows}, indent=2), encoding="utf-8")
    with (destination / "results.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=["query", "rank", "chunk_id", "retrieved_score", "relevant", "source_file", "title", "language"])
        writer.writeheader(); writer.writerows(rows)

if __name__ == "__main__":
    main()
