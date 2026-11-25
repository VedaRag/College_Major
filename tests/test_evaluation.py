"""Focused unit and integration tests for VedaRAG retrieval evaluation."""
from __future__ import annotations

import csv
import math
from pathlib import Path
import tempfile
import unittest

from retrieval.config import Settings
from retrieval.evaluation import (
    STAGES,
    RetrievalEvaluator,
    adapt_gold_record,
    average_precision,
    complete_answerable_gold,
    dcg,
    evaluate_answer_grounding,
    evaluate_behavior_outcomes,
    evaluate_rankings,
    load_gold,
    load_jsonl,
    load_queries,
    pool_candidates,
    ranking_metrics,
    reviewed_rows_to_gold,
    validate_gold_dataset,
    validate_reviewed_rows,
    write_evaluation_artifacts,
    write_review_csv,
)
from retrieval.query.domain_classifier import DomainClassifier
from retrieval.query.expander import AyurvedaTerminologyProvider, OriginalQueryProvider, QueryExpander
from retrieval.query.processor import QueryProcessor
from retrieval.query.rewriter import QueryRewriter
from retrieval.retrieval.context_refiner import ContextRefiner
from retrieval.retrieval.crag import CRAGEvaluator
from retrieval.retrieval.noise_filter import WebNoiseFilter
from retrieval.retrieval.pipeline import Retriever
from retrieval.schemas import CRAGEvaluation, RetrievalResponse, RetrievalResult


PROJECT_ROOT = Path(__file__).resolve().parents[1]


class _FakeDenseRetriever:
    def __init__(self, by_collection: dict[str, list[RetrievalResult]]):
        self.by_collection = by_collection

    def embed_query(self, query: str) -> list[float]:
        return [float(len(query)), 1.0]

    def embed_queries(self, queries: list[str]) -> dict[str, list[float]]:
        return {q: self.embed_query(q) for q in queries}

    def search_vector(self, collection: str, vector: list[float], top_k: int) -> list[RetrievalResult]:
        return list(self.by_collection.get(collection, []))[:top_k]


class _FakeSparseRetriever:
    def __init__(self, by_index: dict[str, list[RetrievalResult]]):
        self.by_index = by_index

    def search(self, query: str, index: str, top_k: int) -> list[RetrievalResult]:
        return list(self.by_index.get(index, []))[:top_k]


class _FakeReranker:
    def __init__(self, score_map: dict[str, float]):
        self.score_map = score_map
        self.last_initialization_ms = 0.0
        self.last_compute_score_ms = 1.5
        self.last_score_mapping_ms = 0.2

    def rerank(self, query: str, results: list[RetrievalResult], top_k: int) -> list[RetrievalResult]:
        from dataclasses import replace

        reranked = []
        for item in results:
            score = self.score_map.get(item.chunk_id, 0.1)
            reranked.append(
                replace(
                    item,
                    score=score,
                    metadata={**(item.metadata or {}), "rrf_score": item.score, "reranker_score": score},
                )
            )
        return sorted(reranked, key=lambda r: r.score, reverse=True)[:top_k]


