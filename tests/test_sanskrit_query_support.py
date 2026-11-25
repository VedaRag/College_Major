from dataclasses import replace

from retrieval.config import Settings
from retrieval.query.expander import QueryExpander
from retrieval.query.processor import QueryProcessor, preserves_sanskrit_concepts, transliterate_devanagari
from retrieval.retrieval.context_refiner import ContextRefiner
from retrieval.retrieval.pipeline import Retriever
from retrieval.schemas import CRAGEvaluation, DomainEvaluation, RetrievalResult
from retrieval.evaluation.dataset import load_jsonl
from pathlib import Path


def test_english_query_preserves_the_existing_normalized_single_variant_path():
    processed = QueryProcessor().process("What is the importance of Agni in Ayurveda?")
    assert processed.original_query == "What is the importance of Agni in Ayurveda?"
    assert processed.normalized_query == "what is the importance of agni in ayurveda?"
    assert processed.script == "latin"
    assert processed.language == "english"
    assert processed.retrieval_variants == (processed.normalized_query,)


def test_romanized_sanskrit_is_not_classified_as_english_or_transliterated_twice():
    query = "Ayurvede agneh mahatvam kim?"
    processed = QueryProcessor().process(query)
    assert processed.original_query == query
    assert processed.script == "latin"
    assert processed.language == "sanskrit"
    assert processed.retrieval_variants == ("ayurvede agneh mahatvam kim?",)
    assert processed.transliteration is None


def test_uncertain_latin_input_retains_its_original_variant_for_safe_fallback_routing():
    processed = QueryProcessor().process("agnaye")
    assert processed.script == "latin"
    assert processed.language is None
    assert processed.retrieval_variants == ("agnaye",)


def test_devanagari_query_keeps_original_route_and_adds_iast_variant():
    query = "  आयुर्वेदे   अग्नेः महत्त्वं किम्?  "
    processed = QueryProcessor().process(query)
    assert processed.original_query == query
    assert processed.normalized_query == "आयुर्वेदे अग्नेः महत्त्वं किम्?"
    assert processed.script == "devanagari"
    assert processed.language == "sanskrit"
    assert processed.transliteration == "āyurvede agneḥ mahattvaṃ kim?"
    assert processed.retrieval_variants == (
        "आयुर्वेदे अग्नेः महत्त्वं किम्?",
        "āyurvede agneḥ mahattvaṃ kim?",
    )
    assert transliterate_devanagari("अग्नि") == "agni"


def test_all_34_gold_devanagari_sanskrit_queries_are_supported_with_hindi_marathi_negatives():
    gold_path = Path(__file__).resolve().parents[1] / "data" / "evaluation" / "gold.jsonl"
    rows = [row for row in load_jsonl(gold_path) if row.get("language") == "devanagari_sanskrit"]
    assert len(rows) == 34
    processor = QueryProcessor()
    false_rejections = [row["id"] for row in rows if processor.process(row["query"]).language not in {"sanskrit", "sanskrit_mixed"}]
    negatives = (
        "अग्नि क्या है?",
        "आयुर्वेद का महत्व बताइए",
        "आयुर्वेदामध्ये अग्नीचे महत्त्व काय आहे?",
        "अग्नि पित्त के लिए अच्छा है",
        "पित्त आणि वात कसे संतुलित करावे?",
    )
    false_acceptances = [query for query in negatives if processor.process(query).supported]
    assert false_rejections == []
    assert false_acceptances == []
    assert len(false_rejections) / len(rows) == 0.0
    assert len(false_acceptances) / len(negatives) == 0.0


def test_devanagari_script_alone_does_not_identify_sanskrit():
    processor = QueryProcessor()
    for query in ("अग्नि क्या है?", "आयुर्वेद का महत्व बताइए"):
        processed = processor.process(query)
        assert processed.script == "devanagari"
        assert processed.language is None
        assert processed.supported is False


def test_unsupported_devanagari_language_abstains_before_retrieval():
    dense, sparse = _Dense(), _Sparse()
    response = _retriever(dense, sparse).retrieve("अग्नि क्या है?")
    assert response.domain_decision == "unsupported_language"
    assert response.results == []
    assert response.crag_evaluation.decision == "incorrect"
    assert response.crag_evaluation.diagnostic_reason == "unsupported_language"
    assert dense.calls == [] and sparse.calls == []


def test_sanskrit_correction_must_preserve_each_recognized_concept():
    original = QueryProcessor().process("वातस्य पित्तस्य च लक्षणानि")
    assert not preserves_sanskrit_concepts(original, "पित्तस्य लक्षणानि")


def test_mixed_query_keeps_both_scripts_without_an_unrelated_variant():
    processed = QueryProcessor().process("Explain अग्नि in Ayurveda")
    assert processed.script == "mixed"
    assert processed.language == "sanskrit_mixed"
    assert processed.retrieval_variants == ("explain अग्नि in ayurveda", "explain agni in ayurveda")


def test_expander_seeds_processed_devanagari_variants_before_optional_expansion():
    processed = QueryProcessor().process("आयुर्वेदे अग्नेः महत्त्वं किम्?")
    assert QueryExpander(max_variants=3).expand(processed)[:2] == list(processed.retrieval_variants)


class _Dense:
    def __init__(self):
        self.calls = []

    def search(self, query, collection, limit):
        self.calls.append((query, collection))
        return [RetrievalResult(f"{collection}:{query}", "doc", "Sanskrit evidence", 1.0, {"title": "Source"})]


