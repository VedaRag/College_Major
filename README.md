
# VedaRAG

VedaRAG indexes validated Ayurveda corpus chunks into Qdrant for dense BGE-M3
search and Elasticsearch for BM25 search. The canonical Python implementation
lives entirely under `retrieval/`; dependencies are assembled only in
`retrieval.dependencies`.

## Architecture

Ingestion reads `data/final_data/**/*.json`, validates each chunk, optionally
re-chunks oversized text, then sends the same `chunk_id`, text, and metadata to
both stores. BGE-M3 vectors are written only to Qdrant; Elasticsearch receives
only text and metadata for BM25.

Retrieval normalizes a query, classifies its domain, expands it, performs dense
and sparse retrieval, fuses rankings with RRF, reranks with
`BAAI/bge-reranker-v2-m3`, evaluates candidates with CRAG, retries with a
broadened candidate set or one corrective rewrite, and finally refines the
context. Qwen calls use OpenRouter through an injected provider and are never
required during imports or unit tests.

Key packages:

- `retrieval/ingestion/` — JSON loading, validation, optional rechunking, and indexing
- `retrieval/stores/` — Qdrant and Elasticsearch adapters
- `retrieval/query/` — processing, domain classification, expansion, and rewriting
- `retrieval/retrieval/` — dense/sparse adapters, RRF, reranking, CRAG, context refinement, and the pipeline
- `retrieval/evaluation/` — human-label dataset handling and HitRate, Recall, Precision, MRR, MAP, and nDCG

## Configuration and commands

Copy `.env.example` to `.env` and provide service credentials as appropriate.
Use `python scripts/ingest.py --dry-run` to validate the dataset without
creating clients, downloading models, calling an LLM, or indexing documents.
Run `python scripts/ingest.py` only when ready to populate both stores.

Evaluation requires human-authored `relevant_chunk_ids` in JSONL; it does not
invent gold labels:

```text
python scripts/evaluate_retrieval.py --gold data/evaluation/gold.jsonl
python -m pytest -q
python -m compileall retrieval scripts tests
```

