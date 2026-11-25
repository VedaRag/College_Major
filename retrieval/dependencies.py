"""Composition helpers that construct external clients only on request."""
from __future__ import annotations

from retrieval.config import Settings
from retrieval.embeddings.bge_m3 import BGEM3Embeddings
from retrieval.stores.elastic_store import ElasticsearchStore
from retrieval.stores.qdrant_store import QdrantStore


# Build the one configured Groq provider shared by query and answer stages.
def build_llm(settings: Settings):
    from retrieval.llm.groq import GroqProvider
    return GroqProvider(api_key=settings.groq_api_key, model=settings.groq_model, temperature=settings.llm_temperature, max_tokens=settings.llm_max_tokens)


# Build all production dependencies at the application boundary.
def build_stores(settings: Settings, target: str = "both") -> tuple[BGEM3Embeddings | None, QdrantStore | None, ElasticsearchStore | None]:
    if target not in {"both", "qdrant", "elastic"}:
        raise ValueError(f"Unsupported ingestion target: {target!r}")
    embedding = qdrant = elastic = None
    if target in {"both", "qdrant"}:
        if not settings.qdrant_url:
            raise ValueError("QDRANT_URL must be configured for the Qdrant service.")
        from qdrant_client import QdrantClient
        embedding = BGEM3Embeddings(settings.embedding_model, settings.embedding_device, settings.embedding_batch_size)
        qdrant = QdrantStore(QdrantClient(url=settings.qdrant_url, api_key=settings.qdrant_api_key))
    if target in {"both", "elastic"}:
        from elasticsearch import Elasticsearch
        auth = (settings.elasticsearch_username, settings.elasticsearch_password) if settings.elasticsearch_username else None
        elasticsearch_options = {"basic_auth": auth}
        if settings.elasticsearch_ca_cert:
            elasticsearch_options["ca_certs"] = settings.elasticsearch_ca_cert
        elastic = ElasticsearchStore(Elasticsearch(settings.elasticsearch_url, **elasticsearch_options))
    return embedding, qdrant, elastic


# Build a fully wired production retriever at the application boundary.
def build_retriever(settings: Settings, llm=None):
    from retrieval.query.domain_classifier import DomainClassifier
    from retrieval.query.expander import AyurvedaTerminologyProvider, LLMExpansionProvider, OriginalQueryProvider, QueryExpander
    from retrieval.query.processor import QueryProcessor
    from retrieval.query.rewriter import QueryRewriter
    from retrieval.retrieval.context_refiner import ContextRefiner
    from retrieval.retrieval.crag import CRAGEvaluator
    from retrieval.retrieval.dense import DenseRetriever
    from retrieval.retrieval.noise_filter import WebNoiseFilter
    from retrieval.retrieval.pipeline import Retriever
    from retrieval.retrieval.reranker import BGEReranker
    from retrieval.retrieval.sparse import SparseRetriever
    embedding, vector, sparse = build_stores(settings)
    llm = llm or build_llm(settings)
    expander = QueryExpander(
        [OriginalQueryProvider(), AyurvedaTerminologyProvider(), LLMExpansionProvider(llm)],
        settings.max_query_variants,
        skip_llm_when_covered=getattr(settings, "fast_query_expansion", True),
    )
    reranker = BGEReranker(settings.reranker_model, settings.reranker_device, settings.reranker_batch_size, max_length=settings.reranker_max_length, cpu_threads=settings.reranker_cpu_threads)
    noise_filter = WebNoiseFilter(enabled=settings.noise_filter_enabled, dry_run=settings.noise_filter_dry_run)
    return Retriever(DenseRetriever(embedding, vector), SparseRetriever(sparse), reranker, CRAGEvaluator(settings.crag_correct_threshold, settings.crag_ambiguous_threshold), QueryProcessor(), expander, QueryRewriter(llm), DomainClassifier(llm), ContextRefiner(), settings, noise_filter=noise_filter)


# Build the application-facing service without constructing it during imports.
def build_application(settings: Settings | None = None):
    from retrieval.application import RAGApplicationService
    from retrieval.generation.answer_generator import AnswerGenerator
    settings = settings or Settings()
    llm = build_llm(settings)
    return RAGApplicationService(build_retriever(settings, llm), AnswerGenerator(llm), settings)
