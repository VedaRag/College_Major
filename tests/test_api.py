import pytest

pytest.importorskip("fastapi")
from fastapi.testclient import TestClient

from backend.app import create_app
from retrieval.application import RAGApplicationService
from retrieval.config import Settings
from retrieval.generation.answer_generator import AnswerGenerator
from retrieval.llm.groq import GroqProvider
from retrieval.schemas import CRAGEvaluation, RetrievalResponse, RetrievalResult


class FakeService:
    # Return a stable result record without live retrievers or models.
    def chat(self, query, top_k, verbose, language):
        return type("Result", (), {"to_dict": lambda self: {"query": query, "answer": "answer", "status": "answered", "citations": [], "retrieved_chunks": [], "trace": {}, "error": None}})()


# Validate API input and route valid calls to the shared application service.
def test_chat_api_validates_and_returns_service_response(monkeypatch):
    import backend.app as api
    monkeypatch.setattr(api, "_groq_sdk_available", lambda: True)
    client = TestClient(create_app(service_factory=FakeService, settings=Settings(groq_api_key="test-key")))
    assert client.post("/api/chat", json={"query": ""}).status_code == 422
    response = client.post("/api/chat", json={"query": "What is Agni?", "top_k": 5})
    assert response.status_code == 200
    assert response.json()["status"] == "answered"


def test_chat_api_preserves_devanagari_query_text_for_the_shared_service(monkeypatch):
    import backend.app as api
    monkeypatch.setattr(api, "_groq_sdk_available", lambda: True)

    class RecordingService:
        def __init__(self): self.query = None
        def chat(self, query, top_k, verbose, language):
            self.query = query
            return type("Result", (), {"to_dict": lambda self: {"query": query, "answer": "answer", "status": "answered", "citations": [], "retrieved_chunks": [], "trace": {}, "error": None}})()

    service = RecordingService()
    query = "आयुर्वेदे अग्नेः महत्त्वं किम्?"
    response = TestClient(create_app(service_factory=lambda: service, settings=Settings(groq_api_key="test-key"))).post("/api/chat", json={"query": query})
    assert response.status_code == 200
    assert service.query == query
    assert response.json()["query"] == query


# Reject missing Groq configuration before initializing expensive retrieval dependencies.
def test_chat_api_rejects_missing_groq_configuration():
    client = TestClient(create_app(service_factory=lambda: (_ for _ in ()).throw(AssertionError("service must not initialize")), settings=Settings(groq_api_key=None)))
    response = client.post("/api/chat", json={"query": "What is Agni?"})
    assert response.status_code == 503
    assert response.json()["detail"] == "GROQ_API_KEY is not configured on the server."


# Reject a missing Groq SDK before initializing retrieval dependencies.
def test_chat_api_rejects_missing_groq_sdk(monkeypatch):
    import backend.app as api
    monkeypatch.setattr(api, "_groq_sdk_available", lambda: False)
    client = TestClient(api.create_app(service_factory=lambda: (_ for _ in ()).throw(AssertionError("service must not initialize")), settings=Settings(groq_api_key="test-key")))
    response = client.post("/api/chat", json={"query": "What is Agni?"})
    assert response.status_code == 503
    assert response.json()["detail"] == "Groq SDK is not installed. Run: python -m pip install -r requirements.txt"


# Prove an in-scope sufficient-evidence API request invokes the configured provider and returns its answer.
def test_chat_api_returns_answer_generated_from_final_context(monkeypatch):
    import backend.app as api
    monkeypatch.setattr(api, "_groq_sdk_available", lambda: True)
    class Retriever:
        def retrieve(self, query, **kwargs):
            final = RetrievalResult("final", "doc", "Agni source passage", .9, {"title": "Corpus", "reranker_score": .9})
            candidate = RetrievalResult("candidate", "doc", "not final", .99, {"reranker_score": .99})
            return RetrievalResponse(query, query, query, [query], "in_scope", [final], CRAGEvaluation("correct", .9, "test"), {"stage_candidates": {"reranked": [candidate], "final": [final]}})
    class GroqClient:
        def __init__(self):
            self.prompts = []
            self.chat = type("Chat", (), {"completions": self})()
        def create(self, model, messages, temperature, max_tokens):
            self.prompts.append(messages[0]["content"])
            return type("Response", (), {"choices": [type("Choice", (), {"message": type("Message", (), {"content": "Generated answer [1]."})()})()]})()
    client = GroqClient()
    groq = GroqProvider(api_key="test-key", model="groq-test", client=client)
    service = RAGApplicationService(Retriever(), AnswerGenerator(groq), Settings())
    response = TestClient(create_app(service_factory=lambda: service, settings=Settings(groq_api_key="test-key"))).post("/api/chat", json={"query": "What is Agni?"})
    assert response.status_code == 200
    assert response.json()["answer"] == "Generated answer [1]."
    assert response.json()["citations"][0]["chunk_id"] == "final"
    assert "Agni source passage" in client.prompts[0]
    assert "not final" not in client.prompts[0]
