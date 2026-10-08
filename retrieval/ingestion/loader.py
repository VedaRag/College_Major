"""JSON and JSONL chunk-file discovery and loading."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Iterator


# Yield every supported chunk file below a dataset root.
def discover_json_files(data_dir: str | Path) -> Iterator[Path]:
    yield from sorted(path for path in Path(data_dir).rglob("*") if path.suffix.casefold() in {".json", ".jsonl"})


# Load a JSON array or JSONL objects, preserving the ingestion record shape.
def load_json_chunks(path: str | Path, errors: list[str] | None = None) -> list[dict[str, Any]]:
    source = Path(path)
    if source.suffix.casefold() == ".jsonl":
        records = []
        with source.open(encoding="utf-8") as handle:
            for line_number, line in enumerate(handle, 1):
                if not line.strip():
                    continue
                try:
                    record = json.loads(line)
                except json.JSONDecodeError as error:
                    if errors is not None:
                        errors.append(f"{source}: line {line_number}: malformed JSON ({error.msg})")
                    continue
                if not isinstance(record, dict):
                    if errors is not None:
                        errors.append(f"{source}: line {line_number}: expected a JSON object")
                    continue
                records.append(record)
        return records
    with source.open(encoding="utf-8") as handle:
        payload = json.load(handle)
    if not isinstance(payload, list):
        raise ValueError(f"{path} must contain a JSON array of chunks")
    return [record for record in payload if isinstance(record, dict)]
