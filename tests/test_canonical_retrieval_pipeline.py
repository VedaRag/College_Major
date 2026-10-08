from dataclasses import replace

from retrieval.config import Settings
from retrieval.retrieval.context_refiner import ContextRefiner
from retrieval.retrieval.crag import CRAGEvaluator
from retrieval.retrieval.pipeline import Retriever
from retrieval.schemas import DomainEvaluation, RetrievalResult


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
        text = "low" if query == "weak" else "high" if limit >= 3 else "medium"
        return [RetrievalResult(text, "doc", text, 0.0, {})]


class Sparse:
    # Return no duplicate sparse evidence in this focused integration test.
    def search(self, query, index, limit): return []


class Reranker:
    # Attach normalized reranker scores to fake results.
    def rerank(self, query, results, top_k):
        scores = {"low": .1, "medium": .5, "high": .9}
        return [replace(result, score=scores[result.chunk_id], metadata={**result.metadata, "reranker_score": scores[result.chunk_id]}) for result in results]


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
    assert [result.chunk_id for result in response.results] == ["high"]


# Honor explicit Sanskrit selection rather than routing it through English defaults.
def test_explicit_sanskrit_retrieval_uses_sanskrit_indexes():
    settings = Settings()
    retriever = Retriever(Dense(), Sparse(), Reranker(), CRAGEvaluator(.8, .4), Processor(), Expander(), Rewriter(), Classifier(), ContextRefiner(), settings)

    response = retriever.retrieve("weak", language="sanskrit", stage="dense")

    assert response.retrieval_metadata["collection"] == settings.qdrant_collection_sanskrit
    assert response.retrieval_metadata["index"] == settings.elasticsearch_index_sanskrit
