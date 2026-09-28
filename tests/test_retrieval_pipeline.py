from types import SimpleNamespace

from retrieval.crag_evaluator import CRAGEvaluation, CRAGEvaluator
from retrieval.dense_retriever import DenseRetriever
from retrieval.domain_detector import AyurvedaDomainDetector
from retrieval.llm.qwen_openrouter import QwenOpenRouterProvider
from retrieval.query_expander import AyurvedaTerminologyProvider, QueryExpander, QwenExpansionProvider
from retrieval.query_processor import QueryProcessor
from retrieval.query_rewriter import QwenRewriteProvider, QueryRewriter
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
    rewrite_calls = []

    def rewrite_once(query, evaluation, attempt):
        rewrite_calls.append((query, evaluation.decision, attempt))
        return "refined"

    retriever = Retriever(
        DenseRetriever(FakeEmbeddingModel(), FakeQdrant()),
        SparseRetriever(FakeElasticsearch()),
        Reranker(model=FakeCrossEncoder()),
        CRAGEvaluator(correct_threshold=0.8, ambiguous_threshold=0.4),
        config=RetrievalConfig(candidate_k=2, final_k=2, ambiguous_additional_k=2, max_rewrite_attempts=1),
        query_rewriter=QueryRewriter(rewrite_once),
        domain_detector=AyurvedaDomainDetector(domain_terms=("weak",), ambiguous_word_count=0),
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
    assert rewrite_calls == [("weak query", "incorrect", 0)]


class CountingSearch:
    def __init__(self):
        self.calls = 0

    def search(self, *args, **kwargs):
        self.calls += 1
        return []


def test_out_of_scope_stops_before_dense_sparse_or_rewrite():
    dense = CountingSearch()
    sparse = CountingSearch()
    rewrite_calls = []
    retriever = Retriever(
        dense, sparse, Reranker(model=FakeCrossEncoder()), CRAGEvaluator(),
        query_rewriter=QueryRewriter(lambda *args: rewrite_calls.append(args) or "should not happen"),
    )

    response = retriever.retrieve("Who is the Prime Minister of India?")

    assert response.domain_decision == "OUT_OF_SCOPE"
    assert response.crag_decision is None
    assert response.results == []
    assert dense.calls == sparse.calls == 0
    assert rewrite_calls == []
    assert "focused on Ayurveda" in response.retrieval_metadata["message"]


def test_in_scope_query_is_allowed_to_retrieve():
    retriever = Retriever(
        DenseRetriever(FakeEmbeddingModel(), FakeQdrant()), SparseRetriever(FakeElasticsearch()),
        Reranker(model=FakeCrossEncoder()), CRAGEvaluator(correct_threshold=0.8, ambiguous_threshold=0.4),
        config=RetrievalConfig(candidate_k=2, final_k=2),
    )

    response = retriever.retrieve(
        "What is Ayurvedic treatment of fever in children?",
        dense_collection="qdrant-placeholder", sparse_index="es-placeholder",
    )

    assert response.domain_decision == "IN_SCOPE"
    assert response.retrieval_metadata["attempts"]


def test_expansion_preserves_original_deduplicates_and_respects_maximum():
    processed = QueryProcessor().process("Fever in children")
    terminology = AyurvedaTerminologyProvider({"fever": ["jvara"], "children": ["bala"]}, max_variants=2)
    expander = QueryExpander([lambda _: ["Fever in children", "fever in children"], terminology], max_variants=3)

    result = expander.expand_with_metadata(processed)

    assert result.variants[0] == "fever in children"
    assert len(result.variants) <= 3
    assert len({variant.casefold() for variant in result.variants}) == len(result.variants)
    assert any("jvara" in variant or "bala" in variant for variant in result.variants[1:])


def test_ambiguous_retrieval_expands_candidates_without_rewriting():
    rewrite_calls = []
    retriever = Retriever(
        DenseRetriever(FakeEmbeddingModel(), FakeQdrant()), SparseRetriever(FakeElasticsearch()),
        Reranker(model=FakeCrossEncoder()), CRAGEvaluator(correct_threshold=0.8, ambiguous_threshold=0.4),
        config=RetrievalConfig(candidate_k=2, final_k=2, ambiguous_additional_k=2, max_rewrite_attempts=1),
        query_rewriter=QueryRewriter(lambda *args: rewrite_calls.append(args) or "unused"),
    )

    response = retriever.retrieve("Ayurvedic fever treatment", dense_collection="qdrant-placeholder", sparse_index="es-placeholder")

    assert response.crag_decision == "correct"
    assert response.retrieval_metadata["ambiguous_expansion_used"] is True
    assert response.retrieval_metadata["rewrite_attempts"] == 0
    assert rewrite_calls == []


class FakeLLM:
    def __init__(self, response):
        self.response = response
        self.prompts = []

    def complete(self, prompt):
        self.prompts.append(prompt)
        return self.response


def test_qwen_expansion_and_rewrite_providers_use_parseable_mocked_output():
    expansion_llm = FakeLLM('["ayurvedic jvara treatment", "bala jvara chikitsa", "bala jvara chikitsa"]')
    expanded = QwenExpansionProvider(expansion_llm, terminology_context="fever -> jvara", max_variants=2).expand(
        QueryProcessor().process("fever treatment for children")
    )
    assert list(expanded) == ["ayurvedic jvara treatment", "bala jvara chikitsa"]
    assert "queries, not answers" in expansion_llm.prompts[0]

    rewrite_llm = FakeLLM('{"query": "Ayurvedic treatment and management of jvara in children"}')
    rewriter = QueryRewriter(QwenRewriteProvider(rewrite_llm))
    result = rewriter.rewrite(
        "Ayurvedic fever treatment for children",
        evaluation=CRAGEvaluation("incorrect", 0.1, "Results discuss symptoms, not treatment."),
        results=[SimpleNamespace(text="This passage only discusses fever symptoms.")],
    )
    assert result == "Ayurvedic treatment and management of jvara in children"
    assert "CRAG reason" in rewrite_llm.prompts[0]
    assert "fever symptoms" in rewrite_llm.prompts[0]


def test_qwen_api_absence_fails_gracefully(monkeypatch):
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    provider = QwenOpenRouterProvider()
    assert provider.complete("test") is None
    expanded = QwenExpansionProvider(provider).expand(QueryProcessor().process("ayurvedic fever"))
    assert list(expanded) == []