class TestDatasetAndSchemaCompatibility(unittest.TestCase):
    def test_load_jsonl_and_malformed_input(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            valid_file = Path(tmp) / "valid.jsonl"
            valid_file.write_text(
                '\n{"id": "q1", "query": "What is Agni?", "expected_chunk_ids": ["c1"]}\n\n',
                encoding="utf-8",
            )
            rows = load_jsonl(valid_file)
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0]["id"], "q1")

            malformed_file = Path(tmp) / "bad.jsonl"
            malformed_file.write_text('{"id": "q1"}\n{bad json\n', encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "line 2: malformed JSON"):
                load_jsonl(malformed_file)

            non_dict_file = Path(tmp) / "list.jsonl"
            non_dict_file.write_text('["not", "an", "object"]\n', encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "line 1: expected a JSON object"):
                load_jsonl(non_dict_file)

    def test_gold_schema_adapter_maps_expected_chunk_ids_and_preserves_metadata(self) -> None:
        raw = {
            "id": "panchakarma_en_001",
            "query": "What initial management protocol is recommended in Charaka Samhita?",
            "language": "english",
            "expected_chunk_ids": ["chunk-a", "chunk-b"],
            "relevant_source_titles": ["Charaka Samhita"],
            "expected_topics": ["Hikka and Shwasa"],
            "should_abstain": False,
        }
        adapted = adapt_gold_record(raw)
        self.assertEqual(adapted["id"], "panchakarma_en_001")
        self.assertEqual(adapted["query_id"], "panchakarma_en_001")
        self.assertEqual(adapted["relevant_chunk_ids"], ["chunk-a", "chunk-b"])
        self.assertEqual(adapted["expected_chunk_ids"], ["chunk-a", "chunk-b"])
        self.assertEqual(adapted["graded_relevance"], {"chunk-a": 1, "chunk-b": 1})
        self.assertFalse(adapted["should_abstain"])
        self.assertEqual(adapted["expected_behavior"], "answerable")
        self.assertEqual(adapted["relevant_source_titles"], ["Charaka Samhita"])
        self.assertEqual(adapted["expected_topics"], ["Hikka and Shwasa"])

    def test_missing_labels_and_duplicate_queries_rejected(self) -> None:
        with self.assertRaisesRegex(ValueError, "missing relevance labels"):
            adapt_gold_record({"id": "q1", "query": "What is Vata?", "should_abstain": False})

        with self.assertRaisesRegex(ValueError, "empty relevance labels"):
            adapt_gold_record(
                {"id": "q1", "query": "What is Vata?", "expected_chunk_ids": [], "should_abstain": False}
            )

        with self.assertRaisesRegex(ValueError, "abstention record .* must not contain relevant"):
            adapt_gold_record(
                {"id": "q_abs", "query": "mRNA dose?", "expected_chunk_ids": ["c1"], "should_abstain": True}
            )

        with tempfile.TemporaryDirectory() as tmp:
            dup_query_path = Path(tmp) / "dup_q.jsonl"
            dup_query_path.write_text(
                '{"id": "q1", "query": "Same query?", "expected_chunk_ids": ["c1"]}\n'
                '{"id": "q2", "query": "Same query?", "expected_chunk_ids": ["c2"]}\n',
                encoding="utf-8",
            )
            with self.assertRaisesRegex(ValueError, "Duplicate query in gold dataset"):
                load_gold(dup_query_path)

            dup_id_path = Path(tmp) / "dup_id.jsonl"
            dup_id_path.write_text(
                '{"id": "q1", "query": "Query one?", "expected_chunk_ids": ["c1"]}\n'
                '{"id": "q1", "query": "Query two?", "expected_chunk_ids": ["c2"]}\n',
                encoding="utf-8",
            )
            with self.assertRaisesRegex(ValueError, "Duplicate query ID in gold dataset"):
                load_gold(dup_id_path)

    def test_real_gold_dataset_validation(self) -> None:
        gold_path = PROJECT_ROOT / "data" / "evaluation" / "gold.jsonl"
        corpus_path = PROJECT_ROOT / "data" / "final_jsonl" / "final_embedding_data.jsonl"
        report = validate_gold_dataset(gold_path, corpus_path)
        self.assertEqual(report["parsed_records"], 155)
        self.assertEqual(report["parse_errors"], [])
        self.assertEqual(report["answerable_queries"], 143)
        self.assertEqual(report["abstention_queries"], 12)
        self.assertEqual(report["unique_ids"], 155)
        self.assertEqual(report["unique_queries"], 155)
        self.assertEqual(report["missing_corpus_chunks"], [])
        self.assertEqual(report["abstention_inconsistencies"], [])
        queries = load_queries(PROJECT_ROOT / "data" / "evaluation" / "queries.jsonl")
        self.assertEqual(len(queries), 55)


