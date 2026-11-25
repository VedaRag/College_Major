"""Environment-backed configuration for the VedaRAG retrieval system."""
from __future__ import annotations

from dataclasses import dataclass
import os
from pathlib import Path

from dotenv import load_dotenv


_PROJECT_ROOT = Path(__file__).resolve().parents[1]


def load_environment(dotenv_path: str | Path | None = None) -> bool:
    """Load the project .env once before Settings reads environment values."""
    return load_dotenv(dotenv_path=dotenv_path or _PROJECT_ROOT / ".env", override=False)


load_environment()


# Convert an environment value to a boolean.
def _bool(name: str, default: bool = False) -> bool:
    return os.getenv(name, str(default)).strip().casefold() in {"1", "true", "yes", "on"}


# Read a non-negative integer environment value.
def _int(name: str, default: int) -> int:
    try:
        return int(os.getenv(name, str(default)))
    except ValueError:
        return default


# Read a floating point environment value.
def _float(name: str, default: float) -> float:
    try:
        return float(os.getenv(name, str(default)))
    except ValueError:
        return default


# Read a comma-separated list without retaining blank values.
def _csv(name: str) -> tuple[str, ...]:
    return tuple(value.strip() for value in os.getenv(name, "").split(",") if value.strip())


@dataclass(frozen=True)
class Settings:
    data_dir: str = os.getenv("DATA_DIR", "data/final_data")
    qdrant_url: str = os.getenv("QDRANT_URL", "")
    qdrant_api_key: str | None = os.getenv("QDRANT_API_KEY") or None
    elasticsearch_url: str = os.getenv("ELASTICSEARCH_URL", "http://localhost:9200")
    elasticsearch_username: str | None = os.getenv("ELASTICSEARCH_USERNAME") or None
    elasticsearch_password: str | None = os.getenv("ELASTICSEARCH_PASSWORD") or None
    elasticsearch_ca_cert: str | None = os.getenv("ELASTICSEARCH_CA_CERT") or None
    qdrant_collection_english: str = os.getenv("QDRANT_COLLECTION_ENGLISH", "veda_english")
    qdrant_collection_sanskrit: str = os.getenv("QDRANT_COLLECTION_SANSKRIT", "veda_sanskrit")
    qdrant_collection_other: str = os.getenv("QDRANT_COLLECTION_OTHER", "veda_other")
    elasticsearch_index_english: str = os.getenv("ELASTICSEARCH_INDEX_ENGLISH", "veda_english")
    elasticsearch_index_sanskrit: str = os.getenv("ELASTICSEARCH_INDEX_SANSKRIT", "veda_sanskrit")
    elasticsearch_index_other: str = os.getenv("ELASTICSEARCH_INDEX_OTHER", "veda_other")
    embedding_model: str = os.getenv("EMBEDDING_MODEL", "BAAI/bge-m3")
    reranker_model: str = os.getenv("RERANKER_MODEL", "BAAI/bge-reranker-v2-m3")
    embedding_device: str = os.getenv("EMBEDDING_DEVICE", "auto")
    embedding_batch_size: int = _int("EMBEDDING_BATCH_SIZE", 32)
    reranker_device: str = os.getenv("RERANKER_DEVICE", "auto")
    reranker_batch_size: int = _int("RERANKER_BATCH_SIZE", 16)
    reranker_max_candidates: int = _int("RERANKER_MAX_CANDIDATES", 20)
    reranker_max_length: int = _int("RERANKER_MAX_LENGTH", 512)
    reranker_cpu_threads: int = _int("RERANKER_CPU_THREADS", 0)
    groq_api_key: str | None = os.getenv("GROQ_API_KEY") or None
    groq_model: str = os.getenv("GROQ_MODEL", "qwen/qwen3.8-27b")
    llm_temperature: float = _float("LLM_TEMPERATURE", 0.0)
    llm_max_tokens: int = _int("LLM_MAX_TOKENS", 512)
    candidate_k: int = _int("CANDIDATE_K", 35)
    final_k: int = _int("FINAL_K", 10)
    rrf_k: int = _int("RRF_K", 60)
    max_rewrite_attempts: int = _int("MAX_REWRITE_ATTEMPTS", 1)
    ambiguous_additional_k: int = _int("AMBIGUOUS_ADDITIONAL_K", 20)
    max_query_variants: int = _int("MAX_QUERY_VARIANTS", 3)
    auto_rechunk: bool = _bool("AUTO_RECHUNK")
    deduplicate: bool = _bool("DEDUPLICATE")
    chunk_max_tokens: int = _int("CHUNK_MAX_TOKENS", 6000)
    chunk_overlap_tokens: int = _int("CHUNK_OVERLAP_TOKENS", 300)
    crag_correct_threshold: float = _float("CRAG_CORRECT_THRESHOLD", 0.65)
    crag_ambiguous_threshold: float = _float("CRAG_AMBIGUOUS_THRESHOLD", 0.35)
    max_context_chunks: int = _int("MAX_CONTEXT_CHUNKS", 10)
    noise_filter_enabled: bool = _bool("NOISE_FILTER_ENABLED", True)
    noise_filter_dry_run: bool = _bool("NOISE_FILTER_DRY_RUN", False)
    noise_filter_preview_limit: int = _int("NOISE_FILTER_PREVIEW_LIMIT", 3)
    retrieval_max_workers: int = _int("RETRIEVAL_MAX_WORKERS", 8)
    fast_query_expansion: bool = _bool("FAST_QUERY_EXPANSION", True)
    api_host: str = os.getenv("API_HOST", "127.0.0.1")
    api_port: int = _int("API_PORT", 8000)
    cors_origins: tuple[str, ...] = _csv("CORS_ORIGINS")

    # Select matching logical indices for a document language.
    def collections_for(self, language: str | None) -> tuple[str, str]:
        language = (language or "").casefold()
        if language == "english":
            return self.qdrant_collection_english, self.elasticsearch_index_english
        if language in {"sanskrit", "sa"}:
            return self.qdrant_collection_sanskrit, self.elasticsearch_index_sanskrit
        return self.qdrant_collection_other, self.elasticsearch_index_other
