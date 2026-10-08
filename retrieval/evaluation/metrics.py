"""Mathematically defined retrieval metrics based on human labels."""
from __future__ import annotations

import math
from typing import Iterable


# Compute average precision at a ranking cutoff.
def average_precision(retrieved: list[str], relevant: set[str], k: int) -> float:
    if not relevant:
        return 0.0
    hits, total = 0, 0.0
    for rank, chunk_id in enumerate(retrieved[:k], 1):
        if chunk_id in relevant:
            hits += 1
            total += hits / rank
    return total / min(len(relevant), k)


# Compute discounted cumulative gain from integer relevance grades.
def dcg(retrieved: list[str], grades: dict[str, int], k: int) -> float:
    return sum((2 ** grades.get(chunk_id, 0) - 1) / math.log2(rank + 1) for rank, chunk_id in enumerate(retrieved[:k], 1))


# Compute all required per-query ranking metrics at supplied cutoffs.
def ranking_metrics(retrieved: list[str], relevant: set[str], graded_relevance: dict[str, int], cutoffs: Iterable[int] = (1, 3, 5, 10)) -> dict[str, float]:
    grades = graded_relevance or {chunk_id: 1 for chunk_id in relevant}
    values = {}
    for k in cutoffs:
        ranked = retrieved[:k]
        hits = sum(chunk_id in relevant for chunk_id in ranked)
        values[f"HitRate@{k}"] = float(hits > 0)
        values[f"Recall@{k}"] = hits / len(relevant) if relevant else 0.0
        values[f"Precision@{k}"] = hits / k
        first = next((rank for rank, chunk_id in enumerate(ranked, 1) if chunk_id in relevant), None)
        values[f"MRR@{k}"] = 1.0 / first if first else 0.0
        values[f"MAP@{k}"] = average_precision(retrieved, relevant, k)
        ideal = sorted(grades.values(), reverse=True)
        ideal_dcg = sum((2 ** grade - 1) / math.log2(rank + 1) for rank, grade in enumerate(ideal[:k], 1))
        values[f"nDCG@{k}"] = dcg(retrieved, grades, k) / ideal_dcg if ideal_dcg else 0.0
    return values


# Macro-average metrics across query rankings and human gold labels.
def evaluate_rankings(rankings: dict[str, list[str]], gold: dict[str, dict], cutoffs: Iterable[int] = (1, 3, 5, 10)) -> tuple[dict[str, float], dict[str, dict[str, float]]]:
    details = {query: ranking_metrics(rankings.get(query, []), set(label.get("relevant_chunk_ids", [])), {key: int(value) for key, value in label.get("graded_relevance", {}).items()}, cutoffs) for query, label in gold.items()}
    names = next(iter(details.values()), {}).keys()
    summary = {name: sum(detail[name] for detail in details.values()) / len(details) for name in names} if details else {}
    return summary, details
