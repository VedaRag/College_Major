from retrieval.retrieval.rrf import reciprocal_rank_fusion
from retrieval.schemas import RetrievalResult


# Fuse rankings by chunk ID without comparing raw scores.
def test_rrf_deduplicates_and_records_score():
    first = RetrievalResult("a", "d", "a", 999.0, {})
    second = RetrievalResult("b", "d", "b", -10.0, {})
    fused = reciprocal_rank_fusion([[first, second], [second, first]], 60)
    assert [item.chunk_id for item in fused] == ["a", "b"]
    assert all("rrf_score" in item.metadata for item in fused)
