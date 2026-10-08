"""JSONL evaluation dataset loading."""
from __future__ import annotations

import json
from pathlib import Path


# Load a JSONL file while ignoring blank lines.
def load_jsonl(path: str | Path) -> list[dict]:
    return [json.loads(line) for line in Path(path).read_text(encoding="utf-8").splitlines() if line.strip()]


# Load gold labels keyed by query text.
def load_gold(path: str | Path) -> dict[str, dict]:
    return {row["query"]: row for row in load_jsonl(path) if row.get("query")}
