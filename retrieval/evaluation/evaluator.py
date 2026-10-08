"""Stage-aware retrieval evaluation runner."""
from __future__ import annotations

from typing import Any

from retrieval.evaluation.metrics import evaluate_rankings


class RetrievalEvaluator:
    # Receive a retrieval callable so evaluation does not own live dependencies.
    def __init__(self, retrieve: Any):
        self.retrieve = retrieve

    # Evaluate named retrieval stages against manually labeled gold data.
    def evaluate(self, gold: dict[str, dict], stage: str = "final", k: int = 10):
        rankings, rows = {}, []
        for query in gold:
            response = self.retrieve(query, stage=stage, k=k)
            results = response.results if hasattr(response, "results") else response
            rankings[query] = [result.chunk_id for result in results]
            rows.extend({"query": query, "rank": rank, "chunk_id": result.chunk_id, "retrieved_score": result.score, "relevant": result.chunk_id in set(gold[query].get("relevant_chunk_ids", [])), "source_file": result.metadata.get("source_file"), "title": result.metadata.get("title"), "language": result.metadata.get("language")} for rank, result in enumerate(results, 1))
        summary, per_query = evaluate_rankings(rankings, gold, (1, 3, 5, 10))
        return summary, per_query, rows
