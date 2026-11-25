"""Candidate pooling and reviewer-label conversion for retrieval evaluation."""
from __future__ import annotations

import csv
from pathlib import Path
from typing import Any, Iterable


STAGES = ("dense", "bm25", "rrf", "reranked", "final")
GRADE_DESCRIPTIONS = {0: "irrelevant", 1: "background", 2: "relevant", 3: "strong evidence"}


# Combine stage rankings by chunk ID without conflating their rank or score values.
def pool_candidates(query_row: dict[str, Any], stage_results: dict[str, Iterable[Any]]) -> dict[str, Any]:
    candidates: dict[str, dict[str, Any]] = {}
    for stage, results in stage_results.items():
        for rank, result in enumerate(results, 1):
            metadata = getattr(result, "metadata", {}) or {}
            record = candidates.setdefault(result.chunk_id, {
                "chunk_id": result.chunk_id,
                "document_id": result.document_id,
                "text": result.text,
                "title": metadata.get("title"),
                "author": metadata.get("author"),
                "file_name": metadata.get("file_name") or metadata.get("pdf_name") or metadata.get("source_file"),
                "page_number": metadata.get("page_number"),
                "chapter": metadata.get("chapter"),
                "section": metadata.get("section"),
                "language": metadata.get("language"),
                "source_url": metadata.get("source_url"),
                "stage_ranks": {},
                "stage_scores": {},
                "relevance_grade": None,
                "review_note": None,
            })
            if stage not in record["stage_ranks"]:
                record["stage_ranks"][stage] = rank
                record["stage_scores"][stage] = result.score
    return {
        "query_id": query_row.get("id", query_row.get("query_id")),
        "query": query_row["query"],
        "category": query_row.get("category"),
        "language": query_row.get("language"),
        "expected_behavior": query_row.get("expected_behavior", "answerable"),
        "annotation_source": "human_required",
        "completion_status": "unreviewed",
        "candidates": list(candidates.values()),
        "additional_relevant_chunk_ids": [],
    }


# Flatten a pooled review file into a spreadsheet-friendly candidate-per-row CSV.
def write_review_csv(rows: Iterable[dict[str, Any]], destination: str | Path) -> None:
    fieldnames = ["query_id", "query", "category", "query_language", "expected_behavior", "completion_status", "chunk_id", "document_id", "text", "title", "author", "file_name", "page_number", "chapter", "section", "language", "source_url", "relevance_grade", "review_note"]
    fieldnames.extend(f"{stage}_{value}" for stage in STAGES for value in ("rank", "score"))
    with Path(destination).open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            for candidate in row.get("candidates", []):
                flat = {key: candidate.get(key) for key in fieldnames if key in candidate}
                flat.update({"query_id": row.get("query_id"), "query": row.get("query"), "category": row.get("category"), "query_language": row.get("language"), "expected_behavior": row.get("expected_behavior"), "completion_status": row.get("completion_status")})
                for stage in STAGES:
                    flat[f"{stage}_rank"] = candidate.get("stage_ranks", {}).get(stage)
                    flat[f"{stage}_score"] = candidate.get("stage_scores", {}).get(stage)
                writer.writerow(flat)


# Validate reviewer identifiers and grade completeness before creating trusted gold labels.
def validate_reviewed_rows(rows: Iterable[dict[str, Any]]) -> list[dict[str, Any]]:
    validated = []
    query_ids = set()
    for row_number, row in enumerate(rows, 1):
        query_id, query = row.get("query_id"), row.get("query")
        if not isinstance(query_id, str) or not query_id.strip() or not isinstance(query, str) or not query.strip():
            raise ValueError(f"Review row {row_number} requires non-empty query_id and query.")
        if query_id in query_ids:
            raise ValueError(f"Duplicate query_id in reviewed annotations: {query_id}")
        query_ids.add(query_id)
        candidates, chunk_ids = row.get("candidates"), set()
        if not isinstance(candidates, list):
            raise ValueError(f"Review row {query_id} must contain a candidates list.")
        completion = row.get("completion_status", "incomplete")
        for candidate in candidates:
            chunk_id = candidate.get("chunk_id")
            if not isinstance(chunk_id, str) or not chunk_id.strip() or chunk_id in chunk_ids:
                raise ValueError(f"Review row {query_id} has a missing or duplicate chunk_id.")
            chunk_ids.add(chunk_id)
            grade = candidate.get("relevance_grade")
            if grade is None or grade == "":
                if completion == "complete":
                    raise ValueError(f"Review row {query_id} is complete but {chunk_id} has no relevance grade.")
                continue
            if isinstance(grade, bool) or not isinstance(grade, int) or grade not in GRADE_DESCRIPTIONS:
                raise ValueError(f"Review row {query_id} has invalid relevance grade for {chunk_id}; use 0, 1, 2, or 3.")
        additional = row.get("additional_relevant_chunk_ids", [])
        if not isinstance(additional, list) or len(additional) != len(set(additional)) or any(not isinstance(value, str) or not value.strip() for value in additional):
            raise ValueError(f"Review row {query_id} has invalid additional_relevant_chunk_ids.")
        if any(chunk_id in chunk_ids and next(c for c in candidates if c["chunk_id"] == chunk_id).get("relevance_grade") == 0 for chunk_id in additional):
            raise ValueError(f"Review row {query_id} has inconsistent additional_relevant_chunk_ids.")
        validated.append(row)
    return validated


