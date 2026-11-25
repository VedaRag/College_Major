import csv
import json

import pytest

from retrieval.evaluation.pooling import complete_answerable_gold, evaluate_answer_grounding, evaluate_behavior_outcomes, pool_candidates, reviewed_rows_to_gold, validate_reviewed_rows, write_review_csv
from retrieval.schemas import RetrievalResult


# Preserve independent ranks and scores while deduplicating a candidate pool by chunk ID.
def test_candidate_pool_keeps_per_stage_values():
    dense = RetrievalResult("chunk-1", "doc", "text", .2, {"title": "A"})
    rrf = RetrievalResult("chunk-1", "doc", "text", .8, {"title": "A"})
    row = pool_candidates({"query_id": "q1", "query": "Agni", "category": "concept"}, {"dense": [dense], "rrf": [rrf]})
    assert len(row["candidates"]) == 1
    assert row["candidates"][0]["stage_ranks"] == {"dense": 1, "rrf": 1}
    assert row["candidates"][0]["stage_scores"] == {"dense": .2, "rrf": .8}
    assert row["completion_status"] == "unreviewed"


# Convert only reviewer-provided grades and keep the review completion status visible.
def test_review_conversion_does_not_invent_labels():
    rows = [{"query_id": "q1", "query": "Agni", "completion_status": "complete", "annotation_source": "human", "candidates": [{"chunk_id": "one", "relevance_grade": 3}, {"chunk_id": "two", "relevance_grade": 0}]}]
    gold = reviewed_rows_to_gold(rows)
    assert gold[0]["relevant_chunk_ids"] == ["one"]
    assert gold[0]["graded_relevance"] == {"one": 3, "two": 0}


# Exclude incomplete and non-ranking queries from retrieval metrics explicitly.
def test_complete_gold_reports_skipped_reasons():
    complete, skipped = complete_answerable_gold([
        {"query": "complete", "completion_status": "complete", "relevant_chunk_ids": ["a"]},
        {"query": "unfinished", "completion_status": "incomplete", "relevant_chunk_ids": ["a"]},
        {"query": "outside", "expected_behavior": "out_of_scope"},
    ])
    assert set(complete) == {"complete"}
    assert "human labels are incomplete" == skipped["unfinished"]
    assert "non-ranking behavior" in skipped["outside"]


# Reject a falsely completed annotation when a candidate grade remains blank.
def test_annotation_validation_rejects_incomplete_and_invalid_grades():
    row = {"query_id": "q1", "query": "Agni", "completion_status": "complete", "candidates": [{"chunk_id": "one", "relevance_grade": None}], "additional_relevant_chunk_ids": []}
    with pytest.raises(ValueError, match="no relevance grade"):
        validate_reviewed_rows([row])
    row["candidates"][0]["relevance_grade"] = 4
    with pytest.raises(ValueError, match="invalid relevance grade"):
        validate_reviewed_rows([row])


# Export blank review grades and independent stage values in a human-friendly CSV.
def test_review_csv_preserves_stage_fields_and_blank_labels(tmp_path):
    row = pool_candidates({"query_id": "q1", "query": "Agni", "language": "English"}, {"dense": [RetrievalResult("one", "doc", "text", .4, {})]})
    output = tmp_path / "review.csv"
    write_review_csv([row], output)
    exported = list(csv.DictReader(output.open(encoding="utf-8")))[0]
    assert exported["dense_rank"] == "1"
    assert exported["relevance_grade"] == ""


# Keep behavioral and answer-grounding measurements explicitly human-reviewed.
def test_behavior_and_grounding_evaluation_are_separate():
    rows = [{"query_id": "out", "query": "weather", "expected_behavior": "out_of_scope"}, {"query_id": "answer", "query": "Agni", "reference_answer": "Reviewed reference", "answer_grounded": True}]
    behavior = evaluate_behavior_outcomes(rows, {"weather": "out_of_scope"})
    grounding = evaluate_answer_grounding(rows)
    assert behavior["behavior_accuracy"] == 1.0
    assert grounding["grounding_rate"] == 1.0


