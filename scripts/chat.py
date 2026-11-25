"""Terminal adapter for the shared VedaRAG application service."""
from __future__ import annotations

import argparse
from pathlib import Path
import sys
import traceback

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from retrieval.config import Settings
from retrieval.dependencies import build_application


# Check the lightweight Groq SDK dependency before loading retrieval models.
def _groq_sdk_available() -> bool:
    try:
        from groq import Groq  # noqa: F401
        return True
    except ImportError:
        return False


# Print source labels that map directly to the final chunks passed to the provider.
def _print_citations(citations: list[dict]) -> None:
    for citation in citations:
        detail = citation.get("label") or "Source details unavailable"
        page = citation.get("page_number")
        print(f"  [{citation.get('index')}] {detail}" + (f" (page {page})" if page is not None else ""))


# Print a bounded stage summary without dumping full source texts for every candidate.
def _print_verbose(trace: dict) -> None:
    print("\nRetrieval trace")
    print(f"  Domain: {trace.get('domain_decision')}")
    print(f"  Normalized query: {trace.get('normalized_query')}")
    print(f"  Final query: {trace.get('final_query')}")
    print(f"  Query expansion: {trace.get('query_variants')}")
    if trace.get("query_analysis"):
        print(f"  Query analysis: {trace['query_analysis']}; routes={trace.get('retrieval_routes', {})}")
    crag = trace.get("crag")
    if crag:
        print(f"  CRAG-inspired evaluation: {crag['decision']} (reranker score: {crag['score']:.4f}); {crag['reason']}")
    print(f"  Corrective rewrites: {trace.get('rewrite_attempts')}; candidate broadening: {trace.get('candidate_broadened')}")
    if trace.get("timings_ms"):
        print("  Timings (ms): " + ", ".join(f"{name}={value}" for name, value in trace["timings_ms"].items()))
    if trace.get("noise_filter", {}).get("enabled"):
        noise = trace["noise_filter"]
        print(f"  Noise filter: {noise.get('before', 0)} -> {noise.get('after', 0)} candidates; reasons={noise.get('reasons', {})}")
        for flagged in trace.get("noise_filter_flagged", []):
            print(
                f"    flagged {flagged['chunk_id']}: {flagged['reasons']} | "
                f"original={flagged.get('original_preview', '')} | "
                f"cleaned={flagged.get('cleaned_preview', '')}"
            )
    for stage, candidates in trace.get("stages", {}).items():
        print(f"  {stage}: {len(candidates)} candidates")
        for rank, candidate in enumerate(candidates[:10], 1):
            print(f"    {rank}. {candidate['chunk_id']} | score={candidate['score']:.4f} | {candidate.get('title') or candidate.get('file_name') or 'metadata unavailable'}")


# Print one application response using the same fields exposed by the API.
def _print_result(result: dict, verbose: bool) -> None:
    print(f"\nQuery: {result['query']}")
    if verbose:
        _print_verbose(result["trace"])
    print("\nFinal context chunks")
    for index, chunk in enumerate(result["retrieved_chunks"], 1):
        preview = " ".join(chunk["text"].split())[:300]
        print(f"  [{index}] {chunk['chunk_id']} | score={chunk['score']:.4f} | {chunk.get('title') or chunk.get('file_name') or 'metadata unavailable'}\n      {preview}")
    print(f"\nStatus: {result['status']}")
    if result["answer"]:
        print(f"\nAnswer:\n{result['answer']}")
    if result["citations"]:
        print("\nCitations:")
        _print_citations(result["citations"])
    if result.get("error"):
        print(f"\nMessage: {result['error']}")


# Run one query or retain a shared service for an interactive terminal session.
def main() -> int:
    parser = argparse.ArgumentParser(description="Ask grounded Ayurveda questions against VedaRAG.")
    parser.add_argument("--query", help="Run one query and exit.")
    parser.add_argument("--verbose", action="store_true", help="Show bounded retrieval candidates and decisions.")
    parser.add_argument("--debug", action="store_true", help="Show a traceback for service failures.")
    parser.add_argument("--top-k", type=int, default=5, choices=range(1, 6), metavar="1..5")
    args = parser.parse_args()
    try:
        settings = Settings()
        if not settings.groq_api_key:
            print("VedaRAG cannot start: GROQ_API_KEY is not configured. Add it to the project .env file, then open a new terminal.", file=sys.stderr)
            return 2
        if not _groq_sdk_available():
            print("VedaRAG cannot start: Groq SDK is not installed. Run: python -m pip install -r requirements.txt", file=sys.stderr)
            return 2
        service = build_application(settings)
        def ask(query: str) -> None:
            _print_result(service.chat(query, args.top_k, args.verbose).to_dict(), args.verbose)
        if args.query:
            ask(args.query)
            return 0
        print("VedaRAG terminal chat. Type 'exit' or 'quit' to stop.")
        while True:
            try:
                query = input("\nYou: ").strip()
            except (EOFError, KeyboardInterrupt):
                print()
                return 0
            if query.casefold() in {"exit", "quit"}:
                return 0
            if query:
                ask(query)
    except Exception as error:
        print(f"VedaRAG could not start: {error}", file=sys.stderr)
        if args.debug:
            traceback.print_exc()
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
