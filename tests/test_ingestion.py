from retrieval.ingestion.chunker import rechunk_if_oversized
from retrieval.ingestion.ingestor import IngestionService
from retrieval.ingestion.loader import discover_json_files, load_json_chunks
from retrieval.ingestion.validator import validate_records
from retrieval.config import Settings
from retrieval.schemas import DocumentChunk
from scripts import ingest as ingest_script


# Validate metadata preservation and duplicate reporting.
def test_validation_preserves_metadata_and_reports_duplicates():
    first = DocumentChunk.from_record({"chunk_id": "a", "document_id": "d", "text": "same text", "custom": "kept"}, "one.json")
    second = DocumentChunk.from_record({"chunk_id": "a", "document_id": "d", "text": "same  text"}, "two.json")
    valid, report = validate_records([first, second])
    assert len(valid) == 1
    assert valid[0].extra_metadata["custom"] == "kept"
    assert report.duplicate_chunk_ids == ["a"]
    assert report.duplicate_text_count == 1


# Split only oversized chunks and preserve their parent identifier.
def test_rechunk_preserves_parent_and_leaves_short_chunks_alone():
    chunk = DocumentChunk(chunk_id="parent", document_id="doc", text="one two three four five")
    children = rechunk_if_oversized(chunk, 2, 0)
    assert [child.parent_chunk_id for child in children] == ["parent", "parent", "parent"]
    assert rechunk_if_oversized(chunk, 6, 0) == [chunk]


class _Embedding:
    def dimension(self):
        return 2

    def embed_documents(self, texts):
        return [[float(len(text)), 1.0] for text in texts]


class _VectorStore:
    def __init__(self):
        self.collections, self.upserts = [], []

    def ensure_collection(self, name, dimension, recreate):
        self.collections.append((name, dimension, recreate))

    def upsert(self, collection, chunks, vectors):
        self.upserts.extend((collection, chunk.chunk_id, vector) for chunk, vector in zip(chunks, vectors))


class _SparseStore:
    def __init__(self):
        self.indices, self.upserts = [], []

    def ensure_index(self, name, recreate):
        self.indices.append((name, recreate))

    def upsert(self, index, chunks):
        self.upserts.extend((index, chunk.chunk_id, chunk.text) for chunk in chunks)


# Index the exact post-validation chunks into both stores; Elasticsearch gets no vectors.
def test_ingestion_keeps_chunk_ids_identical_across_dense_and_sparse_stores(tmp_path):
    (tmp_path / "chunks.json").write_text('[{"chunk_id":"parent","document_id":"doc","language":"english","text":"one two three four"}]', encoding="utf-8")
    settings = Settings(data_dir=str(tmp_path), auto_rechunk=True, chunk_max_tokens=2, chunk_overlap_tokens=0)
    vector, sparse = _VectorStore(), _SparseStore()

    report = IngestionService(_Embedding(), vector, sparse, settings).ingest()

    assert report.valid_records == 1
    assert [chunk_id for _, chunk_id, _ in vector.upserts] == [chunk_id for _, chunk_id, _ in sparse.upserts]
    assert [chunk_id for _, chunk_id, _ in vector.upserts] == ["parent::part-1", "parent::part-2"]
    assert vector.collections == [(settings.qdrant_collection_english, 2, False)]
    assert sparse.indices == [(settings.elasticsearch_index_english, False)]


# Parse valid JSONL objects line-by-line and report malformed or non-object rows.
def test_jsonl_loading_ignores_blank_lines_and_reports_bad_rows(tmp_path):
    path = tmp_path / "chunks.jsonl"
    path.write_text('{"chunk_id":"one"}\n\nnot json\n["not", "an object"]\n{"chunk_id":"two"}\n', encoding="utf-8")
    errors = []

    assert [row["chunk_id"] for row in load_json_chunks(path, errors)] == ["one", "two"]
    assert len(errors) == 2
    assert "line 3" in errors[0]
    assert "line 4" in errors[1]
    assert list(discover_json_files(tmp_path)) == [path]


# Route explicitly selected Sanskrit retrieval to its matching dense and sparse indexes.
def test_sanskrit_ingestion_uses_matching_indexes(tmp_path):
    (tmp_path / "chunks.jsonl").write_text('{"chunk_id":"s1","document_id":"doc","language":"sanskrit","text":"आयुर्वेद"}\n', encoding="utf-8")
    settings = Settings(data_dir=str(tmp_path))
    vector, sparse = _VectorStore(), _SparseStore()

    IngestionService(_Embedding(), vector, sparse, settings).ingest()

    assert vector.collections == [(settings.qdrant_collection_sanskrit, 2, False)]
    assert sparse.indices == [(settings.elasticsearch_index_sanskrit, False)]


# Write only vector data when the Qdrant target is selected.
def test_qdrant_target_uses_embeddings_and_skips_elasticsearch(tmp_path):
    (tmp_path / "chunks.json").write_text('[{"chunk_id":"one","document_id":"doc","text":"text"}]', encoding="utf-8")
    settings = Settings(data_dir=str(tmp_path))
    vector = _VectorStore()

    IngestionService(_Embedding(), vector, None, settings, target="qdrant").ingest()

    assert [chunk_id for _, chunk_id, _ in vector.upserts] == ["one"]
    assert vector.collections == [(settings.qdrant_collection_other, 2, False)]


# Write only BM25 documents when the Elasticsearch target is selected.
def test_elastic_target_skips_embeddings_and_qdrant(tmp_path):
    (tmp_path / "chunks.json").write_text('[{"chunk_id":"one","document_id":"doc","text":"text"}]', encoding="utf-8")
    settings = Settings(data_dir=str(tmp_path))
    sparse = _SparseStore()

    IngestionService(None, None, sparse, settings, target="elastic").ingest()

    assert [chunk_id for _, chunk_id, _ in sparse.upserts] == ["one"]
    assert sparse.indices == [(settings.elasticsearch_index_other, False)]


# Keep dry runs local for every ingestion target.
def test_cli_dry_run_never_builds_external_dependencies(tmp_path, monkeypatch):
    (tmp_path / "chunks.json").write_text('[{"chunk_id":"one","document_id":"doc","text":"text"}]', encoding="utf-8")
    monkeypatch.setattr(ingest_script, "Settings", lambda: Settings(data_dir=str(tmp_path)))

    def fail_if_called(*args, **kwargs):
        raise AssertionError("dry runs must not build external dependencies")

    monkeypatch.setattr(ingest_script, "build_stores", fail_if_called)
    for target in ("qdrant", "elastic", "both"):
        ingest_script.main(["--dry-run", "--target", target])