class TestRankingMetrics(unittest.TestCase):
    def test_hand_computed_ranking_metrics_at_cutoffs(self) -> None:
        retrieved = ["c2", "x1", "c1", "x2", "c3"]
        relevant = {"c1", "c2", "c3"}
        grades = {"c1": 3, "c2": 2, "c3": 1}

        metrics = ranking_metrics(retrieved, relevant, grades, cutoffs=(1, 3, 5, 10))

        self.assertAlmostEqual(metrics["HitRate@1"], 1.0)
        self.assertAlmostEqual(metrics["Recall@1"], 1.0 / 3.0)
        self.assertAlmostEqual(metrics["Precision@1"], 1.0 / 1.0)
        self.assertAlmostEqual(metrics["MRR@1"], 1.0)
        self.assertAlmostEqual(metrics["MAP@1"], 1.0)
        self.assertAlmostEqual(metrics["nDCG@1"], 3.0 / 7.0)

        self.assertAlmostEqual(metrics["HitRate@3"], 1.0)
        self.assertAlmostEqual(metrics["Recall@3"], 2.0 / 3.0)
        self.assertAlmostEqual(metrics["Precision@3"], 2.0 / 3.0)
        self.assertAlmostEqual(metrics["MRR@3"], 1.0)
        self.assertAlmostEqual(metrics["MAP@3"], 5.0 / 9.0)

        self.assertAlmostEqual(metrics["Recall@5"], 1.0)
        self.assertAlmostEqual(metrics["Precision@5"], 3.0 / 5.0)
        self.assertAlmostEqual(metrics["MAP@5"], 34.0 / 45.0)

        self.assertAlmostEqual(metrics["Recall@10"], 1.0)
        self.assertAlmostEqual(metrics["Precision@10"], 3.0 / 10.0)
        self.assertAlmostEqual(metrics["MRR@10"], 1.0)
        self.assertAlmostEqual(metrics["MAP@10"], 34.0 / 45.0)
        expected_dcg = 3.0 / math.log2(2) + 7.0 / math.log2(4) + 1.0 / math.log2(6)
        expected_idcg = 7.0 / math.log2(2) + 3.0 / math.log2(3) + 1.0 / math.log2(4)
        self.assertAlmostEqual(metrics["nDCG@10"], expected_dcg / expected_idcg)

    def test_duplicate_results_do_not_inflate_metrics_or_promote_later_ranks(self) -> None:
        dup_rel = ranking_metrics(["c1", "c1", "c1"], {"c1"}, {"c1": 3}, cutoffs=(1, 3))
        self.assertAlmostEqual(dup_rel["Recall@3"], 1.0)
        self.assertAlmostEqual(dup_rel["Precision@3"], 1.0 / 3.0)
        self.assertAlmostEqual(dup_rel["MAP@3"], 1.0)
        self.assertAlmostEqual(dup_rel["nDCG@3"], 1.0)

        dup_irrel = ranking_metrics(["x1", "x1", "c1"], {"c1"}, {"c1": 2}, cutoffs=(1, 2, 3))
        self.assertAlmostEqual(dup_irrel["HitRate@2"], 0.0)
        self.assertAlmostEqual(dup_irrel["Recall@2"], 0.0)
        self.assertAlmostEqual(dup_irrel["MRR@2"], 0.0)
        self.assertAlmostEqual(dup_irrel["HitRate@3"], 1.0)
        self.assertAlmostEqual(dup_irrel["MRR@3"], 1.0 / 3.0)

    def test_partial_graded_relevance_and_invalid_grades(self) -> None:
        m = ranking_metrics(["c2", "c1"], {"c1", "c2"}, {"c1": 3}, cutoffs=(2,))
        expected_dcg = (2**1 - 1) / math.log2(2) + (2**3 - 1) / math.log2(3)
        expected_idcg = (2**3 - 1) / math.log2(2) + (2**1 - 1) / math.log2(3)
        self.assertAlmostEqual(m["nDCG@2"], expected_dcg / expected_idcg)

        with self.assertRaises(ValueError):
            ranking_metrics(["c1"], {"c1"}, {"c1": True})  # type: ignore[dict-item]
        with self.assertRaises(ValueError):
            ranking_metrics(["c1"], {"c1"}, {"c1": 4})
        with self.assertRaises(ValueError):
            dcg(["c1"], {"c1": -1}, 5)
        with self.assertRaises(ValueError):
            average_precision(["c1"], {"c1"}, 0)

    def test_empty_rankings_and_evaluate_rankings_abstention_exclusion(self) -> None:
        empty_res = ranking_metrics([], {"c1"}, {"c1": 2}, cutoffs=(1, 5))
        self.assertEqual(empty_res["HitRate@1"], 0.0)
        self.assertEqual(empty_res["nDCG@5"], 0.0)

        empty_rel = ranking_metrics(["c1"], set(), {}, cutoffs=(1, 5))
        self.assertEqual(empty_rel["Recall@5"], 0.0)
        self.assertEqual(empty_rel["nDCG@5"], 0.0)

        gold = {
            "What is Vata?": {"id": "q1", "query": "What is Vata?", "expected_chunk_ids": ["c1"], "should_abstain": False},
            "What is Pitta?": {"id": "q2", "query": "What is Pitta?", "expected_chunk_ids": ["c2"], "should_abstain": False},
            "mRNA vaccine in Sushruta?": {
                "id": "q_abs",
                "query": "mRNA vaccine in Sushruta?",
                "expected_chunk_ids": [],
                "should_abstain": True,
            },
        }
        rankings = {
            "What is Vata?": ["c1", "c9"],
            "What is Pitta?": ["c8", "c2"],
            "mRNA vaccine in Sushruta?": [],
        }
        summary, details = evaluate_rankings(rankings, gold, cutoffs=(1, 5))
        self.assertEqual(set(details.keys()), {"What is Vata?", "What is Pitta?"})
        self.assertAlmostEqual(summary["HitRate@1"], 0.5)
        self.assertAlmostEqual(summary["Recall@5"], 1.0)
        self.assertAlmostEqual(summary["MRR@5"], 0.75)


