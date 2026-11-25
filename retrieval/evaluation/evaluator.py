"""Stage-aware retrieval evaluation runner."""
from __future__ import annotations

from typing import Any

from retrieval.evaluation.metrics import evaluate_rankings
from retrieval.evaluation.dataset import adapt_gold_record
from retrieval.evaluation.pooling import STAGES


class RetrievalEvaluator:
    # Receive a retrieval callable so evaluation does not own live dependencies.
    def __init__(self, retrieve: Any):
        self.retrieve = retrieve

    def _get_response(self, query, **kwargs):
        function = self.retrieve if callable(self.retrieve) else self.retrieve.retrieve
        return function(query, **kwargs)

    # Evaluate named retrieval stages against manually labeled gold data.
    def evaluate(self, gold: dict[str, dict], stage: str = "final", k: int = 10):
        rankings, rows = {}, []
        for query in gold:
            response = self._get_response(query, stage=stage, k=k)
            results = response.results if hasattr(response, "results") else response
            rankings[query] = [result.chunk_id for result in results]
            rows.extend({"query": query, "rank": rank, "chunk_id": result.chunk_id, "retrieved_score": result.score, "relevant": result.chunk_id in set(gold[query].get("relevant_chunk_ids", [])), "source_file": result.metadata.get("source_file"), "title": result.metadata.get("title"), "language": result.metadata.get("language")} for rank, result in enumerate(results, 1))
        summary, per_query = evaluate_rankings(rankings, gold, (1, 3, 5, 10))
        return summary, per_query, rows

    def evaluate_stages(self, rows, stages=STAGES, k: int = 10):
        adapted = [adapt_gold_record(row) for row in rows] if not isinstance(rows, dict) else [adapt_gold_record(row) for row in rows.values()]
        gold = {row["query"]: row for row in adapted}
        reports = {}
        for stage in stages:
            rankings, output_rows = {}, []
            for query, label in gold.items():
                response = self._get_response(query, stage=stage, k=k)
                results = response.results if hasattr(response, "results") else response
                rankings[query] = [item.chunk_id for item in results]
                for rank, item in enumerate(results, 1):
                    output_rows.append({"query": query, "query_id": label["id"], "category": label.get("category"), "rank": rank,
                                        "chunk_id": item.chunk_id, "retrieved_score": item.score,
                                        "relevant": item.chunk_id in label["relevant_chunk_ids"],
                                        "source_file": item.metadata.get("source_file") or item.metadata.get("file_name") or item.metadata.get("pdf_name"),
                                        "title": item.metadata.get("title"), "language": item.metadata.get("language")})
            summary, per_query = evaluate_rankings(rankings, gold, (1, 3, 5, 10))
            reports[stage] = {"summary": summary, "per_query": per_query, "rows": output_rows}
        return reports

    def evaluate_abstention(self, rows, k: int = 10):
        records = [adapt_gold_record(row) for row in rows] if not isinstance(rows, dict) else [adapt_gold_record(row) for row in rows.values()]
        details, correct, retrieval_failures, unsupported = [], 0, 0, 0
        for label in records:
            response = self._get_response(label["query"], stage="final", k=k)
            if response.domain_decision == "unsupported_language":
                actual = "unsupported_language"
            elif response.domain_decision == "out_of_scope":
                actual = "out_of_scope"
            elif response.crag_evaluation is None or response.crag_evaluation.decision != "correct":
                actual = "abstained"
            else:
                actual = "answered"
            expected_abstain = label["should_abstain"]
            language_preserved = actual != "unsupported_language" if not expected_abstain else True
            is_correct = (actual in {"abstained", "out_of_scope"}) if expected_abstain else actual == "answered"
            is_failure = expected_abstain and actual == "abstained" and response.crag_evaluation is not None and response.crag_evaluation.diagnostic_reason == "retrieval_failure"
            correct += is_correct
            retrieval_failures += is_failure
            unsupported += actual == "unsupported_language"
            details.append({"query_id": label["id"], "query": label["query"], "should_abstain": expected_abstain,
                           "actual_status": actual, "correct": bool(is_correct), "retrieval_failure": bool(is_failure),
                           "language_policy_preserved": bool(language_preserved)})
        count = len(records)
        return {"evaluated_queries": count, "correct_outcomes": correct, "incorrect_outcomes": count - correct,
                "behavior_accuracy": correct / count if count else None, "retrieval_failures": retrieval_failures,
                "unsupported_language_outcomes": unsupported, "details": details}
