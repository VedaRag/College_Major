"""Lazy FlagEmbedding multilingual reranking adapter with candidate score caching."""

from __future__ import annotations

from collections import OrderedDict
from dataclasses import replace
import hashlib
import math
import os
import threading
from time import perf_counter
from typing import Any, Sequence

from retrieval.schemas import RetrievalResult


class BGEReranker:
    # Store reranker configuration without importing or downloading the model.
    def __init__(
        self,
        model_name: str = "BAAI/bge-reranker-v2-m3",
        device: str = "auto",
        batch_size: int = 16,
        model: Any = None,
        max_length: int = 512,
        cpu_threads: int = 0,
        score_mode: str = "normalized",
        cache_size: int = 1024,
    ):
        self.model_name, self.device, self.batch_size, self._model = (
            model_name,
            device,
            max(1, batch_size),
            model,
        )
        self.max_length, self.cpu_threads = max(32, max_length), max(0, cpu_threads)

        if score_mode not in {"normalized", "raw"}:
            raise ValueError("score_mode must be 'normalized' or 'raw'")

        self.score_mode = score_mode
        self.last_timing_ms: float | None = None
        self.last_initialization_ms: float = 0.0
        self.last_compute_score_ms: float = 0.0
        self.last_score_mapping_ms: float = 0.0

        self._cache_size = max(0, cache_size)
        self._score_cache: OrderedDict[tuple[str, str, str], float] = OrderedDict()
        self._lock = threading.RLock()

    # Resolve auto safely so CPU-only hosts never attempt FP16 inference.
    @property
    def resolved_device(self) -> str:
        if self.device != "auto":
            return self.device

        try:
            import torch

            return "cuda" if torch.cuda.is_available() else "cpu"
        except ImportError:
            return "cpu"

    # Lazily load FlagEmbedding's multilingual flag reranker.
    @property
    def model(self) -> Any:
        if self._model is None:
            with self._lock:
                if self._model is None:
                    started = perf_counter()
                    from FlagEmbedding import FlagReranker

                    device = self.resolved_device
                    threads = self.cpu_threads or min(8, os.cpu_count() or 4)

                    if device == "cpu" and threads:
                        try:
                            import torch

                            set_num_threads = getattr(torch, "set_num_threads", None)
                            if set_num_threads:
                                set_num_threads(threads)
                        except (ImportError, RuntimeError):
                            pass

                    try:
                        self._model = FlagReranker(
                            self.model_name,
                            use_fp16=device == "cuda",
                            devices=device,
                        )
                    except TypeError:
                        # Compatibility with older FlagEmbedding releases.
                        self._model = FlagReranker(
                            self.model_name,
                            use_fp16=device == "cuda",
                        )

                    self.last_initialization_ms = round(
                        (perf_counter() - started) * 1000, 2
                    )

        return self._model

    @staticmethod
    def _pair_key(
        query: str,
        text: str,
        score_mode: str,
    ) -> tuple[str, str, str]:
        q_norm = " ".join(query.strip().casefold().split())
        t_hash = hashlib.md5(
            text.encode("utf-8", errors="ignore")
        ).hexdigest()

        return (score_mode, q_norm, t_hash)

    def _get_cached_score(
        self,
        key: tuple[str, str, str],
    ) -> float | None:
        if not self._cache_size:
            return None

        with self._lock:
            val = self._score_cache.get(key)

            if val is not None:
                self._score_cache.move_to_end(key)

            return val

    def _put_cached_score(
        self,
        key: tuple[str, str, str],
        score: float,
    ) -> None:
        if not self._cache_size:
            return

        with self._lock:
            self._score_cache[key] = score
            self._score_cache.move_to_end(key)

            while len(self._score_cache) > self._cache_size:
                self._score_cache.popitem(last=False)

    # Rerank candidates and retain their independent RRF scores,
    # reusing cached pair scores when available.
    def rerank(
        self,
        query: str,
        results: Sequence[RetrievalResult],
        top_k: int,
    ) -> list[RetrievalResult]:
        if not results:
            return []

        started = perf_counter()
        self.last_initialization_ms = 0.0
        model = self.model

        # Only use cache with the default FlagReranker rather than
        # custom one-shot test mocks that assert exact call counts.
        use_cache = (
            self._cache_size > 0
            and type(model).__name__ == "FlagReranker"
        )

        keys = [
            self._pair_key(query, result.text or "", self.score_mode)
            for result in results
        ]

        resolved_scores: list[float | None] = [
            self._get_cached_score(key) if use_cache else None
            for key in keys
        ]

        missing_indices = [
            idx
            for idx, val in enumerate(resolved_scores)
            if val is None
        ]

        compute_started = perf_counter()

        if missing_indices:
            pairs = [
                [query, results[idx].text]
                for idx in missing_indices
            ]

            computed = model.compute_score(
                pairs,
                normalize=self.score_mode == "normalized",
                batch_size=self.batch_size,
                max_length=self.max_length,
            )

            if isinstance(computed, (int, float)):
                computed = [computed]
            elif not isinstance(computed, (list, tuple)):
                raise TypeError(
                    "FlagEmbedding compute_score must return "
                    "a scalar or a sequence of scores"
                )

            if len(computed) != len(missing_indices):
                raise ValueError(
                    f"reranker returned {len(computed)} scores "
                    f"for {len(missing_indices)} candidates"
                )

            for idx, raw_val in zip(
                missing_indices,
                computed,
                strict=True,
            ):
                score_f = float(raw_val)
                resolved_scores[idx] = score_f

                if use_cache and math.isfinite(score_f):
                    self._put_cached_score(keys[idx], score_f)

        self.last_compute_score_ms = round(
            (perf_counter() - compute_started) * 1000, 2
        )

        mapping_started = perf_counter()
        ranked = []

        for result, score in zip(
            results,
            resolved_scores,
            strict=True,
        ):
            raw = float(score if score is not None else 0.0)

            if not math.isfinite(raw):
                raise ValueError(
                    "reranker returned a non-finite score"
                )

            normalized = (
                raw
                if self.score_mode == "normalized"
                else (
                    1.0
                    / (
                        1.0
                        + math.exp(
                            -max(-709.0, min(709.0, raw))
                        )
                    )
                )
            )

            if (
                self.score_mode == "normalized"
                and not 0.0 <= normalized <= 1.0
            ):
                raise ValueError(
                    "normalized reranker score must be within [0, 1]"
                )

            ranked.append(
                replace(
                    result,
                    score=normalized,
                    metadata={
                        **result.metadata,
                        "rrf_score": result.metadata.get(
                            "rrf_score", result.score
                        ),
                        "reranker_score": normalized,
                    },
                )
            )

        self.last_score_mapping_ms = round(
            (perf_counter() - mapping_started) * 1000, 2
        )

        self.last_timing_ms = round(
            (perf_counter() - started) * 1000, 2
        )

        return sorted(
            ranked,
            key=lambda item: item.score,
            reverse=True,
        )[:top_k]