class TestStageSpecificPipelineAndEvaluator(unittest.TestCase):
    def setUp(self) -> None:
        self.settings = Settings(
            candidate_k=10,
            final_k=5,
            reranker_max_candidates=10,
            max_rewrite_attempts=0,
            ambiguous_additional_k=5,
            noise_filter_enabled=True,
        )
        self.c_dense = RetrievalResult("c_dense", "doc1", "Vata dosha has ruksha and laghu gunas.", 0.95, {"title": "Doc 1", "file_name": "doc1.jsonl", "language": "English"})
        self.c_bm25 = RetrievalResult("c_bm25", "doc2", "Pitta digestion and metabolic transformation.", 12.5, {"title": "Doc 2", "file_name": "doc2.jsonl", "language": "English"})
        self.c_both = RetrievalResult("c_both", "doc3", "Agni is the digestive fire in Ayurveda.", 0.85, {"title": "Doc 3", "file_name": "doc3.jsonl", "language": "English"})
        self.c_rerank_noisy = RetrievalResult(
            "c_rerank_noisy",
            "doc4",
            "Home\nLogin\nRegister\nPrivacy Policy\nCookie Consent Accept All Manage Preferences",
            0.70,
            {"title": "Menu", "file_name": "menu.jsonl", "language": "English"},
        )
        self.c_final = RetrievalResult(
            "c_final",
            "doc5",
            "Agni in Ayurveda governs digestion, metabolism, and transformation of dhatus.",
            0.65,
            {"title": "Classical Agni", "file_name": "agni.jsonl", "language": "English"},
        )

        dense_store = {
            self.settings.qdrant_collection_english: [self.c_dense, self.c_both, self.c_rerank_noisy, self.c_final],
            self.settings.qdrant_collection_sanskrit: [],
            self.settings.qdrant_collection_other: [],
        }
        sparse_store = {
            self.settings.elasticsearch_index_english: [self.c_bm25, self.c_both, self.c_final],
            self.settings.elasticsearch_index_sanskrit: [],
            self.settings.elasticsearch_index_other: [],
        }
        reranker_scores = {
            "c_rerank_noisy": 0.95,
            "c_final": 0.88,
            "c_both": 0.72,
            "c_bm25": 0.25,
            "c_dense": 0.20,
        }
        self.retriever = Retriever(
            dense_retriever=_FakeDenseRetriever(dense_store),
            sparse_retriever=_FakeSparseRetriever(sparse_store),
            reranker=_FakeReranker(reranker_scores),
            crag_evaluator=CRAGEvaluator(0.65, 0.35),
            query_processor=QueryProcessor(),
            query_expander=QueryExpander([OriginalQueryProvider(), AyurvedaTerminologyProvider()], max_variants=1),
            query_rewriter=QueryRewriter(llm=None),
            domain_classifier=DomainClassifier(llm=None),
            context_refiner=ContextRefiner(near_duplicate_threshold=0.85, relative_reranker_floor=0.5),
            settings=self.settings,
            noise_filter=WebNoiseFilter(enabled=True, dry_run=False),
        )

    def test_stages_produce_distinct_stage_specific_rankings(self) -> None:
        query = "What is the role of Agni in digestion in Ayurveda?"
        r_dense = self.retriever.retrieve(query, stage="dense", k=5)
        r_bm25 = self.retriever.retrieve(query, stage="bm25", k=5)
        r_rrf = self.retriever.retrieve(query, stage="rrf", k=5)
        r_reranked = self.retriever.retrieve(query, stage="reranked", k=5)
        r_final = self.retriever.retrieve(query, stage="final", k=5)

        dense_ids = [r.chunk_id for r in r_dense.results]
        bm25_ids = [r.chunk_id for r in r_bm25.results]
        rrf_ids = [r.chunk_id for r in r_rrf.results]
        reranked_ids = [r.chunk_id for r in r_reranked.results]
        final_ids = [r.chunk_id for r in r_final.results]

        self.assertEqual(dense_ids[0], "c_dense")
        self.assertEqual(bm25_ids[0], "c_bm25")
        self.assertEqual(rrf_ids[0], "c_both")
        # reranked is post noise-filter and concept-disambiguation, so the
        # navigation-only candidate is intentionally absent from this stage.
        self.assertEqual(reranked_ids[0], "c_final")
        self.assertEqual(final_ids, ["c_final", "c_both"])

        with self.assertRaises(ValueError):
            self.retriever.retrieve(query, stage="nonexistent_stage")

    def test_evaluator_across_all_stages_and_abstention(self) -> None:
        gold = [
            {
                "id": "q_agni",
                "query": "What is the role of Agni in digestion in Ayurveda?",
                "language": "english",
                "expected_chunk_ids": ["c_final"],
                "should_abstain": False,
            },
            {
                "id": "q_out",
                "query": "What is the stock market price of Bitcoin today?",
                "language": "english",
                "expected_chunk_ids": [],
                "expected_behavior": "out_of_scope",
                "should_abstain": True,
            },
        ]
        evaluator = RetrievalEvaluator(self.retriever)
        stage_reports = evaluator.evaluate_stages(gold, stages=STAGES, k=5)
        self.assertEqual(set(stage_reports.keys()), set(STAGES))
        self.assertAlmostEqual(stage_reports["dense"]["summary"]["MRR@10"], 0.25)
        self.assertAlmostEqual(stage_reports["bm25"]["summary"]["MRR@10"], 1.0 / 3.0)
        self.assertAlmostEqual(stage_reports["reranked"]["summary"]["MRR@10"], 1.0)
        self.assertAlmostEqual(stage_reports["final"]["summary"]["MRR@10"], 1.0)
        self.assertEqual(stage_reports["final"]["rows"][0]["source_file"], "agni.jsonl")

        abstention_report = evaluator.evaluate_abstention(gold, k=5)
        self.assertEqual(abstention_report["evaluated_queries"], 2)
        self.assertEqual(abstention_report["correct_outcomes"], 2)
        self.assertEqual(abstention_report["incorrect_outcomes"], 0)
        self.assertAlmostEqual(abstention_report["behavior_accuracy"], 1.0)


