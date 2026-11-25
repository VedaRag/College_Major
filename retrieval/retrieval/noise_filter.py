"""Conservative, local cleanup of webpage chrome in retrieved passages.

The filter never changes indexed records. It returns transient ``RetrievalResult``
copies so chunk IDs and source metadata remain authoritative for citations.
"""
from __future__ import annotations

from collections import Counter
from dataclasses import replace
import re
from typing import Iterable

from retrieval.schemas import RetrievalResult


_URL = re.compile(r"(?:https?://|www\.)", re.IGNORECASE)
_HTML_TAG = re.compile(r"</?(?:a|div|span|nav|footer|li)\b[^>]*>", re.IGNORECASE)
_WORD = re.compile(r"\w+", re.UNICODE)
_SECRET_VALUE = re.compile(
    r"(?i)\b(?:api[_ -]?key|access[_ -]?token|authorization|password|secret)\b\s*[:=]\s*(?:bearer\s+)?[^\s,;]+"
)
_PREVIEW_LIMIT = 180
_NAVIGATION = {
    "home", "about", "about us", "contact", "contact us", "login", "log in",
    "register", "sign up", "search", "menu", "main menu", "privacy policy",
    "terms of service", "terms and conditions", "skip to content", "read more",
    "subscribe", "newsletter", "all rights reserved", "copyright", "facebook",
    "instagram", "twitter", "youtube", "linkedin", "share", "suggest",
    "download free pdf", "view pdf", "download pdf", "answer: copy",
}
_COOKIE_MARKERS = ("cookie", "consent", "accept all", "manage preferences", "privacy settings")
_LANGUAGE_MARKERS = (
    "english", "हिंदी", "मराठी", "తెలుగు", "தமிழ்", "বাংলা", "অসমীয়া", "बोड़ो",
    "डोगरी", "ગુજરાતી", "ಕನ್ನಡ", "كأشُر", "कोंकणी", "संथाली", "মনিপুরি",
    "नेपाली", "ଓରିୟା", "ਪੰਜਾਬੀ", "संस्कृत", "اردو", "select language", "choose language",
    "français", "español", "deutsch",
)
_INLINE_NAVIGATION_RUN = re.compile(
    r"(?:(?:register\s*for\s*webinar|register|login|log\s*in|home|about|contact|"
    r"agriculture|health|education|social\s*welfare|energy|e-?governance|"
    r"view\s*contributor|suggest|status\s*:\s*(?:open|published)|share)\s*){2,}",
    re.IGNORECASE,
)
_AGNI_HEADER_MENU = re.compile(
    r"(?:(?:aim\s+of\s+agni|implementation|how\s+to\s+apply|other\s+initiatives\s+of\s+ccras)\s*){2,}",
    re.IGNORECASE,
)
_SCRAPER_ARTIFACTS = re.compile(
    r"(?:Download\s+Free\s+PDF\s*View\s+PDF|Download\s+Free\s+PDF|View\s+PDF|"
    r"Cite\s+error:\s*A\s+tag\s+is\s+missing\s+the\s+closing\s*\.?|"
    r"Answer:\s*Copy\s*(?:[a-z0-9.-]+\.(?:com|org|edu|net|in))?)",
    re.IGNORECASE,
)


