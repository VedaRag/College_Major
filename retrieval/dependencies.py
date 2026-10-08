"""Composition helpers that construct external clients only on request."""
from __future__ import annotations

from retrieval.config import Settings
from retrieval.embeddings.bge_m3 import BGEM3Embeddings
from retrieval.stores.elastic_store import ElasticsearchStore
from retrieval.stores.qdrant_store import QdrantStore


# Build all production dependencies at the application boundary.
def build_stores(settings: Settings) -> tuple[BGEM3Embeddings, QdrantStore, ElasticsearchStore]:
    if not settings.qdrant_url:
        raise ValueError("QDRANT_URL must be configured for the Qdrant service.")
    from elasticsearch import Elasticsearch
    from qdrant_client import QdrantClient
    embedding = BGEM3Embeddings(settings.embedding_model, settings.embedding_device, settings.embedding_batch_size)
    qdrant = QdrantStore(QdrantClient(url=settings.qdrant_url, api_key=settings.qdrant_api_key))
    auth = (settings.elasticsearch_username, settings.elasticsearch_password) if settings.elasticsearch_username else None
    elastic = ElasticsearchStore(Elasticsearch(settings.elasticsearch_url, basic_auth=auth))
    return embedding, qdrant, elastic


# Build a fully wired production retriever at the application boundary.
def build_retriever(settings: Settings):
    from retrieval.llm.qwen_openrouter import QwenOpenRouterProvider
    from retrieval.query.domain_classifier import DomainClassifier
    from retrieval.query.expander import AyurvedaTerminologyProvider, OriginalQueryProvider, QwenExpansionProvider, QueryExpander
    from retrieval.query.processor import QueryProcessor
    from retrieval.query.rewriter import QueryRewriter
    from retrieval.retrieval.context_refiner import ContextRefiner
    from retrieval.retrieval.crag import CRAGEvaluator
    from retrieval.retrieval.dense import DenseRetriever
    from retrieval.retrieval.pipeline import Retriever
    from retrieval.retrieval.reranker import BGEReranker
    from retrieval.retrieval.sparse import SparseRetriever
    embedding, vector, sparse = build_stores(settings)
    llm = QwenOpenRouterProvider(api_key=settings.openrouter_api_key, base_url=settings.openrouter_base_url, model=settings.llm_model, temperature=settings.llm_temperature, max_tokens=settings.llm_max_tokens)
    expander = QueryExpander([OriginalQueryProvider(), AyurvedaTerminologyProvider(), QwenExpansionProvider(llm)], settings.max_query_variants)
    return Retriever(DenseRetriever(embedding, vector), SparseRetriever(sparse), BGEReranker(settings.reranker_model, settings.reranker_device, settings.reranker_batch_size), CRAGEvaluator(settings.crag_correct_threshold, settings.crag_ambiguous_threshold), QueryProcessor(), expander, QueryRewriter(llm), DomainClassifier(llm), ContextRefiner(), settings)
