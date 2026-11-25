"""Measure local BGE reranker initialization and batched CPU scoring.

This script never makes an LLM/provider request.  It refuses a missing local
FlagEmbedding model cache unless ``--allow-model-download`` is explicitly set.
"""
from __future__ import annotations

import argparse
from pathlib import Path
import sys
from time import perf_counter

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from retrieval.config import Settings
from retrieval.retrieval.reranker import BGEReranker
from retrieval.schemas import RetrievalResult


def _cached_model_exists(model: str) -> bool:
    # Hugging Face model names conventionally map to this cache directory.
    cache_name = "models--" + model.replace("/", "--")
    return (Path.home() / ".cache" / "huggingface" / "hub" / cache_name).exists()


def main() -> int:
    parser = argparse.ArgumentParser(description="Benchmark local, batched BGE reranking.")
    parser.add_argument("--query", default="What is Agni in Ayurveda?")
    parser.add_argument("--counts", type=int, nargs="+", default=[10, 20, 30])
    parser.add_argument("--batch-sizes", type=int, nargs="+", default=[4, 8, 16])
    parser.add_argument("--max-lengths", type=int, nargs="+", default=[256, 512])
    parser.add_argument("--warmup-runs", type=int, default=1)
    parser.add_argument("--runs", type=int, default=3, help="Measured warm runs per candidate count.")
    parser.add_argument("--allow-model-download", action="store_true", help="Allow FlagEmbedding to download a model that is not already cached.")
    args = parser.parse_args()
    settings = Settings()
    if not args.allow_model_download and not _cached_model_exists(settings.reranker_model):
        print(f"Model is not cached locally: {settings.reranker_model}. Refusing to download it; rerun with --allow-model-download if intended.", file=sys.stderr)
        return 2
    print("Latency-only benchmark: synthetic passages do not measure relevance or justify quality claims.")
    loader = BGEReranker(settings.reranker_model, settings.reranker_device, settings.reranker_batch_size, max_length=settings.reranker_max_length, cpu_threads=settings.reranker_cpu_threads)
    initialized = perf_counter()
    try:
        loaded_model = loader.model
    except (ImportError, OSError) as error:
        print(f"Cannot benchmark: {error}", file=sys.stderr)
        return 2
    initialization_ms = (perf_counter() - initialized) * 1000
    print(f"model_initialization_ms={initialization_ms:.2f}; device={loader.resolved_device}")
    for batch_size in args.batch_sizes:
        if batch_size < 1:
            continue
        for max_length in args.max_lengths:
            reranker = BGEReranker(settings.reranker_model, settings.reranker_device, batch_size, model=loaded_model, max_length=max_length, cpu_threads=settings.reranker_cpu_threads)
            for count in args.counts:
                if count < 1:
                    continue
                candidates = [RetrievalResult(f"benchmark-{index}", "benchmark", "Agni is discussed as a transformative Ayurvedic principle. " * 12, 0.0, {}) for index in range(count)]
                started = perf_counter(); ranked = reranker.rerank(args.query, candidates, count); first_ms = (perf_counter() - started) * 1000
                for _ in range(max(0, args.warmup_runs)):
                    reranker.rerank(args.query, candidates, count)
                warm_runs = []
                for _ in range(max(1, args.runs)):
                    started = perf_counter(); reranker.rerank(args.query, candidates, count); warm_runs.append((perf_counter() - started) * 1000)
                print(f"candidates={count}; batch_size={batch_size}; max_length={max_length}; device={reranker.resolved_device}; returned={len(ranked)}; first_score_ms={first_ms:.2f}; warm_runs_ms={[round(value, 2) for value in warm_runs]}; warm_mean_ms={sum(warm_runs) / len(warm_runs):.2f}; compute_score_ms={reranker.last_compute_score_ms:.2f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