class _Sparse:
    def __init__(self):
        self.calls = []

    def search(self, query, index, limit):
        self.calls.append((query, index))
        return []


class _Reranker:
    def __init__(self):
        self.queries = []

    def rerank(self, query, results, top_k):
        self.queries.append(query)
        return [replace(item, score=.9) for item in results[:top_k]]


class _Classifier:
    def classify(self, query):
        return DomainEvaluation("in_scope", "test")


class _CorrectCRAG:
    def evaluate(self, query, results):
        return CRAGEvaluation("correct", .9, "test")


class _NoRewrite:
    def rewrite(self, query, evaluation, results, attempt):
        return None


def _retriever(dense=None, sparse=None, reranker=None, crag=None, rewriter=None):
    return Retriever(
        dense or _Dense(), sparse or _Sparse(), reranker or _Reranker(), crag or _CorrectCRAG(),
        QueryProcessor(), QueryExpander(max_variants=3), rewriter or _NoRewrite(), _Classifier(),
        ContextRefiner(), Settings(candidate_k=2, final_k=2, max_rewrite_attempts=1),
    )


def test_sanskrit_routes_use_existing_sanskrit_and_mixed_targets_and_balance_variants():
    settings = Settings(candidate_k=2, final_k=2)
    dense, sparse = _Dense(), _Sparse()
    response = _retriever(dense, sparse).retrieve("आयुर्वेदे अग्नेः महत्त्वं किम्?", stage="rrf")
    expected_collections = [settings.qdrant_collection_english, settings.qdrant_collection_sanskrit, settings.qdrant_collection_other]
    expected_indexes = [settings.elasticsearch_index_english, settings.elasticsearch_index_sanskrit, settings.elasticsearch_index_other]
    assert {query for query, _ in dense.calls} == set(response.query_variants)
    assert [collection for _, collection in dense.calls] == [
        collection for _ in response.query_variants for collection in expected_collections
    ]
    assert [index for _, index in sparse.calls] == [
        index for _ in response.query_variants for index in expected_indexes
    ]
    assert response.retrieval_metadata["collections"] == expected_collections
    assert response.retrieval_metadata["variant_fusion"] == {"mode": "unweighted_rrf"}
    assert response.retrieval_metadata["query_analysis"]["script"] == "devanagari"
    trace = response.retrieval_metadata["query_variant_trace"]
    assert trace[-1]["reason"] == "sanskrit_inflection_normalization"
    assert all(item["dense"] and item["bm25"] for item in trace)


def test_inflected_roman_sanskrit_adds_an_agni_headword_search_aid():
    processed = QueryProcessor().process("Ayurvede agneh mahatvam kim?")
    assert QueryExpander(max_variants=3).expand(processed) == [
        "ayurvede agneh mahatvam kim?",
        "ayurvede agni mahatvam kim?",
    ]


def test_devanagari_rewrite_must_keep_agni_even_if_it_stays_sanskrit():
    class IncorrectCRAG:
        def evaluate(self, query, results):
            return CRAGEvaluation("incorrect", .1, "test")

    class GenericSanskritRewrite:
        def rewrite(self, query, evaluation, results, attempt):
            return "आयुर्वेद का महत्व क्या है?"

    response = _retriever(crag=IncorrectCRAG(), rewriter=GenericSanskritRewrite()).retrieve(
        "आयुर्वेदे अग्नेः महत्त्वं किम्?"
    )
    assert response.final_query == "आयुर्वेदे अग्नेः महत्त्वं किम्?"
    assert response.retrieval_metadata["rewrite_rejected"] == "required_sanskrit_concept_missing"


def test_english_processor_keeps_the_preexisting_all_collection_retrieval_fan_out():
    settings = Settings()
    dense = _Dense()
    response = _retriever(dense, _Sparse()).retrieve("What is the importance of Agni in Ayurveda?", stage="rrf")
    assert response.retrieval_metadata["collections"] == [
        settings.qdrant_collection_english,
        settings.qdrant_collection_sanskrit,
        settings.qdrant_collection_other,
    ]
    assert len(dense.calls) == 3


def test_mixed_script_query_routes_to_all_existing_collections_without_losing_variants():
    settings = Settings()
    dense = _Dense()
    response = _retriever(dense, _Sparse()).retrieve("Explain अग्नि in Ayurveda", stage="rrf")
    assert response.retrieval_metadata["collections"] == [
        settings.qdrant_collection_english,
        settings.qdrant_collection_sanskrit,
        settings.qdrant_collection_other,
    ]
    assert {query for query, _ in dense.calls} == set(response.query_variants)


def test_reranker_receives_the_original_devanagari_query_and_rejects_english_only_rewrite():
    class IncorrectCRAG:
        def evaluate(self, query, results):
            return CRAGEvaluation("incorrect", .1, "test")

    class EnglishRewrite:
        def rewrite(self, query, evaluation, results, attempt):
            return "what is digestive fire"

    reranker = _Reranker()
    response = _retriever(reranker=reranker, crag=IncorrectCRAG(), rewriter=EnglishRewrite()).retrieve(
        "आयुर्वेदे अग्नेः महत्त्वं किम्?"
    )
    assert reranker.queries == ["आयुर्वेदे अग्नेः महत्त्वं किम्?"]
    assert response.final_query == "आयुर्वेदे अग्नेः महत्त्वं किम्?"
    assert response.retrieval_metadata["rewrite_rejected"] == "script_or_language_mismatch"
