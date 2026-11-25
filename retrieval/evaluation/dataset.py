"""JSONL evaluation dataset loading."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any


# Load a JSONL file while ignoring blank lines.
def load_jsonl(path: str | Path) -> list[dict]:
    rows = []
    for line_number, line in enumerate(Path(path).read_text(encoding="utf-8").split("\n"), 1):
        if not line.strip():
            continue
        try:
            row = json.loads(line)
        except json.JSONDecodeError as error:
            raise ValueError(f"line {line_number}: malformed JSON") from error
        if not isinstance(row, dict):
            raise ValueError(f"line {line_number}: expected a JSON object")
        rows.append(row)
    return rows


def adapt_gold_record(row: dict[str, Any]) -> dict[str, Any]:
    """Map the source gold schema to evaluator labels without dropping source fields."""
    if not isinstance(row, dict):
        raise ValueError("gold record must be an object")
    query_id = row.get("id", row.get("query_id"))
    query = row.get("query")
    if not isinstance(query_id, str) or not query_id.strip():
        raise ValueError("gold record requires a non-empty id")
    if not isinstance(query, str) or not query.strip():
        raise ValueError(f"gold record {query_id} requires a non-empty query")
    if "expected_chunk_ids" not in row or not isinstance(row["expected_chunk_ids"], list):
        raise ValueError(f"gold record {query_id} is missing relevance labels")
    should_abstain = row.get("should_abstain", not bool(row["expected_chunk_ids"]))
    if not isinstance(should_abstain, bool):
        raise ValueError(f"gold record {query_id} requires boolean should_abstain")
    expected = row["expected_chunk_ids"]
    if any(not isinstance(value, str) or not value.strip() for value in expected) or len(expected) != len(set(expected)):
        raise ValueError(f"gold record {query_id} has invalid expected_chunk_ids")
    if should_abstain and expected:
        raise ValueError(f"abstention record {query_id} must not contain relevant chunks")
    if not should_abstain and not expected:
        raise ValueError(f"gold record {query_id} has empty relevance labels")
    behavior = row.get("expected_behavior")
    if behavior is None:
        behavior = "unanswerable" if should_abstain else "answerable"
    if behavior not in {"answerable", "unanswerable", "out_of_scope"}:
        raise ValueError(f"gold record {query_id} has invalid expected_behavior: {behavior!r}")
    if behavior == "answerable" and should_abstain or behavior in {"unanswerable", "out_of_scope"} and not should_abstain:
        raise ValueError(f"gold record {query_id} has inconsistent should_abstain and expected_behavior labels")
    grades = row.get("graded_relevance")
    if grades is not None:
        if not isinstance(grades, dict):
            raise ValueError(f"gold record {query_id} graded_relevance must be an object")
        for chunk_id, grade in grades.items():
            if not isinstance(chunk_id, str) or isinstance(grade, bool) or not isinstance(grade, int) or grade not in (0, 1, 2, 3):
                raise ValueError(f"gold record {query_id} has invalid relevance grade; use integer 0, 1, 2, or 3")
            if chunk_id in expected and grade == 0:
                raise ValueError(f"gold record {query_id} marks an expected relevant chunk with grade 0")
    adapted = dict(row)
    adapted.update({
        "id": query_id,
        "query_id": query_id,
        "expected_chunk_ids": list(expected),
        "relevant_chunk_ids": list(expected),
        "graded_relevance": dict(grades or {chunk_id: 1 for chunk_id in expected}),
        "should_abstain": should_abstain,
        "expected_behavior": behavior,
    })
    return adapted


# Load gold labels keyed by query text.
def load_gold(path: str | Path) -> dict[str, dict]:
    result, ids = {}, set()
    for row in load_jsonl(path):
        adapted = adapt_gold_record(row)
        if adapted["id"] in ids:
            raise ValueError(f"Duplicate query ID in gold dataset: {adapted['id']}")
        if adapted["query"] in result:
            raise ValueError(f"Duplicate query in gold dataset: {adapted['query']}")
        ids.add(adapted["id"])
        result[adapted["query"]] = adapted
    return result


# Load query records while preserving identifiers and categories for reports.
def load_queries(path: str | Path) -> list[dict]:
    return [row for row in load_jsonl(path) if row.get("query")]


def validate_gold_dataset(gold_path: str | Path, corpus_path: str | Path) -> dict[str, Any]:
    raw = load_jsonl(gold_path)
    adapted = [adapt_gold_record(row) for row in raw]
    ids = [row["id"] for row in adapted]
    queries = [row["query"] for row in adapted]
    corpus = {}
    for line_number, row in enumerate(load_jsonl(corpus_path), 1):
        chunk_id = row.get("chunk_id")
        if chunk_id:
            corpus[chunk_id] = {**row, "_corpus_line": line_number}
    missing = sorted({chunk for row in adapted for chunk in row["relevant_chunk_ids"] if chunk not in corpus})
    passages = []
    manual_review_flags = []
    for row in adapted:
        for chunk_id in row["relevant_chunk_ids"]:
            passage = corpus.get(chunk_id)
            if passage:
                passage_record = {"query_id": row["id"], "query": row["query"], "chunk_id": chunk_id,
                                 "document_id": passage.get("document_id"),
                                 "language": row.get("language"), "expected_topics": row.get("expected_topics", []),
                                 "relevant_source_titles": row.get("relevant_source_titles", []),
                                 "title": passage.get("title"), "file_name": passage.get("file_name") or passage.get("source_file"),
                                 "author": passage.get("author"), "source_file": passage.get("source_file"),
                                 "page_number": passage.get("page_number"), "chapter": passage.get("chapter"),
                                 "section": passage.get("section"), "language_metadata": passage.get("language"),
                                 "text": passage.get("text", ""), "corpus_line": passage.get("_corpus_line"),
                                 "corpus_metadata": {key: value for key, value in passage.items() if key not in {"text", "_corpus_line"}}}
                reasons = []
                text = passage_record["text"]
                normalized = " ".join(text.casefold().split())
                toc_signals = sum(marker in normalized for marker in ("table of contents", "contents\n", "chapter 1", "chapter 2", "index", "page "))
                boilerplate = sum(marker in normalized for marker in ("home", "login", "register", "privacy policy", "cookie consent", "all rights reserved"))
                if toc_signals >= 3:
                    reasons.append("possible_toc_or_index")
                if boilerplate >= 2:
                    reasons.append("possible_web_boilerplate")
                topics = [topic for topic in row.get("expected_topics", []) if isinstance(topic, str) and topic.strip()]
                topic_terms = {token.casefold() for topic in topics for token in topic.split() if len(token) > 3}
                passage_terms = set(normalized.split())
                if row.get("language") == "english" and topic_terms and not any(any(term in word or word in term for word in passage_terms) for term in topic_terms):
                    reasons.append("expected_topics_have_no_text_overlap")
                title_terms = set(str(passage_record["title"] or "").casefold().split())
                topic_in_passage = any(any(term in word or word in term for word in passage_terms) for term in topic_terms)
                topic_in_title = any(any(term in word or word in term for word in title_terms) for term in topic_terms)
                if row.get("language") == "romanized_sanskrit" and topic_terms and topic_in_passage and not topic_in_title:
                    reasons.append("expected_topic_present_in_passage_but_not_source_title")
                if row.get("relevant_source_titles") and passage_record["title"] and not any(
                    expected.casefold() in str(passage_record["title"]).casefold()
                    or str(passage_record["title"]).casefold() in expected.casefold()
                    for expected in row["relevant_source_titles"] if isinstance(expected, str)
                ):
                    reasons.append("expected_source_title_mismatch_candidate")
                passage_record["manual_review_flags"] = reasons
                passages.append(passage_record)
                if reasons:
                    manual_review_flags.append({**passage_record, "text": passage_record["text"][:1200]})
    return {"parsed_records": len(raw), "corpus_records": len(corpus), "matched_expected_chunks": len({chunk for row in adapted for chunk in row["relevant_chunk_ids"] if chunk in corpus}),
            "parse_errors": [], "answerable_queries": sum(not row["should_abstain"] for row in adapted),
            "abstention_queries": sum(row["should_abstain"] for row in adapted), "unique_ids": len(set(ids)),
            "unique_queries": len(set(queries)), "missing_corpus_chunks": missing, "abstention_inconsistencies": [],
            "expected_passages": passages, "manual_review_flags": manual_review_flags}
