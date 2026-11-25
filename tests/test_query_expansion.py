from retrieval.query.expander import AyurvedaTerminologyProvider, LLMExpansionProvider, QueryExpander
from retrieval.query.processor import QueryProcessor


class Provider:
    # Return duplicate and distinct variants for expansion testing.
    def expand(self, query):
        return [query, "jvara chikitsa", "jvara chikitsa"]


# Keep the original query first and cap all variants.
def test_query_expansion_is_bounded_and_unique():
    assert QueryExpander([Provider()], 2).expand("fever treatment") == ["fever treatment", "jvara chikitsa"]


# The canonical terminology resource remains available regardless of the caller's CWD.
def test_default_terminology_resource_expands_pediatric_terms():
    assert "bala chikitsa" in AyurvedaTerminologyProvider().expand("child chikitsa")


def test_terminology_substitutions_are_case_insensitive_and_token_aware():
    provider = AyurvedaTerminologyProvider()
    assert "bala chikitsa" in provider.expand("CHILD chikitsa")
    assert provider.expand("mychild chikitsa") == []


def test_variant_allocation_reserves_original_and_gives_morphology_and_terms_a_slot():
    processed = QueryProcessor().process("आयुर्वेदे अग्नेः महत्त्वं किम्?")
    variants = QueryExpander([AyurvedaTerminologyProvider()], max_variants=3).expand(processed)
    assert variants[:2] == list(processed.retrieval_variants)
    assert variants[2] == "āyurvede agni mahattvaṃ kim?"


def test_morphology_bridges_corpus_attested_forms_beyond_agni():
    assert "What is pittam?" in QueryExpander(max_variants=3).expand("What is pittam?")


def test_llm_expansion_accepts_fenced_json_and_rejects_malformed_json():
    assert LLMExpansionProvider(type("LLM", (), {"complete": lambda *_: "```json\n[\"jvara chikitsa\"]\n```"})()).expand("fever") == ["jvara chikitsa"]
    assert LLMExpansionProvider(type("LLM", (), {"complete": lambda *_: "not json"})()).expand("fever") == []
