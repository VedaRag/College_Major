"""Human-label-based retrieval evaluation."""
from .dataset import adapt_gold_record, load_gold, load_jsonl, load_queries, validate_gold_dataset
from .evaluator import RetrievalEvaluator
from .metrics import average_precision, dcg, evaluate_rankings, ranking_metrics
from .pooling import (
    GRADE_DESCRIPTIONS,
    STAGES,
    complete_answerable_gold,
    evaluate_answer_grounding,
    evaluate_behavior_outcomes,
    pool_candidates,
    reviewed_rows_to_gold,
    validate_reviewed_rows,
    write_review_csv,
)

import json
from pathlib import Path


def write_evaluation_artifacts(root, stage_reports, abstention_report, run_metadata):
    """Write machine-readable run, per-stage, and behavior reports."""
    root = Path(root)
    root.mkdir(parents=True, exist_ok=True)
    paths = {"metadata": root / "run.json", "abstention": root / "abstention.json"}
    paths["metadata"].write_text(json.dumps(run_metadata, ensure_ascii=False, indent=2), encoding="utf-8")
    paths["abstention"].write_text(json.dumps(abstention_report, ensure_ascii=False, indent=2), encoding="utf-8")
    for stage, report in stage_reports.items():
        path = root / f"{stage}.json"
        path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        paths[stage] = path
    return {key: str(value) for key, value in paths.items()}

__all__ = [
    "GRADE_DESCRIPTIONS",
    "RetrievalEvaluator",
    "STAGES",
    "complete_answerable_gold",
    "adapt_gold_record",
    "average_precision",
    "dcg",
    "evaluate_answer_grounding",
    "evaluate_behavior_outcomes",
    "evaluate_rankings",
    "load_gold",
    "load_jsonl",
    "load_queries",
    "pool_candidates",
    "ranking_metrics",
    "reviewed_rows_to_gold",
    "validate_reviewed_rows",
    "write_review_csv",
    "validate_gold_dataset",
    "write_evaluation_artifacts",
]
