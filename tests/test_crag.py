from retrieval.retrieval.context_refiner import ContextRefiner
from retrieval.retrieval.crag import CRAGEvaluator
from retrieval.schemas import RetrievalResult


def _result(text, score, chunk_id="chunk", **metadata):
    return RetrievalResult(chunk_id, "document", text, score, {"reranker_score": score, **metadata})


def test_crag_reason_and_decision_share_the_normalized_score_scale():
    evaluator = CRAGEvaluator(correct_threshold=.8, ambiguous_threshold=.4)
    incorrect = evaluator.evaluate("What is Agni in Ayurveda?", [_result("Agni is digestive fire.", .2)])
    ambiguous = evaluator.evaluate("What is Agni in Ayurveda?", [_result("Unrelated passage.", .91)])
    correct = evaluator.evaluate("What is Agni in Ayurveda?", [_result("Agni is an Ayurvedic digestive principle.", .91)])
    assert incorrect.decision == "incorrect" and "below the configured relevance floor" in incorrect.reason
    assert ambiguous.decision == "ambiguous" and "agni" in ambiguous.reason
    assert ambiguous.diagnostic_reason == "missing_required_evidence"
    assert correct.decision == "correct" and "meets threshold" in correct.reason
    assert correct.diagnostic_reason == "supported"


def test_high_reranker_signal_cannot_cover_a_missing_part_of_a_multipart_question():
    evaluator = CRAGEvaluator(.8, .4)
    partial = evaluator.evaluate(
        "What are the causes and symptoms of jvara?",
        [_result("Jvara is a fever condition.", .95)],
    )
    complete = evaluator.evaluate(
        "What are the causes and symptoms of jvara?",
        [_result("Jvara has causes and symptoms described in the passage.", .95)],
    )
    assert partial.decision == "ambiguous"
    assert "cause" in partial.reason and "symptom" in partial.reason
    assert complete.decision == "correct"


def test_crag_checks_sanskrit_query_terms_in_sanskrit_evidence():
    evaluator = CRAGEvaluator(.8, .4)
    partial = evaluator.evaluate("अग्निः पाचनस्य च महत्त्वम्", [_result("अग्नि पाचन के लिये महत्वपूर्ण है।", .93)])
    assert partial.decision == "ambiguous"


def test_general_content_terms_work_without_a_domain_alias():
    evaluator = CRAGEvaluator(.8, .4)
    query = "How does seasonal regimen support sleep quality?"
    supported = evaluator.evaluate(query, [_result("Seasonal regimen supports sleep quality.", .91)])
    incomplete = evaluator.evaluate(query, [_result("Seasonal regimen supports sleep.", .91)])
    assert supported.decision == "correct"
    assert incomplete.decision == "ambiguous"
    assert "quality" in incomplete.reason


def test_relevance_is_aggregated_across_several_passages_but_missing_parts_still_block():
    evaluator = CRAGEvaluator(.8, .4)
    results = [
        _result("Jvara causes are described in this passage.", .88, "causes"),
        _result("Symptoms of jvara include fever.", .79, "symptoms"),
    ]
    combined = evaluator.evaluate("What are the causes and symptoms of jvara?", results)
    partial = evaluator.evaluate("What are the causes and symptoms of jvara?", results[:1])
    assert combined.decision == "correct"
    assert partial.decision == "ambiguous"
    assert "symptom" in partial.reason


def test_required_concept_coverage_is_not_replaced_by_a_high_top_score():
    evaluator = CRAGEvaluator(.8, .4)
    result = evaluator.evaluate(
        "What benefits and risks are associated with seasonal fasting?",
        [_result("Seasonal fasting benefits are discussed.", .99)],
    )
    assert result.decision == "ambiguous"
    assert result.diagnostic_reason == "missing_required_evidence"
    assert "risk" in result.reason


def test_low_relevance_tail_cannot_supply_missing_concept_coverage():
    evaluator = CRAGEvaluator(.8, .4)
    result = evaluator.evaluate("What is Agni?", [
        _result("Unrelated material.", .91, "top"),
        _result("Agni is digestive fire.", .2, "tail"),
    ])
    assert result.decision == "ambiguous"
    assert result.diagnostic_reason == "missing_required_evidence"


def test_directly_opposed_evidence_is_reported_as_conflicting():
    evaluator = CRAGEvaluator(.8, .4)
    result = evaluator.evaluate("Is Agni digestive fire?", [
        _result("Agni is digestive fire.", .91, "affirmed"),
        _result("Agni is not digestive fire.", .89, "denied"),
    ])
    assert result.decision == "ambiguous"
    assert result.diagnostic_reason == "conflicting_evidence"


def test_context_refiner_removes_same_source_near_duplicates_and_low_score_tail():
    refiner = ContextRefiner()
    results = [
        _result("Agni is the digestive and transformative principle in Ayurveda.", .9, "first", source_file="source-a"),
        _result("Agni is the digestive transformative principle in Ayurveda.", .89, "second", source_file="source-a"),
        _result("A low quality unrelated Panchakarma passage.", .1, "third", source_file="source-b"),
    ]
    selected = refiner.refine(results, 3)
    assert [item.chunk_id for item in selected] == ["first"]
    assert refiner.last_report["near_duplicates"] == 1
    assert refiner.last_report["low_score_excluded"] == 1
