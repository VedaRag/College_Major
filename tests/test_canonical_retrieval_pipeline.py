from dataclasses import dataclass, replace

from retrieval.config import Settings
from retrieval.retrieval.context_refiner import ContextRefiner
from retrieval.retrieval.crag import CRAGEvaluator
from retrieval.retrieval.pipeline import Retriever
from retrieval.schemas import CRAGEvaluation, DomainEvaluation, RetrievalResult


class Processor:
    # Normalize mocked pipeline queries without transformation.
    def process(self, query): return query


class Classifier:
    # Keep the integration scenario inside the corpus domain.
    def classify(self, query): return DomainEvaluation("in_scope", "test")


class Expander:
    # Preserve one query variant for deterministic fake retrieval.
    def expand(self, query): return [query]


class Dense:
    # Return stronger evidence only after broadening a rewritten query.
    def search(self, query, collection, limit):
        text = "low weak" if query == "weak" else "high weak" if limit >= 3 else "medium weak"
        evidence = f"{text} refined" if query == "refined" else text
        return [RetrievalResult(text, "doc", evidence, 0.0, {})]


class Sparse:
    # Return no duplicate sparse evidence in this focused integration test.
    def search(self, query, index, limit): return []


class Reranker:
    # Attach normalized reranker scores to fake results.
    def rerank(self, query, results, top_k):
        scores = {"low weak": .1, "medium weak": .5, "high weak": .9}
        return [replace(result, score=scores.get(result.chunk_id, .9), metadata={**result.metadata, "reranker_score": scores.get(result.chunk_id, .9)}) for result in results]


class Rewriter:
    # Rewrite only the weak initial query.
    def rewrite(self, query, evaluation, results, attempt): return "refined" if query == "weak" else None


# Exercise incorrect rewrite, ambiguous broadening, and successful final retrieval.
def test_mocked_end_to_end_recovery_sequence():
    settings = Settings(candidate_k=2, ambiguous_additional_k=1, final_k=2, max_rewrite_attempts=1)
    retriever = Retriever(Dense(), Sparse(), Reranker(), CRAGEvaluator(.8, .4), Processor(), Expander(), Rewriter(), Classifier(), ContextRefiner(), settings)
    response = retriever.retrieve("weak")
    assert response.final_query == "refined"
    assert response.crag_evaluation.decision == "correct"
    assert response.retrieval_metadata["rewrite_attempts"] == 1
    assert response.retrieval_metadata["candidate_broadened"] is True
    assert [result.chunk_id for result in response.results] == ["high weak", "medium weak"]


def test_dense_query_embedding_is_reused_across_targets_and_trace_uses_non_overlapping_timing_leaves():
    class VectorDense:
        def __init__(self): self.embeds = []; self.searches = []
        def embed_query(self, query): self.embeds.append(query); return [1.0]
        def search_vector(self, collection, vector, limit):
            self.searches.append((collection, vector, limit))
            return [RetrievalResult(collection, "doc", "Agni is digestive fire.", .5, {})]

    class CorrectCRAG:
        def evaluate(self, query, results): return CRAGEvaluation("correct", .9, "test")

    dense = VectorDense()
    retriever = Retriever(dense, Sparse(), Reranker(), CorrectCRAG(), Processor(), Expander(), Rewriter(), Classifier(), ContextRefiner(), Settings(final_k=3))
    response = retriever.retrieve("What is Agni?", stage="final")
    timings = response.retrieval_metadata["timings_ms"]
    assert dense.embeds == ["What is Agni?"]
    assert len(dense.searches) == 3
    assert "dense_query_embedding" in timings
    assert "dense_vector_search" in timings
    assert timings["total_retrieval"] >= timings["orchestration_unattributed"]
    assert response.retrieval_metadata["timing_groups"]["reranker_inference"] == "compatibility alias for reranker_total; do not sum both"


def test_empty_results_abstain_after_a_bounded_number_of_rewrite_attempts():
    class EmptyDense:
        def search(self, query, collection, limit): return []

    class EmptySparse:
        def search(self, query, index, limit): return []

    class IncorrectCRAG:
        def __init__(self): self.calls = 0
        def evaluate(self, query, results):
            self.calls += 1
            return CRAGEvaluation("incorrect", 0.0, "No evidence")

    class CountingRewriter:
        def __init__(self): self.calls = 0
        def rewrite(self, query, evaluation, results, attempt):
            self.calls += 1
            return f"retry {self.calls}"

    crag, rewriter = IncorrectCRAG(), CountingRewriter()
    settings = Settings(candidate_k=2, final_k=2, max_rewrite_attempts=1)
    retriever = Retriever(EmptyDense(), EmptySparse(), Reranker(), crag, Processor(), Expander(), rewriter, Classifier(), ContextRefiner(), settings)
    response = retriever.retrieve("weak")
    assert response.results == []
    assert crag.calls == 2
    assert rewriter.calls == 1
    assert response.retrieval_metadata["rewrite_attempts"] == 1


