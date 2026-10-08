from retrieval.query.rewriter import QueryRewriter
from retrieval.schemas import CRAGEvaluation


class LLM:
    # Return a structured rewrite response for testing.
    def complete(self, prompt):
        return '{"query": "jvara chikitsa"}'


# Produce one distinct retrieval query rather than an answer.
def test_query_rewriter_returns_one_distinct_query():
    result = QueryRewriter(LLM()).rewrite("fever treatment", CRAGEvaluation("incorrect", 0.1, "weak"), [], 0)
    assert result == "jvara chikitsa"


def test_query_rewriter_accepts_fenced_json_and_handles_malformed_output():
    fenced = type("LLM", (), {"complete": lambda *_: "```json\n{\"query\": \"jvara chikitsa\"}\n```"})()
    malformed = type("LLM", (), {"complete": lambda *_: "not json"})()
    evaluation = CRAGEvaluation("incorrect", 0.1, "weak")
    assert QueryRewriter(fenced).rewrite("fever treatment", evaluation, [], 0) == "jvara chikitsa"
    assert QueryRewriter(malformed).rewrite("fever treatment", evaluation, [], 0) is None
