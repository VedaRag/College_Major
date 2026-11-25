# Retrieval evaluation data

`gold.jsonl` is the canonical manually labelled evaluation dataset. The
adapter in `retrieval.evaluation.dataset` preserves source fields and IDs,
maps `expected_chunk_ids` to `relevant_chunk_ids`, carries
`should_abstain`, and supplies `expected_behavior` (`answerable` or
`unanswerable`) when the source does not specify it. Abstention records are
excluded from ranking averages and are measured separately.

`queries.jsonl` remains a distinct unlabelled query set. It is not joined to
gold because it has no verified shared ID key; corpus-validation metadata is
not relevance feedback.

Run `python scripts/evaluate_retrieval.py --validate-only` to validate all gold
labels against the corpus. It creates an `expected_passages_for_review.jsonl`
file with every expected passage and available metadata, plus
`manual_relevance_review_flags.jsonl` for suspicious records. These are human
review candidates only; the command never changes gold labels.

The stages report what the live pipeline actually returns:

- `dense`: routed dense-search ranking.
- `bm25`: routed BM25 ranking.
- `rrf`: fused candidates before filtering and reranking.
- `reranked`: cross-encoder ranking after web-noise filtering and concept
  disambiguation.
- `final`: CRAG/corrective retrieval followed by final context refinement and
  selection.

Use `--smoke` for one answerable query through the selected stages. Smoke mode
requires each stage to return chunk IDs and writes the same report artifacts;
it is not a full benchmark. Full ranking metrics are only research-ready when
the full labelled benchmark has completed against the configured live stores
and models. No metrics should be inferred from `queries.jsonl`, candidate
pooling, or a smoke run.
