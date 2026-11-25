"""Read-only quality audit for the pre-chunked embedding dataset.

The checks in this module deliberately produce review candidates, not automatic
corrections.  In particular, a title/text result only says that a reviewer may
want to inspect the chunk; it is not evidence that the source metadata is wrong.
"""
from __future__ import annotations

import argparse
import json
import re
from collections import Counter
from pathlib import Path
from typing import Any, Iterable


URL_PATTERN = re.compile(r"(?:https?://|www\.)[^\s<>]+", re.IGNORECASE)
EMAIL_PATTERN = re.compile(r"\b[\w.+-]+@[\w.-]+\.[a-z]{2,}\b", re.IGNORECASE)
WORD_PATTERN = re.compile(r"[A-Za-z][A-Za-z'-]{2,}")
NUMBERED_ITEM_PATTERN = re.compile(r"(?:^|\s)\d{1,3}[.)]\s+[A-Z]")
HEADING_PATTERN = re.compile(r"(?:^|\s)(?:chapter|section|part|appendix)\s+(?:[ivxlcdm]+|\d+)[.: -]", re.IGNORECASE)
PAGE_MARKER_PATTERN = re.compile(r"\b(?:page\s+\d+|previous\s+page|next\s+page)\b", re.IGNORECASE)

NAV_TERMS = (
    "home", "menu", "navigation", "search", "skip to content", "back to top",
    "browse", "sign in", "log in", "register", "read more", "site map",
)
FOOTER_TERMS = (
    "all rights reserved", "copyright", "privacy policy", "terms of use",
    "cookie policy", "subscribe", "follow us", "contact us", "powered by",
    "newsletter", "©",
)
BOILERPLATE_TERMS = NAV_TERMS + FOOTER_TERMS + (
    "accept cookies", "share this", "print this page", "loading...",
)
TITLE_STOPWORDS = {
    "the", "and", "for", "with", "from", "into", "book", "volume", "part",
    "chapter", "edition", "text", "work", "works", "selected", "complete",
}


def _normalise(value: Any) -> str:
    return " ".join(str(value or "").lower().split())


def _count_terms(text: str, terms: Iterable[str]) -> list[str]:
    lower = text.lower()
    return [term for term in terms if term in lower]


def _text_preview(text: str, limit: int = 360) -> str:
    text = " ".join(text.split())
    return text if len(text) <= limit else f"{text[:limit - 1]}…"


def _title_terms(title: str) -> set[str]:
    return {
        token.lower() for token in WORD_PATTERN.findall(title)
        if len(token) >= 4 and token.lower() not in TITLE_STOPWORDS
    }


def audit_record(record: dict[str, Any]) -> list[str]:
    """Return conservative, human-readable reasons why one row merits review."""
    text = str(record.get("text") or "").strip()
    lowered = text.lower()
    reasons: list[str] = []

    missing = [field for field in ("title", "file_name", "page_number") if record.get(field) in (None, "")]
    reasons.extend(f"missing_metadata:{field}" for field in missing)

    # Navigation/footer labels require corroborating signals so a single common
    # word such as "home" or "copyright" does not flag a scholarly passage.
    urls = URL_PATTERN.findall(text)
    nav_terms = _count_terms(text, NAV_TERMS)
    footer_terms = _count_terms(text, FOOTER_TERMS)
    numbered_items = len(NUMBERED_ITEM_PATTERN.findall(text))
    heading_markers = len(HEADING_PATTERN.findall(text))
    page_markers = len(PAGE_MARKER_PATTERN.findall(text))
    nav_signals = sum((bool(urls), len(nav_terms) >= 2, numbered_items >= 4, heading_markers >= 3, page_markers >= 2))
    footer_signals = sum((len(footer_terms) >= 2, bool(EMAIL_PATTERN.search(text)), bool(urls), page_markers >= 2))
    if nav_signals >= 2:
        reasons.append("navigation_contamination:multiple_navigation_signals")
    if footer_signals >= 2 and (footer_terms or EMAIL_PATTERN.search(text)):
        reasons.append("footer_contamination:multiple_footer_signals")

    boilerplate_hits = _count_terms(text, BOILERPLATE_TERMS)
    boilerplate_chars = sum(len(term) for term in boilerplate_hits)
    if text and len(text) < 120:
        reasons.append("short_or_boilerplate:unusually_short_text")
    if text and len(boilerplate_hits) >= 2 and boilerplate_chars / max(len(text), 1) >= 0.18:
        reasons.append("short_or_boilerplate:mostly_boilerplate")

    # Concatenation is a candidate only when a chunk mixes a web-shell signature
    # with substantial prose or contains several independent structural breaks.
    prose_words = len(WORD_PATTERN.findall(text))
    structural_breaks = sum((bool(urls), numbered_items >= 4, heading_markers >= 3, page_markers >= 2, len(footer_terms) >= 2))
    if (bool(urls) and prose_words >= 90 and (len(nav_terms) >= 1 or len(footer_terms) >= 1)) or structural_breaks >= 3:
        reasons.append("possible_concatenated_content:multiple_unrelated_structure_signals")

    # A zero title-word overlap is only a manual-review candidate for a
    # substantive, non-web-shell chunk.  Titles often describe a text without
    # repeating its exact words, so this intentionally does not assert a defect.
    title = str(record.get("title") or "").strip()
    title_words = _title_terms(title)
    text_tokens = WORD_PATTERN.findall(text)
    text_words = {word.lower() for word in text_tokens}
    if (
        len(title_words) >= 2
        and len(text_tokens) >= 70
        and not urls
        and not nav_terms
        and not footer_terms
        and not (title_words & text_words)
    ):
        reasons.append("title_content_mismatch_candidate:no_distinctive_title_terms_in_substantive_text")
    return reasons