# Convert completed reviewer records into the existing relevant_chunk_ids-compatible gold format.
def reviewed_rows_to_gold(rows: Iterable[dict[str, Any]]) -> list[dict[str, Any]]:
    converted = []
    for row in validate_reviewed_rows(rows):
        grades = {
            candidate["chunk_id"]: int(candidate["relevance_grade"])
            for candidate in row.get("candidates", [])
            if candidate.get("chunk_id") and candidate.get("relevance_grade") is not None and 0 <= int(candidate["relevance_grade"]) <= 3
        }
        additional = [str(chunk_id) for chunk_id in row.get("additional_relevant_chunk_ids", []) if chunk_id not in grades]
        relevant_ids = [chunk_id for chunk_id, grade in grades.items() if grade > 0] + additional
        converted.append({
            "query_id": row.get("query_id"),
            "query": row.get("query"),
            "category": row.get("category"),
            "language": row.get("language"),
            "expected_behavior": row.get("expected_behavior", "answerable"),
            "annotation_source": row.get("annotation_source", "human"),
            "completion_status": row.get("completion_status", "incomplete"),
            "relevant_chunk_ids": relevant_ids,
            "expected_chunk_ids": list(relevant_ids),
            "graded_relevance": grades,
        })
    return converted


# Select only fully reviewed answerable records for ranking metrics.
def complete_answerable_gold(rows: Iterable[dict[str, Any]]) -> tuple[dict[str, dict[str, Any]], dict[str, str]]:
    complete, skipped = {}, {}
    for row in rows:
        query = row.get("query")
        if not query:
            continue
        if row.get("should_abstain") is True or row.get("expected_behavior") in {"out_of_scope", "unanswerable"}:
            skipped[query] = "non-ranking behavior is measured separately"
        elif row.get("completion_status") not in {None, "complete"}:
            skipped[query] = "human labels are incomplete"
        elif not row.get("relevant_chunk_ids"):
            skipped[query] = "no reviewer-confirmed relevant chunks"
        else:
            complete[query] = row
    return complete, skipped


# Measure reviewed out-of-scope and abstention behavior apart from ranking relevance.
def evaluate_behavior_outcomes(rows: Iterable[dict[str, Any]], outcomes: dict[str, str]) -> dict[str, Any]:
    rows = list(rows)
    reviewed, correct, retrieval_failures, unsupported, details = 0, 0, 0, 0, []
    expected_statuses = {"out_of_scope": {"out_of_scope"}, "unanswerable": {"abstained", "out_of_scope"}}
    for row in rows:
        should_abstain = row.get("should_abstain")
        expected = expected_statuses.get(row.get("expected_behavior"))
        if should_abstain is None and not expected:
            continue
        actual = outcomes.get(row.get("query"))
        if hasattr(actual, "domain_decision"):
            response = actual
            if response.domain_decision == "unsupported_language":
                actual = "unsupported_language"
            elif response.domain_decision == "out_of_scope":
                actual = "out_of_scope"
            elif response.crag_evaluation is None or response.crag_evaluation.decision != "correct":
                actual = "retrieval_failure" if response.crag_evaluation and response.crag_evaluation.diagnostic_reason == "retrieval_failure" else "abstained"
            else:
                actual = "answered"
        is_correct = actual in ({"abstained", "out_of_scope"} if should_abstain else {"answered"}) if isinstance(should_abstain, bool) else actual in expected
        reviewed += 1
        correct += is_correct
        retrieval_failure = actual == "retrieval_failure"
        retrieval_failures += retrieval_failure
        unsupported += actual == "unsupported_language"
        details.append({"query_id": row.get("id", row.get("query_id")), "query": row.get("query"), "expected_behavior": row.get("expected_behavior"), "should_abstain": should_abstain, "actual_status": actual, "correct": is_correct, "retrieval_failure": retrieval_failure, "language_policy_preserved": actual != "unsupported_language"})
    return {"reviewed_queries": reviewed, "evaluated_queries": reviewed, "correct_queries": correct, "correct_outcomes": correct, "incorrect_outcomes": reviewed-correct, "retrieval_failures": retrieval_failures, "unsupported_language_outcomes": unsupported, "behavior_accuracy": correct / reviewed if reviewed else None, "details": details}


# Summarize only explicit human grounding reviews when reviewer references are supplied.
def evaluate_answer_grounding(rows: Iterable[dict[str, Any]]) -> dict[str, Any]:
    reviewed = [row for row in rows if isinstance(row.get("reference_answer"), str) and row["reference_answer"].strip() and isinstance(row.get("answer_grounded"), bool)]
    grounded = sum(row["answer_grounded"] for row in reviewed)
    return {"reviewed_answers": len(reviewed), "grounded_answers": grounded, "grounding_rate": grounded / len(reviewed) if reviewed else None, "skipped_without_human_review": sum(1 for row in rows if row not in reviewed)}
