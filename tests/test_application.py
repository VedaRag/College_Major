from retrieval.application import RAGApplicationService
from retrieval.config import Settings
from retrieval.generation.answer_generator import AnswerGenerator
from retrieval.schemas import CRAGEvaluation, RetrievalResponse, RetrievalResult
from scripts.chat import _print_result


class FakeLLM:
    # Return a deterministic grounded response without any network activity.
    def complete(self, prompt):
        return "Agni is described in the supplied passage [1]."


class RecordingLLM(FakeLLM):
    # Record prompts so tests can prove generation receives only final context.
    def __init__(self):
        self.prompts = []

    def complete(self, prompt):
        self.prompts.append(prompt)
        return super().complete(prompt)


class FakeRetriever:
    # Return a prebuilt response while recording service arguments.
    def __init__(self, response):
        self.response, self.calls = response, []

    def retrieve(self, *args, **kwargs):
        self.calls.append((args, kwargs))
        return self.response


# Build an in-scope response containing only source metadata that really exists.
def _response(decision="correct", domain="in_scope"):
    result = RetrievalResult("chunk-1", "doc-1", "Agni is the digestive principle.", 0.91, {"title": "Teaching text", "page_number": 12, "reranker_score": 0.91})
    return RetrievalResponse("What is Agni?", "what is agni?", "what is agni?", ["what is agni?"], domain, [result], CRAGEvaluation(decision, 0.91, "test") if domain != "out_of_scope" else None, {"stage_candidates": {"final": [result]}, "rewrite_attempts": 0})


# Use final evidence, map actual citations, and avoid fabricating absent fields.
def test_service_generates_grounded_answer_with_actual_citation_metadata():
    service = RAGApplicationService(FakeRetriever(_response()), AnswerGenerator(FakeLLM()), Settings())
    result = service.chat("What is Agni?", verbose=True).to_dict()
    assert result["status"] == "answered"
    assert result["citations"] == [{"index": 1, "chunk_id": "chunk-1", "label": "Teaching text", "title": "Teaching text", "author": None, "file_name": None, "page_number": 12, "chapter": None, "section": None, "source_url": None}]
    assert result["retrieved_chunks"][0]["author"] is None
    assert result["trace"]["stages"]["final"][0]["chunk_id"] == "chunk-1"


# Send only final refined results to Gemini even when the verbose trace holds other candidates.
def test_service_invokes_gemini_with_final_context_only():
    final = RetrievalResult("final-chunk", "doc", "final evidence", .91, {"title": "Final source", "reranker_score": .91})
    distractor = RetrievalResult("candidate-only", "doc", "must not reach Gemini", .99, {"reranker_score": .99})
    response = RetrievalResponse("Agni", "agni", "agni", ["agni"], "in_scope", [final], CRAGEvaluation("correct", .91, "test"), {"stage_candidates": {"reranked": [distractor], "final": [final]}})
    llm = RecordingLLM()
    result = RAGApplicationService(FakeRetriever(response), AnswerGenerator(llm), Settings()).chat("Agni")
    assert result.answer == "Agni is described in the supplied passage [1]."
    assert len(llm.prompts) == 1
    assert "final evidence" in llm.prompts[0]
    assert "must not reach Gemini" not in llm.prompts[0]


# Abstain when CRAG-inspired evaluation considers evidence weak.
def test_service_abstains_without_calling_llm_for_insufficient_evidence():
    llm = FakeLLM()
    service = RAGApplicationService(FakeRetriever(_response("ambiguous")), AnswerGenerator(llm), Settings())
    result = service.chat("What is Agni?")
    assert result.status == "abstained"
    assert result.answer == ""


# Surface a provider failure as an error rather than returning a fabricated answer.
def test_service_reports_provider_failure_with_final_evidence():
    class UnavailableLLM:
        last_error = "Gemini request failed (TimeoutError)."
        def complete(self, prompt): return None

    service = RAGApplicationService(FakeRetriever(_response()), AnswerGenerator(UnavailableLLM()), Settings())
    result = service.chat("What is Agni?")
    assert result.status == "error"
    assert result.answer == ""
    assert result.citations[0]["chunk_id"] == "chunk-1"
    assert result.error == "Gemini request failed (TimeoutError)."


