from retrieval.query.expander import AyurvedaTerminologyProvider, QwenExpansionProvider, QueryExpander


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


def test_qwen_expansion_accepts_fenced_json_and_rejects_malformed_json():
    assert QwenExpansionProvider(type("LLM", (), {"complete": lambda *_: "```json\n[\"jvara chikitsa\"]\n```"})()).expand("fever") == ["jvara chikitsa"]
    assert QwenExpansionProvider(type("LLM", (), {"complete": lambda *_: "not json"})()).expand("fever") == []