# Keep repeated evaluation runs from overwriting an existing timestamped report directory.
def test_versioned_report_destination_is_unique(tmp_path):
    from scripts.evaluate_retrieval import _versioned_destination
    first = _versioned_destination(tmp_path, "20261010T000000Z")
    second = _versioned_destination(tmp_path, "20261010T000000Z")
    assert first.name == "20261010T000000Z"
    assert second.name == "20261010T000000Z-1"


# Produce per-stage, behavior, and grounding files using only a mocked retriever.
def test_evaluation_runner_writes_versioned_reports_without_live_services(tmp_path, monkeypatch):
    from scripts import evaluate_retrieval
    gold_path = tmp_path / "gold.jsonl"
    corpus_path = tmp_path / "corpus.jsonl"
    gold_path.write_text("\n".join([
        json.dumps({"id": "q1", "query": "Agni", "expected_chunk_ids": ["good"], "should_abstain": False}),
        json.dumps({"id": "out", "query": "weather", "expected_chunk_ids": [], "expected_behavior": "out_of_scope", "should_abstain": True}),
    ]) + "\n", encoding="utf-8")
    corpus_path.write_text(json.dumps({"chunk_id": "good", "text": "Agni text", "title": "Corpus"}) + "\n", encoding="utf-8")
    class Retriever:
        def retrieve(self, query, stage, k):
            if query == "weather":
                return type("Response", (), {"domain_decision": "out_of_scope", "crag_evaluation": None})()
            return type("Response", (), {"domain_decision": "in_scope", "crag_evaluation": type("Evaluation", (), {"decision": "correct"})(), "results": [RetrievalResult("good", "doc", "Agni text", .9, {"title": "Corpus"})]})()
    monkeypatch.setattr(evaluate_retrieval, "build_retriever", lambda settings: Retriever())
    monkeypatch.setattr("sys.argv", ["evaluate_retrieval.py", "--gold", str(gold_path), "--corpus", str(corpus_path), "--report-dir", str(tmp_path / "reports")])
    assert evaluate_retrieval.main() == 0
    report = next((tmp_path / "reports").iterdir())
    assert {"dense.json", "bm25.json", "rrf.json", "reranked.json", "final.json", "abstention.json", "answer_grounding.json", "expected_passages_for_review.jsonl", "run.json"}.issubset({path.name for path in report.iterdir()})


def test_smoke_mode_requires_real_rankings_and_writes_success_artifacts(tmp_path, monkeypatch):
    from scripts import evaluate_retrieval
    gold_path, corpus_path = tmp_path / "gold.jsonl", tmp_path / "corpus.jsonl"
    gold_path.write_text("\n".join([
        json.dumps({"id": "q1", "query": "Agni in Ayurveda?", "expected_chunk_ids": ["good"], "should_abstain": False}),
        json.dumps({"id": "q2", "query": "Bitcoin price?", "expected_chunk_ids": [], "should_abstain": True}),
    ]) + "\n", encoding="utf-8")
    corpus_path.write_text(json.dumps({"chunk_id": "good", "text": "Agni in Ayurveda"}) + "\n", encoding="utf-8")

    class Retriever:
        def retrieve(self, query, stage, k):
            if query.startswith("Bitcoin"):
                return type("Response", (), {"domain_decision": "out_of_scope", "crag_evaluation": None})()
            return type("Response", (), {
                "domain_decision": "in_scope",
                "crag_evaluation": type("Evaluation", (), {"decision": "correct"})(),
                "results": [RetrievalResult("good", "doc", "Agni in Ayurveda", .9, {})],
            })()

    monkeypatch.setattr(evaluate_retrieval, "build_retriever", lambda settings: Retriever())
    report_root = tmp_path / "smoke"
    monkeypatch.setattr("sys.argv", ["evaluate_retrieval.py", "--gold", str(gold_path), "--corpus", str(corpus_path),
                                      "--report-dir", str(report_root), "--smoke", "--stage", "all"])
    assert evaluate_retrieval.main() == 0
    report = next(report_root.iterdir())
    run = json.loads((report / "run.json").read_text(encoding="utf-8"))
    assert run["status"] == "completed"
    assert run["evaluated_answerable_queries"] == 1
    assert run["stage_metrics_measured"] is True
    for stage in ("dense", "bm25", "rrf", "reranked", "final"):
        assert json.loads((report / f"{stage}.json").read_text(encoding="utf-8"))["rows"][0]["chunk_id"] == "good"