# Reject an out-of-scope request before forcing a retrieval rewrite or answer.
def test_service_returns_safe_out_of_scope_result():
    service = RAGApplicationService(FakeRetriever(_response(domain="out_of_scope")), AnswerGenerator(FakeLLM()), Settings())
    result = service.chat("Who won the cricket match?")
    assert result.status == "out_of_scope"
    assert result.answer == ""


# Bound context to the configured maximum even if an adapter asks for more.
def test_service_caps_context_at_configured_limit():
    retriever = FakeRetriever(_response())
    service = RAGApplicationService(retriever, AnswerGenerator(FakeLLM()), Settings(max_context_chunks=5))
    service.chat("What is Agni?", top_k=99)
    assert retriever.calls[0][1]["k"] == 5


# Render a fake shared-service result through the terminal adapter without live dependencies.
def test_terminal_output_includes_status_context_and_citations(capsys):
    _print_result({"query": "Agni", "answer": "A grounded answer [1].", "status": "answered", "citations": [{"index": 1, "label": "Teaching text", "page_number": 2}], "retrieved_chunks": [{"chunk_id": "chunk-1", "text": "Source passage", "score": .9, "title": "Teaching text", "file_name": None}], "trace": {}}, False)
    output = capsys.readouterr().out
    assert "Final context chunks" in output
    assert "Status: answered" in output
    assert "[1] Teaching text" in output


# Run the terminal entry point with a fake shared service instead of constructing a separate path.
def test_terminal_entry_point_uses_shared_application_service(monkeypatch, capsys):
    from scripts import chat
    class Service:
        def __init__(self): self.calls = []
        def chat(self, query, top_k, verbose):
            self.calls.append((query, top_k, verbose))
            return type("Result", (), {"to_dict": lambda self: {"query": query, "answer": "answer", "status": "answered", "citations": [], "retrieved_chunks": [], "trace": {}, "error": None}})()
    service = Service()
    monkeypatch.setattr(chat, "build_application", lambda settings: service)
    monkeypatch.setattr(chat, "Settings", lambda: Settings(groq_api_key="test-key"))
    monkeypatch.setattr(chat, "_groq_sdk_available", lambda: True)
    monkeypatch.setattr("sys.argv", ["chat.py", "--query", "Agni"])
    assert chat.main() == 0
    assert service.calls == [("Agni", 5, False)]
    assert "Status: answered" in capsys.readouterr().out


# Stop terminal startup before model loading when the required Groq key is absent.
def test_terminal_requires_groq_key_before_building_service(monkeypatch, capsys):
    from scripts import chat
    monkeypatch.setattr(chat, "Settings", lambda: Settings(groq_api_key=None))
    monkeypatch.setattr(chat, "build_application", lambda settings: (_ for _ in ()).throw(AssertionError("must not build")))
    monkeypatch.setattr("sys.argv", ["chat.py", "--query", "Agni"])
    assert chat.main() == 2
    assert "GROQ_API_KEY is not configured" in capsys.readouterr().err


# Stop terminal startup before model loading when the Groq SDK is unavailable.
def test_terminal_requires_groq_sdk_before_building_service(monkeypatch, capsys):
    from scripts import chat
    monkeypatch.setattr(chat, "Settings", lambda: Settings(groq_api_key="test-key"))
    monkeypatch.setattr(chat, "_groq_sdk_available", lambda: False)
    monkeypatch.setattr(chat, "build_application", lambda settings: (_ for _ in ()).throw(AssertionError("must not build")))
    monkeypatch.setattr("sys.argv", ["chat.py", "--query", "Agni"])
    assert chat.main() == 2
    assert "Groq SDK is not installed" in capsys.readouterr().err
