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


@dataclass(frozen=True)
class Settings:
    data_dir: str = os.getenv("DATA_DIR", "data/final_data")
    qdrant_url: str = os.getenv("QDRANT_URL", "")
    qdrant_api_key: str | None = os.getenv("QDRANT_API_KEY") or None
    elasticsearch_url: str = os.getenv("ELASTICSEARCH_URL", "http://localhost:9200")
    elasticsearch_username: str | None = os.getenv("ELASTICSEARCH_USERNAME") or None
    elasticsearch_password: str | None = os.getenv("ELASTICSEARCH_PASSWORD") or None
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
    openrouter_api_key: str | None = os.getenv("OPENROUTER_API_KEY") or None
    openrouter_base_url: str = os.getenv("OPENROUTER_BASE_URL", "https://openrouter.ai/api/v1")
    llm_model: str = os.getenv("LLM_MODEL", "qwen/qwen3.8-27b:free")
    llm_temperature: float = _float("LLM_TEMPERATURE", 0.0)
    llm_max_tokens: int = _int("LLM_MAX_TOKENS", 512)
    candidate_k: int = _int("CANDIDATE_K", 50)
    final_k: int = _int("FINAL_K", 10)
    rrf_k: int = _int("RRF_K", 60)
    max_rewrite_attempts: int = _int("MAX_REWRITE_ATTEMPTS", 1)
    ambiguous_additional_k: int = _int("AMBIGUOUS_ADDITIONAL_K", 25)
    max_query_variants: int = _int("MAX_QUERY_VARIANTS", 3)
    auto_rechunk: bool = _bool("AUTO_RECHUNK")
    deduplicate: bool = _bool("DEDUPLICATE")
    chunk_max_tokens: int = _int("CHUNK_MAX_TOKENS", 6000)
    chunk_overlap_tokens: int = _int("CHUNK_OVERLAP_TOKENS", 300)
    crag_correct_threshold: float = _float("CRAG_CORRECT_THRESHOLD", 0.80)
    crag_ambiguous_threshold: float = _float("CRAG_AMBIGUOUS_THRESHOLD", 0.40)

    # Select matching logical indices for a document language.
    def collections_for(self, language: str | None) -> tuple[str, str]:
        language = (language or "").casefold()
        if language == "english":
            return self.qdrant_collection_english, self.elasticsearch_index_english
        if language in {"sanskrit", "sa"}:
            return self.qdrant_collection_sanskrit, self.elasticsearch_index_sanskrit
        return self.qdrant_collection_other, self.elasticsearch_index_other