def test_ambiguous_evidence_gets_a_bounded_rewrite_after_candidate_broadening():
    class SequenceCRAG:
        def __init__(self): self.calls = 0
        def evaluate(self, query, results):
            self.calls += 1
            decision = "correct" if self.calls == 3 else "ambiguous"
            return CRAGEvaluation(decision, .9, "sequence", "supported" if decision == "correct" else "missing_required_evidence")

    class CountingRewriter:
        def __init__(self): self.calls = 0
        def rewrite(self, query, evaluation, results, attempt):
            self.calls += 1
            return "refined" if self.calls == 1 else None

    crag, rewriter = SequenceCRAG(), CountingRewriter()
    settings = Settings(candidate_k=2, ambiguous_additional_k=1, final_k=2, max_rewrite_attempts=1)
    response = Retriever(Dense(), Sparse(), Reranker(), crag, Processor(), Expander(), rewriter, Classifier(), ContextRefiner(), settings).retrieve("weak")
    assert crag.calls == 3
    assert rewriter.calls == 1
    assert response.final_query == "refined"
    assert response.retrieval_metadata["rewrite_attempts"] == 1


def test_reranker_failures_are_not_replaced_with_unreranked_confidence():
    class BrokenReranker:
        def rerank(self, query, results, top_k): raise RuntimeError("model failed")

    retriever = Retriever(Dense(), Sparse(), BrokenReranker(), CRAGEvaluator(.8, .4), Processor(), Expander(), Rewriter(), Classifier(), ContextRefiner(), Settings())
    import pytest
    with pytest.raises(RuntimeError, match="model failed"):
        retriever.retrieve("weak")


# Honor explicit Sanskrit selection rather than routing it through English defaults.
def test_explicit_sanskrit_retrieval_uses_sanskrit_indexes():
    settings = Settings()
    retriever = Retriever(Dense(), Sparse(), Reranker(), CRAGEvaluator(.8, .4), Processor(), Expander(), Rewriter(), Classifier(), ContextRefiner(), settings)

    response = retriever.retrieve("weak", language="sanskrit", stage="dense")

    assert response.retrieval_metadata["collections"] == [settings.qdrant_collection_english, settings.qdrant_collection_sanskrit, settings.qdrant_collection_other]
    assert response.retrieval_metadata["indexes"] == [settings.elasticsearch_index_english, settings.elasticsearch_index_sanskrit, settings.elasticsearch_index_other]


# Route an explicitly mixed query to every configured collection and index.
def test_explicit_mixed_language_retrieval_uses_other_indexes():
    calls = []

    class TrackingDense:
        def search(self, query, collection, limit):
            calls.append(("dense", collection))
            return [RetrievalResult(f"dense-{collection}", "doc", collection, 1.0, {})]

    class TrackingSparse:
        def search(self, query, index, limit):
            calls.append(("sparse", index))
            return [RetrievalResult(f"sparse-{index}", "doc", index, 1.0, {})]

    settings = Settings()
    retriever = Retriever(TrackingDense(), TrackingSparse(), Reranker(), CRAGEvaluator(.8, .4), Processor(), Expander(), Rewriter(), Classifier(), ContextRefiner(), settings)

    response = retriever.retrieve("mixed query", language="Sanskrit/English", stage="rrf")

    expected_collections = [settings.qdrant_collection_english, settings.qdrant_collection_sanskrit, settings.qdrant_collection_other]
    expected_indexes = [settings.elasticsearch_index_english, settings.elasticsearch_index_sanskrit, settings.elasticsearch_index_other]
    assert calls == [("dense", collection) for collection in expected_collections] + [("sparse", index) for index in expected_indexes]
    assert response.retrieval_metadata["collections"] == expected_collections
    assert response.retrieval_metadata["indexes"] == expected_indexes
    # The two fake candidates have identical text and document identity.  The
    # final-context selector keeps only one near-duplicate source passage.
    assert {result.chunk_id for result in response.results} == {f"dense-{collection}" for collection in expected_collections}


# Model the processor contract used by multilingual query processing.
@dataclass(frozen=True)
class ProcessedQuery:
    original_query: str
    normalized_query: str
    language: str | None = None


class ProcessedExpander:
    def expand(self, processed):
        assert isinstance(processed, ProcessedQuery)
        return [processed.normalized_query]


class TargetDense:
    def __init__(self): self.calls = []

    def search(self, query, collection, limit):
        self.calls.append(collection)
        return [RetrievalResult(f"dense-{collection}", "doc", collection, 1.0, {"collection": collection})]


class TargetSparse:
    def __init__(self): self.calls = []

    def search(self, query, index, limit):
        self.calls.append(index)
        return [RetrievalResult(f"sparse-{index}", "doc", index, 1.0, {"index": index})]


