"""Composable, bounded query expansion for retrieval (never answer generation)."""

from __future__ import annotations

from collections.abc import Callable, Iterable
from dataclasses import dataclass
import json
from pathlib import Path
import re
from typing import Any, Protocol

from .llm.qwen_openrouter import QwenOpenRouterProvider
from .query_processor import ProcessedQuery

ExpansionProvider = Callable[[ProcessedQuery], Iterable[str]]


class SupportsExpansion(Protocol):
    name: str

    def expand(self, processed_query: ProcessedQuery) -> Iterable[str]: ...


@dataclass(frozen=True)
class ExpansionResult:
    variants: list[str]
    provider_info: list[dict[str, Any]]


class OriginalQueryProvider:
    """Explicit marker; QueryExpander itself retains the original query."""

    name = "original"

    def expand(self, processed_query: ProcessedQuery) -> Iterable[str]:
        return ()


class TranslationExpansionProvider:
    """Optional adapter around an application-provided translation function."""

    name = "translation"

    def __init__(self, translator: Callable[[ProcessedQuery], Iterable[str]]):
        self.translator = translator

    def expand(self, processed_query: ProcessedQuery) -> Iterable[str]:
        return self.translator(processed_query)


class AyurvedaTerminologyProvider:
    """Generate variants only from an externally supplied, reviewable mapping."""

    name = "ayurveda_terminology"

    def __init__(self, terminology: dict[str, Iterable[str]] | None = None, *, resource_path: str | Path | None = None, max_variants: int = 2):
        if terminology is None and resource_path is not None:
            terminology = _load_json_terminology(Path(resource_path))
        self.terminology = {
            str(source).casefold(): tuple(str(term).strip() for term in targets if str(term).strip())
            for source, targets in (terminology or {}).items()
            if isinstance(targets, (list, tuple, set))
        }
        self.max_variants = max(0, max_variants)

    @classmethod
    def from_default_resource(cls, *, max_variants: int = 2) -> "AyurvedaTerminologyProvider":
        return cls(resource_path=Path(__file__).parent / "data" / "ayurveda_terminology.json", max_variants=max_variants)

    def expand(self, processed_query: ProcessedQuery) -> Iterable[str]:
        query = processed_query.normalized_query
        variants: list[str] = []
        for source, targets in self.terminology.items():
            if not re.search(r"(?<!\w)" + re.escape(source) + r"(?!\w)", query):
                continue
            for target in targets:
                variants.append(re.sub(r"(?<!\w)" + re.escape(source) + r"(?!\w)", target, query))
                if len(_unique_variants(variants)) >= self.max_variants:
                    return _unique_variants(variants)[: self.max_variants]
        return _unique_variants(variants)[: self.max_variants]


class QwenExpansionProvider:
    """Use Qwen only for concise, non-authoritative search-query alternatives."""

    name = "qwen_openrouter"

    def __init__(self, llm: QwenOpenRouterProvider, *, terminology_context: str = "", max_variants: int = 3):
        self.llm = llm
        self.terminology_context = terminology_context
        self.max_variants = max(0, max_variants)

    def expand(self, processed_query: ProcessedQuery) -> Iterable[str]:
        if self.max_variants == 0:
            return ()
        prompt = (
            "Generate retrieval search queries for an Ayurveda knowledge-base. You are generating queries, not answers. "
            "Preserve the user's intent. Return a JSON array containing at most " + str(self.max_variants) +
            " concise query strings. Prefer only terminology grounded in the supplied terminology context. "
            "Do not invent medical facts or unsupported Ayurvedic terms. User query: " + repr(processed_query.normalized_query) +
            "\nTerminology context: " + (self.terminology_context or "(none supplied)")
        )
        return _parse_query_list(self.llm.complete(prompt), self.max_variants)


class QueryExpander:
    def __init__(self, providers: Iterable[ExpansionProvider | SupportsExpansion] | None = None, *, max_variants: int = 4):
        if max_variants < 1:
            raise ValueError("max_variants must include the original query and be at least 1")
        if providers is None:
            # Translation remains opt-in because it depends on the application's language policy.
            terminology = AyurvedaTerminologyProvider.from_default_resource(max_variants=1)
            context = "; ".join(f"{term} -> {', '.join(targets)}" for term, targets in terminology.terminology.items())
            providers = [terminology, QwenExpansionProvider(QwenOpenRouterProvider(), terminology_context=context, max_variants=3)]
        self.providers = list(providers)
        self.max_variants = max_variants

    def expand(self, processed_query: ProcessedQuery) -> list[str]:
        return self.expand_with_metadata(processed_query).variants

    def expand_with_metadata(self, processed_query: ProcessedQuery) -> ExpansionResult:
        """Always retain the normalized original and isolate provider failures."""
        variants = [processed_query.normalized_query]
        provider_info: list[dict[str, Any]] = [{"provider": "original", "generated": 1}]
        for provider in self.providers:
            provider_name = getattr(provider, "name", getattr(provider, "__name__", provider.__class__.__name__))
            try:
                generated = provider.expand(processed_query) if hasattr(provider, "expand") else provider(processed_query)
                before = len(variants)
                variants = _unique_variants([*variants, *(generated or [])])[: self.max_variants]
                provider_info.append({"provider": provider_name, "generated": len(variants) - before})
            except Exception as exc:
                provider_info.append({"provider": provider_name, "generated": 0, "error": type(exc).__name__})
            if len(variants) >= self.max_variants:
                break
        return ExpansionResult(variants, provider_info)


def _load_json_terminology(path: Path) -> dict[str, Iterable[str]]:
    try:
        loaded = json.loads(path.read_text(encoding="utf-8"))
        return loaded if isinstance(loaded, dict) else {}
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        return {}


def _parse_query_list(value: str | None, maximum: int) -> list[str]:
    if not value:
        return []
    try:
        parsed = json.loads(value)
        if isinstance(parsed, dict):
            parsed = parsed.get("queries", parsed.get("variants", []))
        if isinstance(parsed, list):
            return _unique_variants(item.strip() for item in parsed if isinstance(item, str) and item.strip())[:maximum]
    except json.JSONDecodeError:
        pass
    lines = (re.sub(r"^\s*(?:[-*]|\d+[.)])\s*", "", line).strip() for line in value.splitlines())
    return _unique_variants(line.strip(' "') for line in lines if line.strip())[:maximum]


def _unique_variants(variants: Iterable[str]) -> list[str]:
    unique: list[str] = []
    seen: set[str] = set()
    for variant in variants:
        if not isinstance(variant, str) or not variant.strip():
            continue
        clean = variant.strip()
        if clean.casefold() not in seen:
            seen.add(clean.casefold())
            unique.append(clean)
    return unique
