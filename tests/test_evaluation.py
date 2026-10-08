from retrieval.evaluation.metrics import evaluate_rankings


# Calculate human-label-based ranking metrics correctly.
def test_evaluation_metrics_match_known_ranking():
    summary, details = evaluate_rankings({"q": ["bad", "good"]}, {"q": {"relevant_chunk_ids": ["good"], "graded_relevance": {"good": 3}}})
    assert summary["HitRate@1"] == 0.0
    assert summary["Recall@3"] == 1.0
    assert summary["MRR@3"] == 0.5
    assert details["q"]["nDCG@3"] > 0


def test_evaluation_uses_binary_relevance_for_ndcg_when_grades_are_missing():
    summary, _ = evaluate_rankings({"q": ["good"]}, {"q": {"relevant_chunk_ids": ["good"]}})
    assert summary["nDCG@1"] == 1.0
