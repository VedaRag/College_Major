"""Evaluate live retrieval only against the canonical, manually labelled gold set."""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from retrieval.config import Settings
from retrieval.dependencies import build_retriever
from retrieval.evaluation.dataset import adapt_gold_record, load_jsonl, validate_gold_dataset
from retrieval.evaluation.metrics import evaluate_rankings
from retrieval.evaluation.pooling import STAGES, evaluate_answer_grounding, evaluate_behavior_outcomes
from retrieval.query.processor import QueryProcessor


STAGE_MEANINGS = {
    "dense": "Combined dense-search ranking across routed collections and query variants.",
    "bm25": "Combined BM25-search ranking across routed indexes and query variants.",
    "rrf": "Reciprocal-rank-fused dense and BM25 candidates before filtering/reranking.",
    "reranked": "Cross-encoder reranking after web-noise filtering and concept disambiguation.",
    "final": "CRAG/corrective retrieval result followed by final context refinement/selection.",
}


def _versioned_destination(root: Path, timestamp: str) -> Path:
    candidate, revision = root / timestamp, 1
    while candidate.exists():
        candidate = root / f"{timestamp}-{revision}"
        revision += 1
    candidate.mkdir(parents=True)
    return candidate


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _result_row(query: str, label: dict, rank: int, result) -> dict:
    metadata = result.metadata or {}
    return {"query_id": label["id"], "query": query, "category": label.get("category"), "rank": rank,
            "chunk_id": result.chunk_id, "retrieved_score": result.score,
            "relevant": result.chunk_id in label["relevant_chunk_ids"],
            "source_file": metadata.get("source_file") or metadata.get("file_name") or metadata.get("pdf_name"),
            "title": metadata.get("title"), "language": metadata.get("language")}


def _language_detection_report(rows: list[dict]) -> dict:
    processor = QueryProcessor()
    expected_sanskrit = [row for row in rows if row.get("language") in {"romanized_sanskrit", "devanagari_sanskrit"}]
    expected_english = [row for row in rows if row.get("language") == "english"]
    rejected = [{"id": row["id"], "query": row["query"], "detected": processor.process(row["query"]).language}
                for row in expected_sanskrit if processor.process(row["query"]).language not in {"sanskrit", "sanskrit_mixed"}]
    accepted_as_sanskrit = [{"id": row["id"], "query": row["query"], "detected": processor.process(row["query"]).language}
                            for row in expected_english if processor.process(row["query"]).language in {"sanskrit", "sanskrit_mixed"}]
    negative_queries = ["अग्नि क्या है?", "आयुर्वेद का महत्व बताइए", "आयुर्वेदामध्ये अग्नीचे महत्त्व काय आहे?",
                        "अग्नि पित्त के लिए अच्छा है", "पित्त आणि वात कसे संतुलित करावे?"]
    false_acceptances = [query for query in negative_queries if processor.process(query).supported]
    return {"sanskrit_gold_queries": len(expected_sanskrit), "false_rejections": rejected,
            "false_rejection_count": len(rejected), "false_rejection_rate": len(rejected)/len(expected_sanskrit) if expected_sanskrit else None,
            "english_gold_queries": len(expected_english), "english_queries_accepted_as_sanskrit": accepted_as_sanskrit,
            "sanskrit_false_acceptances_on_hindi_marathi_negatives": false_acceptances,
            "hindi_marathi_negative_count": len(negative_queries),
            "false_acceptance_count": len(false_acceptances),
            "false_acceptance_rate": len(false_acceptances)/len(negative_queries) if negative_queries else None}


