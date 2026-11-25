"""Mathematically defined retrieval metrics based on human labels."""
from __future__ import annotations

import math
from typing import Iterable


def _validate_k(k: int) -> None:
    if isinstance(k, bool) or not isinstance(k, int) or k < 1:
        raise ValueError("k must be a positive integer")


def _validate_grades(grades: dict[str, int]) -> None:
    for chunk_id, grade in grades.items():
        if isinstance(grade, bool) or not isinstance(grade, int) or grade not in (0, 1, 2, 3):
            raise ValueError(f"invalid relevance grade for {chunk_id}: use integer 0, 1, 2, or 3")


def average_precision(retrieved: list[str], relevant: set[str], k: int) -> float:
    _validate_k(k)
    if not relevant:
        return 0.0
    hits, total, seen = 0, 0.0, set()
    for rank, chunk_id in enumerate(retrieved[:k], 1):
        if chunk_id in relevant and chunk_id not in seen:
            seen.add(chunk_id)
            hits += 1
            total += hits / rank
    return total / min(len(relevant), k)


def dcg(retrieved: list[str], grades: dict[str, int], k: int) -> float:
    _validate_k(k)
    _validate_grades(grades)
    total, seen = 0.0, set()
    for rank, chunk_id in enumerate(retrieved[:k], 1):
        if chunk_id in seen:
            continue
        seen.add(chunk_id)
        total += (2 ** grades.get(chunk_id, 0) - 1) / math.log2(rank + 1)
    return total


def ranking_metrics(retrieved: list[str], relevant: set[str], graded_relevance: dict[str, int], cutoffs: Iterable[int] = (1, 3, 5, 10)) -> dict[str, float]:
    _validate_grades(graded_relevance)
    grades = {chunk: 1 for chunk in relevant}
    grades.update(graded_relevance)
    values = {}
    for k in cutoffs:
        _validate_k(k)
        ranked = retrieved[:k]
        unique_hits = set(ranked) & relevant
        hit_count = len(unique_hits)
        values[f"HitRate@{k}"] = float(hit_count > 0)
        values[f"Recall@{k}"] = hit_count / len(relevant) if relevant else 0.0
        # Fixed-cutoff precision: absent result slots count as non-relevant.
        values[f"Precision@{k}"] = hit_count / k
        first = next((rank for rank, chunk_id in enumerate(ranked, 1) if chunk_id in relevant), None)
        values[f"MRR@{k}"] = 1.0 / first if first else 0.0
        values[f"MAP@{k}"] = average_precision(retrieved, relevant, k)
        ideal = sorted((grade for grade in grades.values() if grade > 0), reverse=True)
        ideal_dcg = sum((2 ** grade - 1) / math.log2(rank + 1) for rank, grade in enumerate(ideal[:k], 1))
        values[f"nDCG@{k}"] = dcg(retrieved, grades, k) / ideal_dcg if ideal_dcg else 0.0
    return values


def evaluate_rankings(rankings: dict[str, list[str]], gold: dict[str, dict], cutoffs: Iterable[int] = (1, 3, 5, 10)) -> tuple[dict[str, float], dict[str, dict[str, float]]]:
    ranking_gold = {query: label for query, label in gold.items() if not label.get("should_abstain", False)}
    details = {
        query: ranking_metrics(
            rankings.get(query, []),
            set(label.get("relevant_chunk_ids", label.get("expected_chunk_ids", []))),
            {key: value for key, value in (label.get("graded_relevance") or {}).items()},
            cutoffs,
        )
        for query, label in ranking_gold.items()
    }
    names = next(iter(details.values()), {}).keys()
    summary = {name: sum(detail[name] for detail in details.values()) / len(details) for name in names} if details else {}
    return summary, details
