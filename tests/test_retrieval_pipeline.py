from types import SimpleNamespace

from retrieval.crag_evaluator import CRAGEvaluator
from retrieval.dense_retriever import DenseRetriever
from retrieval.query_rewriter import QueryRewriter
from retrieval.reranker import Reranker
from retrieval.retriever import RetrievalConfig, Retriever
from retrieval.sparse_retriever import SparseRetriever


def _payload(chunk_id, text):
    return {
        "document_id": "veda-1", "chunk_id": chunk_id, "pdf_name": "veda.pdf",
        "title": "Veda", "author": "Unknown", "page_number": 1, "chunk_index": 0,
        "chapter": None, "section": None, "language": "sanskrit",
        "script": "latin_transliteration", "extraction_method": "ocr",
        "ocr_confidence": 87.2, "text": text, "ingestion_trace": "kept",
    }


class FakeEmbeddingModel:
    def encode(self, query):
        return [float(len(query))]


class FakeQdrant:
    def search(self, *, collection_name, query_vector, limit):
        if query_vector == [10.0]:
            return [SimpleNamespace(payload=_payload("low", "low relevance"), score=0.1)]
        points = [SimpleNamespace(payload=_payload("medium", "medium relevance"), score=0.5)]
        if limit >= 4:
            points.append(SimpleNamespace(payload=_payload("high", "high relevance"), score=0.9))
        return points


class FakeElasticsearch:
    def search(self, *, index, body):
        query = body["query"]["match"]["text"]
        if query == "weak query":
            return {"hits": {"hits": [{"_source": _payload("low", "low relevance"), "_score": 0.1}]}}
        return {"hits": {"hits": [{"_source": _payload("medium", "medium relevance"), "_score": 0.5}]}}


class FakeCrossEncoder:
    def predict(self, pairs):
        return [
            {"low relevance": 0.1, "medium relevance": 0.5, "high relevance": 0.9}[text]
            for _, text in pairs
        ]


def test_mocked_hybrid_pipeline_rewrites_then_broadens_ambiguous_results():
    retriever = Retriever(
        DenseRetriever(FakeEmbeddingModel(), FakeQdrant()),
        SparseRetriever(FakeElasticsearch()),
        Reranker(model=FakeCrossEncoder()),
        CRAGEvaluator(correct_threshold=0.8, ambiguous_threshold=0.4),
        config=RetrievalConfig(candidate_k=2, final_k=2, ambiguous_additional_k=2, max_rewrite_attempts=1),
        query_rewriter=QueryRewriter(lambda query, evaluation, attempt: "refined"),
    )

    response = retriever.retrieve("Weak query", dense_collection="qdrant-placeholder", sparse_index="es-placeholder")

    assert response.final_query == "refined"
    assert response.crag_decision == "correct"
    assert [result.chunk_id for result in response.results] == ["high", "medium"]
    assert response.results[0].metadata.language == "sanskrit"
    assert response.results[0].metadata.script == "latin_transliteration"
    assert response.results[0].metadata.extra["ingestion_trace"] == "kept"
    assert response.retrieval_metadata["rewrite_attempts"] == 1
    assert response.retrieval_metadata["ambiguous_expansion_used"] is True
