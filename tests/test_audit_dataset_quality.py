import json

from scripts.audit_dataset_quality import audit_jsonl, audit_record, write_report


def test_audit_requires_multiple_navigation_or_footer_indicators():
    navigation = {"text": "https://example.org Home Menu Search 1. Intro 2. Methods 3. Notes 4. Index", "title": "Example", "file_name": "x.jsonl", "page_number": 1}
    footer = {"text": "Copyright 2025. All rights reserved. Contact us at staff@example.org.", "title": "Example", "file_name": "x.jsonl", "page_number": 1}

    assert "navigation_contamination:multiple_navigation_signals" in audit_record(navigation)
    assert "footer_contamination:multiple_footer_signals" in audit_record(footer)
    assert "navigation_contamination:multiple_navigation_signals" not in audit_record({**navigation, "text": "Home is where the heart is."})


def test_audit_marks_metadata_short_text_and_conservative_title_candidate():
    short_missing = {"chunk_id": "short", "text": "Brief note."}
    mismatch = {
        "chunk_id": "mismatch", "title": "Kundalini Tantra", "file_name": "source.jsonl", "page_number": 4,
        "text": " ".join(["Agriculture irrigation harvest soil cultivation farmers seasons produce grain village economy."] * 12),
    }

    short_reasons = audit_record(short_missing)
    assert "missing_metadata:title" in short_reasons
    assert "missing_metadata:file_name" in short_reasons
    assert "missing_metadata:page_number" in short_reasons
    assert "short_or_boilerplate:unusually_short_text" in short_reasons
    assert any(reason.startswith("title_content_mismatch_candidate:") for reason in audit_record(mismatch))


def test_audit_jsonl_scans_each_object_and_exports_only_candidates(tmp_path):
    source = tmp_path / "source.jsonl"
    source.write_text(
        json.dumps({"chunk_id": "clean", "title": "Gardening", "file_name": "x", "page_number": 1, "text": " ".join(["Gardening soil plants water sunlight and careful cultivation support healthy growth."] * 3)}) + "\n" +
        json.dumps({"chunk_id": "short", "title": "Note", "file_name": "x", "page_number": 1, "text": "Tiny."}) + "\n",
        encoding="utf-8",
    )

    report, rows = audit_jsonl(source)
    output = tmp_path / "report.jsonl"
    write_report(output, rows)

    assert report["total_records_scanned"] == 2
    assert report["flagged_records"] == 1
    exported = [json.loads(line) for line in output.read_text(encoding="utf-8").splitlines()]
    assert exported[0]["chunk_id"] == "short"
    assert "text_preview" in exported[0]