def _issue_category(reason: str) -> str:
    return reason.split(":", 1)[0]


def audit_jsonl(input_path: str | Path) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Audit every parseable JSON object in *input_path* without changing it."""
    path = Path(input_path)
    category_counts: Counter[str] = Counter()
    reason_counts: Counter[str] = Counter()
    missing_field_counts: Counter[str] = Counter()
    suspicious: list[dict[str, Any]] = []
    total_records = 0
    parse_errors: list[str] = []

    with path.open("r", encoding="utf-8") as source:
        for line_number, line in enumerate(source, start=1):
            if not line.strip():
                continue
            try:
                record = json.loads(line)
            except json.JSONDecodeError as error:
                parse_errors.append(f"line {line_number}: {error.msg}")
                continue
            if not isinstance(record, dict):
                parse_errors.append(f"line {line_number}: expected a JSON object")
                continue
            total_records += 1
            reasons = audit_record(record)
            if not reasons:
                continue
            categories = {_issue_category(reason) for reason in reasons}
            category_counts.update(categories)
            reason_counts.update(reasons)
            missing_field_counts.update(reason.rsplit(":", 1)[1] for reason in reasons if reason.startswith("missing_metadata:"))
            suspicious.append({
                "chunk_id": record.get("chunk_id"),
                "document_id": record.get("document_id"),
                "title": record.get("title"),
                "issue_reasons": reasons,
                "text_preview": _text_preview(str(record.get("text") or "")),
                "source_line": line_number,
            })

    report = {
        "input_path": str(path),
        "read_only": True,
        "total_records_scanned": total_records,
        "flagged_records": len(suspicious),
        "issue_category_counts": dict(sorted(category_counts.items())),
        "issue_reason_counts": dict(sorted(reason_counts.items())),
        "missing_metadata_field_counts": dict(sorted(missing_field_counts.items())),
        "parse_errors": parse_errors,
    }
    return report, suspicious


def write_report(output_path: str | Path, suspicious: list[dict[str, Any]]) -> None:
    """Write review candidates only; this never changes the source JSONL."""
    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as destination:
        for row in suspicious:
            destination.write(json.dumps(row, ensure_ascii=False) + "\n")


def main() -> None:
    parser = argparse.ArgumentParser(description="Read-only quality audit for a JSONL chunk dataset.")
    parser.add_argument("--input", default="data/final_jsonl/final_embedding_data.jsonl")
    parser.add_argument("--output", default="data/final_jsonl/final_embedding_data_quality_audit.jsonl")
    parser.add_argument("--summary", default="data/final_jsonl/final_embedding_data_quality_audit_summary.json")
    args = parser.parse_args()

    report, suspicious = audit_jsonl(args.input)
    write_report(args.output, suspicious)
    Path(args.summary).write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))
    print(f"Wrote {len(suspicious)} review candidates to {args.output}")


if __name__ == "__main__":
    main()