class TestPoolingAndHumanReviewValidation(unittest.TestCase):
    def test_pool_candidates_deduplicates_without_confusing_stage_ranks(self) -> None:
        c1_dense = RetrievalResult("c1", "d1", "Passage 1", 0.91, {"title": "T1", "file_name": "f1.jsonl"})
        c1_dense_dup = RetrievalResult("c1", "d1", "Passage 1", 0.40, {"title": "T1", "file_name": "f1.jsonl"})
        c2_dense = RetrievalResult("c2", "d2", "Passage 2", 0.80, {"title": "T2", "file_name": "f2.jsonl"})
        c2_bm25 = RetrievalResult("c2", "d2", "Passage 2", 14.2, {"title": "T2", "file_name": "f2.jsonl"})
        c1_bm25 = RetrievalResult("c1", "d1", "Passage 1", 9.5, {"title": "T1", "file_name": "f1.jsonl"})

        query_row = {"id": "q1", "query": "What is Agni?", "language": "english", "should_abstain": False}
        pooled = pool_candidates(query_row, {"dense": [c1_dense, c1_dense_dup, c2_dense], "bm25": [c2_bm25, c1_bm25]})

        self.assertEqual(pooled["query_id"], "q1")
        self.assertEqual(pooled["completion_status"], "unreviewed")
        self.assertEqual(len(pooled["candidates"]), 2)
        by_id = {c["chunk_id"]: c for c in pooled["candidates"]}
        self.assertEqual(by_id["c1"]["stage_ranks"], {"dense": 1, "bm25": 2})
        self.assertEqual(by_id["c1"]["stage_scores"], {"dense": 0.91, "bm25": 9.5})
        self.assertIsNone(by_id["c1"]["relevance_grade"])

        with tempfile.TemporaryDirectory() as tmp:
            csv_path = Path(tmp) / "review.csv"
            write_review_csv([pooled], csv_path)
            with csv_path.open(encoding="utf-8") as handle:
                rows = list(csv.DictReader(handle))
            self.assertEqual(len(rows), 2)
            self.assertEqual(rows[0]["dense_rank"], "1")
            self.assertEqual(rows[0]["bm25_rank"], "2")

    def test_validate_reviewed_rows_and_inconsistent_additional_ids(self) -> None:
        valid_row = {
            "query_id": "q1",
            "query": "What is Agni?",
            "language": "English",
            "expected_behavior": "answerable",
            "completion_status": "complete",
            "candidates": [
                {"chunk_id": "c1", "relevance_grade": 3},
                {"chunk_id": "c2", "relevance_grade": 0},
            ],
            "additional_relevant_chunk_ids": ["c3"],
        }
        gold_rows = reviewed_rows_to_gold([valid_row])
        self.assertEqual(gold_rows[0]["relevant_chunk_ids"], ["c1", "c3"])
        self.assertEqual(gold_rows[0]["expected_chunk_ids"], ["c1", "c3"])
        self.assertEqual(gold_rows[0]["graded_relevance"], {"c1": 3, "c2": 0})

        incomplete_row = {
            "query_id": "q2",
            "query": "What is Ama?",
            "completion_status": "incomplete",
            "candidates": [
                {"chunk_id": "c1", "relevance_grade": 2},
                {"chunk_id": "c_unreviewed", "relevance_grade": None},
            ],
            "additional_relevant_chunk_ids": [],
        }
        inc_gold = reviewed_rows_to_gold([incomplete_row])
        self.assertNotIn("c_unreviewed", inc_gold[0]["graded_relevance"])

        with self.assertRaisesRegex(ValueError, "has no relevance grade"):
            validate_reviewed_rows([{**incomplete_row, "completion_status": "complete"}])

        with self.assertRaisesRegex(ValueError, "inconsistent additional_relevant_chunk_ids"):
            validate_reviewed_rows([{**valid_row, "additional_relevant_chunk_ids": ["c2"]}])

        complete, skipped = complete_answerable_gold(
            [
                gold_rows[0],
                inc_gold[0],
                {"query_id": "q_abs", "query": "Out of scope?", "should_abstain": True, "expected_chunk_ids": []},
            ]
        )
        self.assertIn("What is Agni?", complete)
        self.assertEqual(skipped["What is Ama?"], "human labels are incomplete")
        self.assertEqual(skipped["Out of scope?"], "non-ranking behavior is measured separately")


