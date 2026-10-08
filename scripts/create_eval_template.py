"""Interactive CLI for selecting human relevance labels from retrieved chunks."""
from __future__ import annotations
import argparse
import json
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from retrieval.config import Settings
from retrieval.dependencies import build_retriever
from retrieval.evaluation.dataset import load_jsonl

# Collect manually selected relevant chunk IDs for each supplied query.
def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("queries")
    parser.add_argument("--output", default="data/evaluation/gold.jsonl")
    parser.add_argument("--k", type=int, default=10)
    args = parser.parse_args()
    output = Path(args.output); output.parent.mkdir(parents=True, exist_ok=True)
    retriever = build_retriever(Settings())
    with output.open("w", encoding="utf-8") as handle:
        for row in load_jsonl(args.queries):
            query = row.get("query")
            if not query: continue
            results = retriever.retrieve(query).results[:args.k]
            print("\nQUERY:", query)
            for rank, result in enumerate(results, 1): print(f"[{rank}] {result.chunk_id} | {result.metadata.get('source_file')} | {result.metadata.get('title')}\n{result.text}\n")
            ids = [value.strip() for value in input("Relevant chunk IDs (comma-separated; blank for none): ").split(",") if value.strip()]
            grades = {chunk_id: int(input(f"Grade 0-3 for {chunk_id}: ").strip() or "1") for chunk_id in ids}
            handle.write(json.dumps({"query": query, "relevant_chunk_ids": ids, "graded_relevance": grades}, ensure_ascii=False) + "\n")

if __name__ == "__main__":
    main()