def _processed_retriever(processor, dense=None, sparse=None):
    return Retriever(dense or TargetDense(), sparse or TargetSparse(), Reranker(), CRAGEvaluator(.8, .4), processor, ProcessedExpander(), Rewriter(), Classifier(), ContextRefiner(), Settings())


# Use a processor-provided language when available for English, Sanskrit, and mixed queries.
def test_processed_query_language_routes_english_sanskrit_and_mixed_queries():
    class LanguageProcessor:
        def process(self, query):
            return ProcessedQuery(query, query, {"english query": "english", "sanskrit query": "sanskrit", "mixed query": "Sanskrit/English"}[query])

    settings = Settings()
    expected = {query: (
        [settings.qdrant_collection_english, settings.qdrant_collection_sanskrit, settings.qdrant_collection_other],
        [settings.elasticsearch_index_english, settings.elasticsearch_index_sanskrit, settings.elasticsearch_index_other],
    ) for query in ("english query", "sanskrit query", "mixed query")}
    for query, (collections, indexes) in expected.items():
        dense, sparse = TargetDense(), TargetSparse()
        response = _processed_retriever(LanguageProcessor(), dense, sparse).retrieve(query, stage="rrf")
        assert dense.calls == collections
        assert sparse.calls == indexes
        assert response.retrieval_metadata["collections"] == collections
        assert response.retrieval_metadata["indexes"] == indexes


# Every accepted explicit language selection retains full multilingual fan-out.
def test_target_routing_includes_mixed_language_targets_without_duplicates():
    settings = Settings()
    retriever = _processed_retriever(Processor())
    all_targets = (
        (settings.qdrant_collection_english, settings.elasticsearch_index_english),
        (settings.qdrant_collection_sanskrit, settings.elasticsearch_index_sanskrit),
        (settings.qdrant_collection_other, settings.elasticsearch_index_other),
    )
    expected = {language: all_targets for language in (None, "English", "Sanskrit", "Sanskrit/English", "unsupported")}

    for language, targets in expected.items():
        actual = retriever._targets_for(language, object())
        assert actual == targets
        assert len(actual) == len(set(actual))


# Unknown language fans out safely; dense and BM25 stages retain every target's ranked result.
def test_unknown_language_searches_all_targets_for_dense_and_bm25_stages():
    class UnknownLanguageProcessor:
        def process(self, query): return ProcessedQuery(query, query)

    settings = Settings()
    collections = [settings.qdrant_collection_english, settings.qdrant_collection_sanskrit, settings.qdrant_collection_other]
    indexes = [settings.elasticsearch_index_english, settings.elasticsearch_index_sanskrit, settings.elasticsearch_index_other]
    dense, sparse = TargetDense(), TargetSparse()
    retriever = _processed_retriever(UnknownLanguageProcessor(), dense, sparse)

    dense_response = retriever.retrieve("unknown language", stage="dense")
    assert dense.calls == collections
    assert {result.chunk_id for result in dense_response.results} == {f"dense-{collection}" for collection in collections}
    assert dense_response.retrieval_metadata["collections"] == collections

    dense, sparse = TargetDense(), TargetSparse()
    bm25_response = _processed_retriever(UnknownLanguageProcessor(), dense, sparse).retrieve("unknown language", stage="bm25")
    assert sparse.calls == indexes
    assert {result.chunk_id for result in bm25_response.results} == {f"sparse-{index}" for index in indexes}
    assert bm25_response.retrieval_metadata["indexes"] == indexes


# Pass only strings to downstream stages and expose string query fields in the response.
def test_processed_queries_are_converted_to_strings_for_downstream_stages_and_response():
    class ObjectProcessor:
        def process(self, query): return ProcessedQuery(query, query)

    class RecordingReranker:
        def __init__(self): self.queries = []

        def rerank(self, query, results, top_k):
            self.queries.append(query)
            return results

    class RecordingCRAG:
        def __init__(self): self.queries = []

        def evaluate(self, query, results):
            self.queries.append(query)
            return CRAGEvaluation("incorrect" if query == "weak" else "correct", 0.0, "test")

    class RecordingRewriter:
        def __init__(self): self.queries = []

        def rewrite(self, query, evaluation, results, attempt):
            self.queries.append(query)
            return "refined" if query == "weak" else None

    reranker, crag, rewriter = RecordingReranker(), RecordingCRAG(), RecordingRewriter()
    retriever = Retriever(TargetDense(), TargetSparse(), reranker, crag, ObjectProcessor(), ProcessedExpander(), rewriter, Classifier(), ContextRefiner(), Settings(max_rewrite_attempts=1))

    response = retriever.retrieve("weak")

    assert reranker.queries == ["weak", "refined"]
    assert crag.queries == ["weak", "weak"]
    assert rewriter.queries == ["weak"]
    assert all(isinstance(value, str) for value in reranker.queries + crag.queries + rewriter.queries)
    assert all(isinstance(value, str) for value in (response.original_query, response.normalized_query, response.final_query))