class TestAbstentionEvaluation(unittest.TestCase):
    def test_abstention_separates_retrieval_failure_and_checks_language_policy(self) -> None:
        rows = [
            {"id": "q_ans", "query": "What is Vata?", "language": "english", "should_abstain": False},
            {"id": "q_abs_ok", "query": "mRNA dose in Charaka?", "language": "english", "should_abstain": True},
            {"id": "q_abs_ret_fail", "query": "CRISPR in Vagbhata?", "language": "english", "should_abstain": True},
            {"id": "q_dev_lang_fail", "query": "त्रिफला के गुणाः?", "language": "devanagari_sanskrit", "should_abstain": False},
        ]
        c_hit = RetrievalResult("c1", "d1", "Vata dosha properties", 0.85, {"reranker_score": 0.85})
        outcomes = {
            "What is Vata?": RetrievalResponse(
                "What is Vata?", "what is vata?", "what is vata?", ["what is vata?"], "in_scope", [c_hit],
                CRAGEvaluation("correct", 0.85, "Supported", "supported"), {}
            ),
            "mRNA dose in Charaka?": RetrievalResponse(
                "mRNA dose in Charaka?", "mrna dose in charaka?", "mrna dose in charaka?", ["mrna dose in charaka?"],
                "in_scope", [c_hit], CRAGEvaluation("incorrect", 0.12, "Low relevance", "low_retrieval_relevance"), {}
            ),
            "CRISPR in Vagbhata?": RetrievalResponse(
                "CRISPR in Vagbhata?", "crispr in vagbhata?", "crispr in vagbhata?", ["crispr in vagbhata?"],
                "in_scope", [], CRAGEvaluation("incorrect", 0.0, "No candidates", "retrieval_failure"), {}
            ),
            "त्रिफला के गुणाः?": RetrievalResponse(
                "त्रिफला के गुणाः?", "त्रिफला के गुणाः?", "त्रिफला के गुणाः?", [],
                "unsupported_language", [], CRAGEvaluation("incorrect", 0.0, "Unsupported", "unsupported_language"),
                {"unsupported_language": True},
            ),
        }

        report = evaluate_behavior_outcomes(rows, outcomes)
        self.assertEqual(report["evaluated_queries"], 4)
        self.assertEqual(report["correct_outcomes"], 2)
        self.assertEqual(report["incorrect_outcomes"], 2)
        self.assertEqual(report["retrieval_failures"], 1)
        self.assertEqual(report["unsupported_language_outcomes"], 1)
        self.assertAlmostEqual(report["behavior_accuracy"], 0.5)

        by_id = {d["query_id"]: d for d in report["details"]}
        self.assertTrue(by_id["q_ans"]["correct"])
        self.assertTrue(by_id["q_abs_ok"]["correct"])
        self.assertFalse(by_id["q_abs_ret_fail"]["correct"])
        self.assertTrue(by_id["q_abs_ret_fail"]["retrieval_failure"])
        self.assertFalse(by_id["q_dev_lang_fail"]["correct"])
        self.assertFalse(by_id["q_dev_lang_fail"]["language_policy_preserved"])

    def test_backward_compatibility_with_application_and_grounding_helpers(self) -> None:
        grounding = evaluate_answer_grounding(
            [
                {"reference_answer": "Agni is digestive fire.", "answer_grounded": True},
                {"reference_answer": "Ama is toxin.", "answer_grounded": False},
                {"reference_answer": "", "answer_grounded": True},
            ]
        )
        self.assertEqual(grounding["reviewed_answers"], 2)
        self.assertEqual(grounding["grounded_answers"], 1)
        self.assertAlmostEqual(grounding["grounding_rate"], 0.5)
        self.assertEqual(grounding["skipped_without_human_review"], 1)

        with tempfile.TemporaryDirectory() as tmp:
            paths = write_evaluation_artifacts(
                tmp,
                stage_reports={"final": {"summary": {"Recall@5": 1.0, "MRR@10": 1.0, "nDCG@10": 1.0}, "per_query": {"q1": {"Recall@5": 1.0}}, "rows": []}},
                abstention_report={"evaluated_queries": 1, "correct_outcomes": 1, "incorrect_outcomes": 0, "behavior_accuracy": 1.0, "details": []},
                run_metadata={"timestamp": "2026-10-18T00:00:00Z", "status": "completed", "dataset_path": "gold.jsonl", "total_queries": 1, "answerable_queries": 1, "abstention_queries": 0, "cutoffs": [1, 3, 5, 10], "stages": ["final"], "errors": []},
            )
            for path_str in paths.values():
                if path_str:
                    self.assertTrue(Path(path_str).exists())


if __name__ == "__main__":
    unittest.main()
