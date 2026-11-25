import os
import sys
from types import SimpleNamespace

import pytest

from retrieval.config import Settings, load_environment
from retrieval.dependencies import build_stores


def test_dotenv_loader_reads_a_supplied_env_file_without_overriding_existing_values(tmp_path, monkeypatch):
    monkeypatch.delenv("QDRANT_URL", raising=False)
    dotenv_path = tmp_path / ".env"
    dotenv_path.write_text("QDRANT_URL=https://cluster.example.cloud.qdrant.io\n", encoding="utf-8")

    assert load_environment(dotenv_path) is True
    assert os.environ["QDRANT_URL"] == "https://cluster.example.cloud.qdrant.io"


def test_store_composition_uses_qdrant_cloud_settings_and_local_elasticsearch(monkeypatch):
    qdrant_calls, elastic_calls = [], []

    class FakeQdrantClient:
        def __init__(self, **kwargs):
            qdrant_calls.append(kwargs)

    class FakeElasticsearch:
        def __init__(self, url, **kwargs):
            elastic_calls.append((url, kwargs))

    monkeypatch.setitem(sys.modules, "qdrant_client", SimpleNamespace(QdrantClient=FakeQdrantClient))
    monkeypatch.setitem(sys.modules, "elasticsearch", SimpleNamespace(Elasticsearch=FakeElasticsearch))
    settings = Settings(
        qdrant_url="https://cluster.example.cloud.qdrant.io",
        qdrant_api_key="test-key",
        elasticsearch_url="http://localhost:9200",
        elasticsearch_username=None,
        elasticsearch_password=None,
        elasticsearch_ca_cert=None,
    )

    _, qdrant, elasticsearch = build_stores(settings)

    assert qdrant.client.__class__ is FakeQdrantClient
    assert elasticsearch.client.__class__ is FakeElasticsearch
    assert qdrant_calls == [{"url": settings.qdrant_url, "api_key": "test-key"}]
    assert elastic_calls == [("http://localhost:9200", {"basic_auth": None})]


def test_store_composition_requires_an_explicit_qdrant_url():
    with pytest.raises(ValueError, match="QDRANT_URL"):
        build_stores(Settings(qdrant_url=""))


def test_store_composition_passes_configured_elasticsearch_ca_certificate(monkeypatch):
    elastic_calls = []

    class FakeQdrantClient:
        def __init__(self, **kwargs):
            pass

    class FakeElasticsearch:
        def __init__(self, url, **kwargs):
            elastic_calls.append((url, kwargs))

    monkeypatch.setitem(sys.modules, "qdrant_client", SimpleNamespace(QdrantClient=FakeQdrantClient))
    monkeypatch.setitem(sys.modules, "elasticsearch", SimpleNamespace(Elasticsearch=FakeElasticsearch))
    settings = Settings(
        qdrant_url="https://cluster.example.cloud.qdrant.io",
        elasticsearch_url="https://elasticsearch.example.com:9200",
        elasticsearch_username="elastic",
        elasticsearch_password="test-password",
        elasticsearch_ca_cert="/certificates/ca.pem",
    )

    build_stores(settings)

    assert elastic_calls == [
        (
            settings.elasticsearch_url,
            {
                "basic_auth": ("elastic", "test-password"),
                "ca_certs": "/certificates/ca.pem",
            },
        )
    ]


def test_store_composition_for_qdrant_does_not_construct_elasticsearch(monkeypatch):
    qdrant_calls, elastic_calls, embedding_calls = [], [], []

    class FakeEmbedding:
        def __init__(self, *args):
            embedding_calls.append(args)

    class FakeQdrantClient:
        def __init__(self, **kwargs):
            qdrant_calls.append(kwargs)

    class FakeElasticsearch:
        def __init__(self, *args, **kwargs):
            elastic_calls.append((args, kwargs))

    monkeypatch.setattr("retrieval.dependencies.BGEM3Embeddings", FakeEmbedding)
    monkeypatch.setitem(sys.modules, "qdrant_client", SimpleNamespace(QdrantClient=FakeQdrantClient))
    monkeypatch.setitem(sys.modules, "elasticsearch", SimpleNamespace(Elasticsearch=FakeElasticsearch))

    embedding, qdrant, elasticsearch = build_stores(
        Settings(qdrant_url="https://cluster.example.cloud.qdrant.io"), target="qdrant"
    )

    assert isinstance(embedding, FakeEmbedding)
    assert qdrant.client.__class__ is FakeQdrantClient
    assert elasticsearch is None
    assert embedding_calls
    assert qdrant_calls
    assert elastic_calls == []


def test_store_composition_for_elastic_does_not_construct_qdrant_or_embeddings(monkeypatch):
    qdrant_calls, elastic_calls = [], []

    class FakeEmbedding:
        def __init__(self, *args):
            raise AssertionError("BGE-M3 must not be constructed for the elastic target")

    class FakeQdrantClient:
        def __init__(self, **kwargs):
            qdrant_calls.append(kwargs)

    class FakeElasticsearch:
        def __init__(self, *args, **kwargs):
            elastic_calls.append((args, kwargs))

    monkeypatch.setattr("retrieval.dependencies.BGEM3Embeddings", FakeEmbedding)
    monkeypatch.setitem(sys.modules, "qdrant_client", SimpleNamespace(QdrantClient=FakeQdrantClient))
    monkeypatch.setitem(sys.modules, "elasticsearch", SimpleNamespace(Elasticsearch=FakeElasticsearch))

    embedding, qdrant, elasticsearch = build_stores(Settings(qdrant_url=""), target="elastic")

    assert embedding is None
    assert qdrant is None
    assert elasticsearch.client.__class__ is FakeElasticsearch
    assert qdrant_calls == []
    assert len(elastic_calls) == 1
