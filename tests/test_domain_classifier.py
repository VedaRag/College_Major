from retrieval.query.domain_classifier import DomainClassifier


# Stop clearly external queries before retrieval.
def test_domain_classifier_marks_external_question_out_of_scope():
    assert DomainClassifier().classify("who is the prime minister").decision == "out_of_scope"


# Treat failed or unknown domain classification conservatively.
def test_domain_classifier_marks_unknown_question_ambiguous():
    assert DomainClassifier().classify("tell me something").decision == "ambiguous_query"


def test_domain_classifier_accepts_fenced_json_and_falls_back_on_malformed_output():
    fenced = type("LLM", (), {"complete": lambda *_: "```json\n{\"decision\": \"in_scope\", \"reason\": \"test\"}\n```"})()
    malformed = type("LLM", (), {"complete": lambda *_: "not json"})()
    assert DomainClassifier(fenced).classify("unrelated query").decision == "in_scope"
    assert DomainClassifier(malformed).classify("unrelated query").decision == "ambiguous_query"
