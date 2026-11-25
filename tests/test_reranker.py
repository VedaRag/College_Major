import sys
import pytest
from types import SimpleNamespace

from retrieval.retrieval.reranker import BGEReranker
from retrieval.schemas import RetrievalResult


def test_reranker_auto_device_uses_fp16_only_when_cuda_is_available(monkeypatch):
    captured = []

    class FakeFlagReranker:
        def __init__(self, *args, **kwargs):
            captured.append(kwargs)

    monkeypatch.setitem(sys.modules, "FlagEmbedding", SimpleNamespace(FlagReranker=FakeFlagReranker))
    monkeypatch.setitem(sys.modules, "torch", SimpleNamespace(cuda=SimpleNamespace(is_available=lambda: False)))
    cpu_reranker = BGEReranker(device="auto")
    assert cpu_reranker.resolved_device == "cpu"
    assert cpu_reranker.model.__class__ is FakeFlagReranker
    assert captured[-1] == {"use_fp16": False, "devices": "cpu"}

    monkeypatch.setitem(sys.modules, "torch", SimpleNamespace(cuda=SimpleNamespace(is_available=lambda: True)))
    cuda_reranker = BGEReranker(device="auto")
    assert cuda_reranker.resolved_device == "cuda"
    assert cuda_reranker.model.__class__ is FakeFlagReranker
    assert captured[-1] == {"use_fp16": True, "devices": "cuda"}


def test_reranker_explicit_cpu_never_uses_fp16(monkeypatch):
    captured = []

    class FakeFlagReranker:
        def __init__(self, *args, **kwargs):
            captured.append(kwargs)

    monkeypatch.setitem(sys.modules, "FlagEmbedding", SimpleNamespace(FlagReranker=FakeFlagReranker))
    reranker = BGEReranker(device="cpu")
    assert reranker.resolved_device == "cpu"
    reranker.model
    assert captured == [{"use_fp16": False, "devices": "cpu"}]


def test_reranker_uses_one_batched_call_and_maps_scores_to_original_chunks():
    calls = []

    class Model:
        def compute_score(self, pairs, **kwargs):
            calls.append((pairs, kwargs))
            return [.2, .9, .5]

    results = [RetrievalResult("a", "doc", "first", .1, {}), RetrievalResult("b", "doc", "second", .1, {}), RetrievalResult("c", "doc", "third", .1, {})]
    ranked = BGEReranker(model=Model(), batch_size=2, max_length=384).rerank("query", results, 2)
    assert len(calls) == 1
    assert calls[0][1] == {"normalize": True, "batch_size": 2, "max_length": 384}
    assert [item.chunk_id for item in ranked] == ["b", "c"]
    assert ranked[0].metadata["rrf_score"] == .1
    assert ranked[0].metadata["reranker_score"] == .9


@pytest.mark.parametrize("scores", ([.9], [.2, float("nan")]))
def test_reranker_rejects_mismatched_or_nonfinite_scores(scores):
    class Model:
        def compute_score(self, pairs, **kwargs): return scores

    results = [RetrievalResult("a", "doc", "first", .1, {}), RetrievalResult("b", "doc", "second", .1, {})]
    with pytest.raises(ValueError):
        BGEReranker(model=Model()).rerank("query", results, 2)


def test_raw_score_mode_is_explicit_even_when_raw_score_is_inside_zero_to_one():
    class Model:
        def compute_score(self, pairs, **kwargs):
            assert kwargs["normalize"] is False
            return [.2]

    result = RetrievalResult("a", "doc", "first", .15, {"rrf_score": .15})
    ranked = BGEReranker(model=Model(), score_mode="raw").rerank("query", [result], 1)
    assert ranked[0].score == pytest.approx(1 / (1 + __import__("math").exp(-.2)))
    assert ranked[0].metadata["rrf_score"] == .15