class WebNoiseFilter:
    """Remove only high-confidence boilerplate, with optional non-mutating audit mode."""

    def __init__(self, enabled: bool = True, dry_run: bool = False):
        self.enabled, self.dry_run = enabled, dry_run

    @staticmethod
    def _language_hits(text: str) -> int:
        folded = text.casefold()
        return sum(marker.casefold() in folded for marker in _LANGUAGE_MARKERS)

    @staticmethod
    def _line_reason(line: str) -> str | None:
        normalized = " ".join(line.casefold().split())
        if not normalized:
            return None
        if normalized in _NAVIGATION:
            return "navigation_line"
        if _INLINE_NAVIGATION_RUN.fullmatch(normalized) or _AGNI_HEADER_MENU.fullmatch(normalized):
            return "navigation_line"
        if any(marker in normalized for marker in _COOKIE_MARKERS) and len(_WORD.findall(normalized)) <= 24:
            return "cookie_or_privacy"
        if WebNoiseFilter._is_pure_language_selector(line):
            return "language_selector"
        # A short source URL is still useful evidence. Only remove actual HTML
        # remnants, not ordinary links or citation lines.
        if _HTML_TAG.search(line) and len(_WORD.findall(normalized)) <= 18:
            return "html_remnant"
        return None

    @staticmethod
    def _is_pure_language_selector(text: str) -> bool:
        """Return true only when language labels account for the whole line."""
        if WebNoiseFilter._language_hits(text) < 3:
            return False
        remainder = text.casefold()
        for marker in sorted(_LANGUAGE_MARKERS, key=len, reverse=True):
            remainder = remainder.replace(marker.casefold(), " ")
        # Separators are normal in selectors; words left behind are content.
        return not _WORD.findall(remainder)

    @staticmethod
    def _remove_language_selector(text: str) -> str:
        if WebNoiseFilter._language_hits(text) < 3:
            return text
        first = min((text.casefold().find(marker.casefold()) for marker in _LANGUAGE_MARKERS if marker.casefold() in text.casefold()), default=-1)
        if first < 0:
            return text
        suffix = text[first:]
        boundary = re.search(r"(?:register|login|home|about|contact|agriculture|health|education)", suffix, re.IGNORECASE)
        if boundary is None:
            return "" if WebNoiseFilter._is_pure_language_selector(text) else text
        return text[:first] + suffix[boundary.start():]

    @classmethod
    def _clean_inline_chrome(
        cls, line: str, title: str | None, title_occurrences: int
    ) -> tuple[str, Counter[str]]:
        reasons: Counter[str] = Counter()
        cleaned = line
        if cls._language_hits(cleaned) >= 3:
            cleaned = cls._remove_language_selector(cleaned)
            reasons["language_selector"] += 1
        cleaned, count = _INLINE_NAVIGATION_RUN.subn(" ", cleaned)
        if count:
            reasons["inline_navigation_run"] += count
        cleaned, count = _AGNI_HEADER_MENU.subn(" ", cleaned)
        if count:
            reasons["navigation_header_menu"] += count
        cleaned, count = _SCRAPER_ARTIFACTS.subn(" ", cleaned)
        if count:
            reasons["scraper_artifact"] += count
        if title and title.strip() and title_occurrences >= 2:
            normalized_title = " ".join(title.casefold().split())
            normalized_line = " ".join(line.casefold().split())
            title_is_heading = normalized_line == normalized_title
            title_is_navigation_chrome = bool(
                _INLINE_NAVIGATION_RUN.search(line)
                or _AGNI_HEADER_MENU.search(line)
                or cls._language_hits(line) >= 3
            )
            # A page title in prose is not chrome. Strip it only when the
            # chunk itself repeats the title and this occurrence is a heading
            # or is embedded in independently detected navigation chrome.
            if title_is_heading or title_is_navigation_chrome:
                cleaned = re.sub(re.escape(title), " ", cleaned, flags=re.IGNORECASE)
                reasons["repeated_page_title"] += 1
        return re.sub(r"\s{2,}", " ", cleaned).strip(), reasons

    @staticmethod
    def _result_with_text(result: RetrievalResult, text: str, reasons: Counter[str]) -> RetrievalResult:
        previous = (result.metadata or {}).get("noise_filter")
        metadata = {
            **(result.metadata or {}),
            "noise_filter": {
                **(previous if isinstance(previous, dict) else {}),
                "cleaned": True,
                "reasons": dict(reasons),
            },
        }
        return replace(result, text=text, metadata=metadata)

    @staticmethod
    def _repeated_boilerplate_lines(lines: list[str]) -> set[str]:
        """Identify only repeated short *chrome*, never repeated prose or verse."""
        normalized = [" ".join(line.casefold().split()) for line in lines]
        counts = Counter(normalized)
        repeated: set[str] = set()
        for value, count in counts.items():
            if count < 2 or len(_WORD.findall(value)) > 8:
                continue
            if (
                value in _NAVIGATION
                or WebNoiseFilter._is_pure_language_selector(value)
                or bool(_HTML_TAG.search(value))
            ):
                repeated.add(value)
        return repeated

    @staticmethod
    def _preview(text: str) -> str:
        """Bound audit text and redact credential-like values before reporting it."""
        compact = " ".join(text.split())
        safe = _SECRET_VALUE.sub("[redacted]", compact)
        return safe[:_PREVIEW_LIMIT]

    def inspect(self, result: RetrievalResult) -> tuple[RetrievalResult | None, Counter[str]]:
        """Return a cleaned copy, or ``None`` only for clearly unusable webpage chrome."""
        text = result.text if isinstance(result.text, str) else ""
        lines = [line.strip() for line in text.replace("\r", "").split("\n") if line.strip()]
        if not lines:
            return result, Counter()
        reasons: Counter[str] = Counter()
        kept: list[str] = []
        title = str((result.metadata or {}).get("title") or "")
        title_occurrences = text.casefold().count(title.casefold()) if title.strip() else 0
        repeated_boilerplate = self._repeated_boilerplate_lines(lines)
        strong_noise_evidence = 0
        for line in lines:
            normalized_line = " ".join(line.casefold().split())
            line_reason = self._line_reason(line)
            cleaned_line, inline_reasons = self._clean_inline_chrome(line, title, title_occurrences)
            # A pure selector is one removal event, even though its inline
            # cleanup path also recognizes the same selector.
            if line_reason == "language_selector":
                inline_reasons.pop("language_selector", None)
            reasons.update(inline_reasons)
            # These are high-confidence whole-line classifications. Drop them
            # even if an inline cleaner noticed something but could not rewrite
            # the line (for example a standalone language selector).
            if line_reason:
                reasons[line_reason] += 1
                strong_noise_evidence += 1
                if line_reason == "cookie_or_privacy":
                    strong_noise_evidence += sum(marker in normalized_line for marker in _COOKIE_MARKERS)
                if line_reason == "language_selector":
                    strong_noise_evidence += self._language_hits(line)
                if normalized_line in repeated_boilerplate:
                    reasons["repeated_short_lines"] += 1
                continue
            if normalized_line in repeated_boilerplate:
                reasons["repeated_short_lines"] += 1
                strong_noise_evidence += 1
                continue
            if cleaned_line:
                kept.append(cleaned_line)

        if not reasons:
            return result, reasons
        cleaned = "\n".join(kept).strip()
        original_words = len(_WORD.findall(text))
        kept_words = len(_WORD.findall(cleaned))
        removed_ratio = 1 - (kept_words / max(original_words, 1))
        link_lines = sum(bool(_URL.search(line)) for line in lines)
        signal_count = sum(1 for count in reasons.values() if count)
        unusable = (
            not cleaned and strong_noise_evidence >= 2
        ) or (
            kept_words < 8 and removed_ratio >= 0.75 and signal_count >= 2
            and (link_lines >= 2 or strong_noise_evidence >= 2 or reasons.get("inline_navigation_run", 0) >= 1)
        )
        if unusable:
            reasons["navigation_dominated"] += 1
            return None, reasons
        if cleaned and cleaned != text:
            return self._result_with_text(result, cleaned, reasons), reasons
        return result, reasons

    def filter(self, results: Iterable[RetrievalResult]) -> tuple[list[RetrievalResult], dict]:
        original = list(results)
        if not self.enabled:
            return original, {"enabled": False, "dry_run": self.dry_run, "before": len(original), "after": len(original), "reasons": {}, "flagged": []}
        filtered: list[RetrievalResult] = []
        reasons: Counter[str] = Counter()
        flagged: list[dict[str, str]] = []
        for result in original:
            inspected, item_reasons = self.inspect(result)
            reasons.update(item_reasons)
            if item_reasons:
                flagged.append(
                    {
                        "chunk_id": result.chunk_id,
                        "reasons": ",".join(sorted(item_reasons)),
                        "original_preview": self._preview(result.text),
                        "cleaned_preview": self._preview(inspected.text) if inspected is not None else "",
                    }
                )
            if self.dry_run:
                filtered.append(result)
            elif inspected is not None:
                filtered.append(inspected)
        fallback = False
        if not filtered and original and not self.dry_run:
            filtered, fallback = original, True
        return filtered, {"enabled": True, "dry_run": self.dry_run, "before": len(original), "after": len(filtered), "reasons": dict(reasons), "flagged": flagged, "fallback_used": fallback}