def main() -> int:
    parser = argparse.ArgumentParser(description="Measure VedaRAG retrieval against human-labelled gold JSONL.")
    parser.add_argument("--gold", default="data/evaluation/gold.jsonl")
    parser.add_argument("--corpus", default="data/final_jsonl/final_embedding_data.jsonl")
    parser.add_argument("--k", type=int, default=10, help="Ranking cutoff for reranked evaluation.")
    parser.add_argument("--candidate-k", type=int, default=50, help="Candidate cutoff for dense, BM25, and RRF.")
    parser.add_argument("--final-k", type=int, default=5, help="Final context cutoff after CRAG/refinement.")
    parser.add_argument("--stage", choices=[*STAGES, "all"], default="all")
    parser.add_argument("--report-dir", default="data/evaluation/reports")
    parser.add_argument("--validate-only", action="store_true", help="Validate labels/corpus and write every expected passage for review.")
    parser.add_argument("--smoke", action="store_true", help="Run one answerable query through selected stages; require genuine nonempty rankings.")
    args = parser.parse_args()

    if min(args.k, args.candidate_k, args.final_k) < 1:
        parser.error("--k, --candidate-k, and --final-k must all be positive")
    gold_path, corpus_path = Path(args.gold), Path(args.corpus)
    # Validate the entire source dataset before constructing any retrieval service.
    source_rows = load_jsonl(gold_path)
    canonical = [adapt_gold_record(row) for row in source_rows]
    ids = [row["id"] for row in canonical]
    queries = [row["query"] for row in canonical]
    if len(set(ids)) != len(ids):
        raise ValueError("Duplicate query ID in gold dataset")
    if len(set(queries)) != len(queries):
        raise ValueError("Duplicate query in gold dataset")
    validation = validate_gold_dataset(gold_path, corpus_path)
    if validation["missing_corpus_chunks"]:
        raise ValueError(f"Gold labels reference missing corpus chunks: {validation['missing_corpus_chunks'][:10]}")

    timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    destination = _versioned_destination(Path(args.report_dir), timestamp)
    validation_path = destination / "expected_passages_for_review.jsonl"
    with validation_path.open("w", encoding="utf-8", newline="\n") as handle:
        for record in validation["expected_passages"]:
            handle.write(json.dumps(record, ensure_ascii=False) + "\n")
    flags_path = destination / "manual_relevance_review_flags.jsonl"
    with flags_path.open("w", encoding="utf-8", newline="\n") as handle:
        for record in validation["manual_review_flags"]:
            handle.write(json.dumps(record, ensure_ascii=False) + "\n")
    language_report = _language_detection_report(canonical)
    (destination / "language_detection.json").write_text(json.dumps(language_report, ensure_ascii=False, indent=2), encoding="utf-8")
    stage_names = STAGES if args.stage == "all" else (args.stage,)
    answerable = [row for row in canonical if not row["should_abstain"]]
    smoke_mode = args.smoke
    if smoke_mode and not answerable:
        raise ValueError("Smoke mode requires at least one answerable gold query.")
    if args.validate_only:
        print(json.dumps({"status": "validated", "parsed_records": validation["parsed_records"],
                          "answerable_queries": validation["answerable_queries"],
                          "abstention_queries": validation["abstention_queries"],
                          "corpus_records": validation["corpus_records"],
                          "matched_expected_chunks": validation["matched_expected_chunks"],
                          "missing_corpus_chunks": len(validation["missing_corpus_chunks"]),
                          "expected_passages": len(validation["expected_passages"]),
                          "manual_review_flags": len(validation["manual_review_flags"]),
                          "gold_dataset_sha256": _sha256(gold_path), "corpus_sha256": _sha256(corpus_path),
                          "language_detection": language_report,
                          "expected_passage_review_file": str(validation_path), "report_directory": str(destination)}, indent=2))
        return 0

    selected_rows = answerable[:1] if smoke_mode else answerable
    if not selected_rows:
        raise ValueError("No answerable gold queries are available; ranking evaluation cannot run.")
    settings = Settings()
    config = {"stage": args.stage, "stages": list(stage_names), "smoke": smoke_mode,
              "k": args.k, "candidate_k": args.candidate_k, "final_k": args.final_k,
              "embedding_model": settings.embedding_model, "reranker_model": settings.reranker_model,
              "groq_model": settings.groq_model, "noise_filter_enabled": settings.noise_filter_enabled,
              "noise_filter_dry_run": settings.noise_filter_dry_run}
    run_metadata = {"timestamp": timestamp, "status": "running", "dataset_path": str(gold_path),
                    "dataset_sha256": _sha256(gold_path), "corpus_path": str(corpus_path),
                    "corpus_sha256": _sha256(corpus_path), "total_queries": len(canonical),
                    "answerable_queries": len(answerable), "abstention_queries": len(canonical)-len(answerable),
                    "evaluated_answerable_queries": len(selected_rows), "cutoffs": [1, 3, 5, 10, 20, 50],
                    "configuration": config, "stage_meanings": STAGE_MEANINGS,
                    "validation_counts": {key: validation[key] for key in ("parsed_records", "corpus_records", "matched_expected_chunks", "answerable_queries", "abstention_queries", "unique_ids", "unique_queries")},
                    "expected_passage_review_file": str(validation_path), "errors": []}
    run_metadata["manual_review_flags_file"] = str(flags_path)
    run_metadata["manual_review_flag_count"] = len(validation["manual_review_flags"])
    run_metadata["language_detection"] = language_report
    try:
        retriever = build_retriever(settings)
        stage_reports, stage_errors = {}, []
        for stage in stage_names:
            cutoff = args.candidate_k if stage in {"dense", "bm25", "rrf"} else args.final_k if stage == "final" else args.k
            rankings, output_rows = {}, []
            for label in selected_rows:
                query = label["query"]
                response = retriever.retrieve(query, stage=stage, k=cutoff)
                results = response.results
                if any(not getattr(result, "chunk_id", None) for result in results):
                    raise RuntimeError(f"Stage {stage} returned a result without a chunk ID.")
                rankings[query] = [result.chunk_id for result in results]
                output_rows.extend(_result_row(query, label, rank, result) for rank, result in enumerate(results, 1))
            if not any(rankings.values()):
                stage_errors.append(f"Stage {stage} returned no retrieved chunk IDs for the answerable smoke/evaluation queries.")
            summary, details = evaluate_rankings(rankings, {row["query"]: row for row in selected_rows}, (1, 3, 5, 10, 20, 50))
            if not summary:
                stage_errors.append(f"Stage {stage} produced no ranking metrics.")
            stage_reports[stage] = {"stage": stage, "meaning": STAGE_MEANINGS[stage], "timestamp": timestamp,
                                    "evaluated_queries": len(details), "summary": summary, "per_query": details, "rows": output_rows}
            (destination / f"{stage}.json").write_text(json.dumps(stage_reports[stage], ensure_ascii=False, indent=2), encoding="utf-8")
            with (destination / f"{stage}.csv").open("w", newline="", encoding="utf-8") as handle:
                fields = ["query_id", "query", "category", "rank", "chunk_id", "retrieved_score", "relevant", "source_file", "title", "language"]
                writer = csv.DictWriter(handle, fieldnames=fields)
                writer.writeheader(); writer.writerows(output_rows)
            print(f"{stage}: {len(details)} answerable queries; ranked chunks={sum(map(len, rankings.values()))}")
            for metric, value in summary.items():
                print(f"  {metric}: {value:.4f}")
        if smoke_mode and stage_errors:
            raise RuntimeError("Smoke verification failed: " + "; ".join(stage_errors))

        outcome_rows = canonical if not smoke_mode else selected_rows + [row for row in canonical if row["should_abstain"]][:1]
        behavior_outcomes = {}
        for row in outcome_rows:
            response = retriever.retrieve(row["query"], stage="final", k=args.final_k)
            if response.domain_decision == "unsupported_language":
                behavior_outcomes[row["query"]] = "unsupported_language"
            elif response.domain_decision == "out_of_scope":
                behavior_outcomes[row["query"]] = "out_of_scope"
            elif response.crag_evaluation is None or response.crag_evaluation.decision != "correct":
                behavior_outcomes[row["query"]] = "abstained"
            else:
                behavior_outcomes[row["query"]] = "answered"
        behavior = evaluate_behavior_outcomes(outcome_rows, behavior_outcomes)
        (destination / "abstention.json").write_text(json.dumps(behavior, ensure_ascii=False, indent=2), encoding="utf-8")
        grounding = evaluate_answer_grounding(canonical)
        (destination / "answer_grounding.json").write_text(json.dumps(grounding, ensure_ascii=False, indent=2), encoding="utf-8")
        if smoke_mode:
            required_files = [destination / f"{stage}.{suffix}" for stage in stage_names for suffix in ("json", "csv")]
            required_files.extend([destination / "abstention.json", destination / "answer_grounding.json"])
            missing_files = [str(path) for path in required_files if not path.is_file() or path.stat().st_size == 0]
            if missing_files:
                raise RuntimeError("Smoke verification did not create required report artifacts: " + ", ".join(missing_files))
        run_metadata["status"] = "completed" if not stage_errors else "failed"
        run_metadata["errors"] = stage_errors
        run_metadata["abstention_evaluated_queries"] = behavior["evaluated_queries"]
        run_metadata["stage_metrics_measured"] = bool(stage_reports and all(report["summary"] for report in stage_reports.values()))
        if smoke_mode and not run_metadata["stage_metrics_measured"]:
            run_metadata["status"] = "failed"
        (destination / "run.json").write_text(json.dumps(run_metadata, ensure_ascii=False, indent=2), encoding="utf-8")
        if run_metadata["status"] != "completed":
            return 2
        print(f"Reports: {destination}")
        return 0
    except Exception as error:
        message = str(error).casefold()
        network_blocker = any(term in message for term in ("socket", "connection", "network", "could not reach", "responsehandlingexception", "10013"))
        run_metadata["status"] = "blocked" if isinstance(error, (ImportError, ModuleNotFoundError, ConnectionError, TimeoutError)) or network_blocker else "failed"
        run_metadata["errors"] = [f"{type(error).__name__}: {error}"]
        (destination / "run.json").write_text(json.dumps(run_metadata, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"Evaluation did not complete: {type(error).__name__}: {error}", file=sys.stderr)
        print(f"Preflight/report artifacts: {destination}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
