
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
context. Groq calls use an injected provider and are never
required during imports or unit tests.

Key packages:

- `retrieval/ingestion/` — JSON loading, validation, optional rechunking, and indexing
- `retrieval/stores/` — Qdrant and Elasticsearch adapters
- `retrieval/query/` — processing, domain classification, expansion, and rewriting
- `retrieval/retrieval/` — dense/sparse adapters, RRF, reranking, CRAG, context refinement, and the pipeline
- `retrieval/evaluation/` — human-label dataset handling and HitRate, Recall, Precision, MRR, MAP, and nDCG

## Run the application

Copy `.env.example` to `.env`, then set `QDRANT_URL`, `QDRANT_API_KEY`, and
the Elasticsearch and Groq credentials on the server only. The example
file contains no usable credential. Set `GROQ_API_KEY` and optionally
`GROQ_MODEL` (default: `qwen/qwen3.8-27b`) in the server environment. Verify
model availability, account limits, and pricing in the current Groq catalogue;
this project does not make a claim that the requested model is free.

Start Elasticsearch with the command for your installed distribution (on
Windows, typically `bin\elasticsearch.bat` from the Elasticsearch directory),
then confirm its configured URL and certificate settings in `.env`. VedaRAG
uses the existing `veda_english`, `veda_sanskrit`, and `veda_other` indexes and
collections; these commands do not ingest, recreate, or modify them.

Install Python dependencies, start the API, and then start the existing
React/Tauri frontend:

```text
python -m pip install -r requirements.txt
python -m uvicorn backend.app:app --host 127.0.0.1 --port 8000
cd frontend
copy .env.example .env
pnpm install
pnpm dev
```

When the Vite browser client runs at `http://localhost:1420`, set
`CORS_ORIGINS=http://localhost:1420` in the server `.env`. The frontend reads
only `VITE_VEDARAG_API_URL` (default `http://127.0.0.1:8000`); database and
Groq credentials never reach the browser. `GET /health` reports only
configuration state and intentionally does not claim live database health
without a dependency check.

The terminal uses that exact same shared service:

```text
python scripts/chat.py --query "What is the role of Agni in digestion?"
python scripts/chat.py --verbose
```

`--verbose` reports normalized and final queries, expansion, bounded candidate
counts/ranks for dense, BM25, RRF, reranked, and final stages, CRAG-inspired
decisions, and corrective retries. Scores are raw retrieval, RRF, or reranker
scores—not confidence percentages. The final five chunks, answer, and mapped
citations are always displayed; if evidence is weak, the service abstains.

## Retrieval hygiene and CPU reranking

Before BGE reranking, VedaRAG applies a local conservative webpage-noise
filter to transient retrieval copies. It removes high-confidence menu, cookie,
footer, language-selector, link-only, and HTML-remnant lines while retaining
the original `chunk_id` and citation metadata. It never edits JSONL, Qdrant,
or Elasticsearch. Set `NOISE_FILTER_ENABLED=false` to disable it. Set
`NOISE_FILTER_DRY_RUN=true` to retain unmodified reranker input while reporting
what would have been cleaned in `--verbose`/the API trace. If filtering would
leave no candidates, the original capped RRF candidates are restored.

CPU settings are `RERANKER_MAX_CANDIDATES` (default 25),
`RERANKER_BATCH_SIZE` (16), `RERANKER_MAX_LENGTH` (512), and optional
`RERANKER_CPU_THREADS` (0 means leave PyTorch unchanged). The FlagEmbedding
model is loaded once per shared application service and scores pairs in batches;
no CUDA or CPU half precision is enabled on CPU. The trace reports bounded
stage timings so performance should be measured on the deployed environment
before changing these defaults.

To benchmark the locally cached reranker at 10, 15, and 25 candidates without
any LLM request, run `python scripts/benchmark_reranker.py`. It refuses to
download a missing model unless `--allow-model-download` is supplied.

The API contract is:

```text
POST /api/chat
{"query":"What is Agni?","top_k":5,"verbose":false}
```

It returns `query`, `answer`, `status`, `citations`, `retrieved_chunks`,
`trace`, and `error`. Valid statuses are `answered`, `abstained`,
`out_of_scope`, and `error`.

## Human-labelled retrieval evaluation

`data/evaluation/queries.jsonl` contains 50 stable, categorized draft queries,
including English, Romanized Sanskrit, broad, out-of-scope, and unanswerable
examples. The included topic keywords were checked against the local corpus,
but none is a ground-truth judgement. `gold.jsonl` remains a template until a
reviewer completes it.

Create a candidate pool (the command requires the already configured retrieval
services), label each candidate's `relevance_grade` with 0/1/2/3, set
`completion_status` to `complete`, then convert it to gold labels:

```text
python scripts/create_eval_template.py data/evaluation/queries.jsonl --output data/evaluation/review_pool.jsonl --csv-output data/evaluation/review_pool.csv --k 20
python scripts/create_eval_template.py data/evaluation/review_pool.jsonl --convert-reviewed --output data/evaluation/gold.jsonl
python scripts/evaluate_retrieval.py --gold data/evaluation/gold.jsonl --stage all --candidate-k 50 --final-k 5
```

Candidate pools deduplicate only by `chunk_id` and retain independent rank and
score fields for dense, BM25, RRF, reranked, and final retrieval. The evaluator
creates timestamped per-stage JSON and CSV reports under
`data/evaluation/reports/`, reporting HitRate, Recall, Precision, MRR, MAP,
and nDCG at several cutoffs. Review every pooled candidate before marking a row
`complete`: `0` is irrelevant, `1` background, `2` relevant, and `3` strong
direct evidence. Blank or invalid grades prevent conversion of a completed row.
The evaluation also writes separate `behavior.json` (out-of-scope/abstention)
and `answer_grounding.json` reports. The latter reports only explicit human
reviews containing both `reference_answer` and boolean `answer_grounded`.
Incomplete labels and out-of-scope/unanswerable queries are explicitly skipped
from ranking metrics; a partial report is not a full-corpus recall or
RAG-accuracy claim.

## Validation

```text
python -m pytest -q --basetemp="$PWD\pytest_tmp" -p no:cacheprovider
python -m compileall retrieval backend scripts tests
```

Unit tests use injected stores and LLMs, so they do not contact Qdrant,
Elasticsearch, or Groq or download BGE models. The known operational
limitations are that live service availability and retrieval quality still
depend on local Elasticsearch, Qdrant credentials, the configured Groq
provider, and completed human relevance labels.

