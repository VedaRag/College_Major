from typing import List, Dict

from .models import RetrievalResult


def reciprocal_rank_fusion(
    result_lists: List[List[RetrievalResult]],
    k: int = 60,
) -> List[RetrievalResult]:

    fused_scores: Dict[str, float] = {}
    result_lookup: Dict[str, RetrievalResult] = {}

    for results in result_lists:

        for rank, result in enumerate(results, start=1):

            chunk_id = result.chunk_id

            fused_scores[chunk_id] = (
                fused_scores.get(chunk_id, 0.0)
                + 1.0 / (k + rank)
            )

            result_lookup[chunk_id] = result

    ranked_ids = sorted(
        fused_scores,
        key=fused_scores.get,
        reverse=True,
    )

    return [
        RetrievalResult(
            chunk_id=result_lookup[chunk_id].chunk_id,
            text=result_lookup[chunk_id].text,
            score=fused_scores[chunk_id],
            metadata=result_lookup[chunk_id].metadata,
        )
        for chunk_id in ranked_ids
    ]