import sys
from types import SimpleNamespace

from retrieval.retrieval.reranker import BGEReranker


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
