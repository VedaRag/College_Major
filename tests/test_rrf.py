from retrieval.retrieval.rrf import reciprocal_rank_fusion
from retrieval.schemas import RetrievalResult


# Fuse rankings by chunk ID without comparing raw scores.
def test_rrf_deduplicates_and_records_score():
    first = RetrievalResult("a", "d", "a", 999.0, {})
    second = RetrievalResult("b", "d", "b", -10.0, {})
    fused = reciprocal_rank_fusion([[first, second], [second, first]], 60)
    assert [item.chunk_id for item in fused] == ["a", "b"]
    assert all("rrf_score" in item.metadata for item in fused)
import math
import pytest



def test_rrf_uses_one_based_ranks_weighted_scores_and_deterministic_ties():
    a = RetrievalResult("a", "d", "a", 100, {})
    b = RetrievalResult("b", "d", "b", -100, {})
    fused = reciprocal_rank_fusion([[a], [b]], k=10, weights=[2, 2])
    assert [(item.chunk_id, item.score) for item in fused] == [("a", 2 / 11), ("b", 2 / 11)]


def test_rrf_counts_duplicate_chunk_only_at_its_first_rank_per_list_and_does_not_mutate_inputs():
    item = RetrievalResult("a", "d", "a", 1, {"retrieval_origin": {"target": "x"}})
    fused = reciprocal_rank_fusion([[item, item]], k=10)
    assert fused[0].score == 1 / 11
    assert item.metadata == {"retrieval_origin": {"target": "x"}}


@pytest.mark.parametrize("weights", ([math.nan], [-1], [math.inf]))
def test_rrf_rejects_invalid_weights(weights):
    with pytest.raises(ValueError):
        reciprocal_rank_fusion([[]], weights=weights)


def test_rrf_rejects_weight_count_mismatch():
    with pytest.raises(ValueError):
        reciprocal_rank_fusion([[]], weights=[1, 2])


def test_rrf_rejects_nonpositive_k():
    with pytest.raises(ValueError):
        reciprocal_rank_fusion([[]], k=0)
