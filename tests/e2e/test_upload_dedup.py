"""End-to-end test for the concurrent-upload dedup + orphan-tolerant delete fix.

This drives the REAL service stack — IngestService.ingest_and_index,
DeduplicationService, the real FileMetadataManager claim/finalize/release
logic, and FileService.delete_file — over an in-memory fake Azure backend
(Table + Blob + Search) shared across all workers.

Scenarios (the exact bug report):
  1. N threads upload byte-identical content simultaneously. Across the whole
     batch EXACTLY ONE file is indexed; the rest are cleanly SKIPPED. The
     shared Table ends with exactly ONE real row for that hash — never two
     index entries, never a leaked claim row.
  2. delete_file then removes everything: the real Table row, the index
     chunks, and the blob.
  3. After delete, re-uploading the same content SUCCEEDS — proving the
     delete left no stale claim or orphan row blocking re-ingestion.
"""

import io
import json
import threading
import uuid
from datetime import datetime

import pytest
from azure.core.exceptions import ResourceExistsError, ResourceNotFoundError


# ---------------------------------------------------------------------------
# In-memory fake Azure backend (thread-safe, shared across workers)
# ---------------------------------------------------------------------------

class FakeTableClient:
    """Implements the small slice of the azure.data.tables TableClient API
    that FileMetadataManager actually touches, with Azure's create-vs-upsert
    semantics (create raises on collision — the claim mutex depends on it)."""

    def __init__(self):
        self._rows = {}  # (PartitionKey, RowKey) -> entity dict
        self._lock = threading.Lock()

    def create_entity(self, entity):
        key = (entity["PartitionKey"], entity["RowKey"])
        with self._lock:
            if key in self._rows:
                raise ResourceExistsError(f"entity {key} exists")
            self._rows[key] = dict(entity)

    def upsert_entity(self, entity):
        key = (entity["PartitionKey"], entity["RowKey"])
        with self._lock:
            self._rows[key] = dict(entity)

    def delete_entity(self, partition_key=None, row_key=None):
        key = (partition_key, row_key)
        with self._lock:
            if key not in self._rows:
                raise ResourceNotFoundError(f"entity {key} missing")
            del self._rows[key]

    def get_entity(self, partition_key=None, row_key=None):
        key = (partition_key, row_key)
        with self._lock:
            if key not in self._rows:
                raise ResourceNotFoundError(f"entity {key} missing")
            return dict(self._rows[key])

    def query_entities(self, query_filter, **kwargs):
        """Supports exactly the filter shapes the manager builds:
          - "PartitionKey eq 'H' and RowKey ne '__claim__'"
          - "PartitionKey eq 'H'"
          - "RowKey eq '__claim__'"
        """
        with self._lock:
            rows = [dict(v) for v in self._rows.values()]

        def _extract(token):
            # token like: PartitionKey eq 'value'
            return query_filter.split(token + " eq '", 1)[1].split("'", 1)[0]

        out = []
        for r in rows:
            if "PartitionKey eq '" in query_filter:
                pk = _extract("PartitionKey")
                if r.get("PartitionKey") != pk:
                    continue
            if "RowKey ne '__claim__'" in query_filter:
                if r.get("RowKey") == "__claim__":
                    continue
            if "RowKey eq '__claim__'" in query_filter:
                if r.get("RowKey") != "__claim__":
                    continue
            out.append(r)
        return out

    def list_entities(self, **kwargs):
        with self._lock:
            return [dict(v) for v in self._rows.values()]

    # test helpers ------------------------------------------------------
    def rows_for(self, file_hash):
        with self._lock:
            return [v for (pk, rk), v in self._rows.items() if pk == file_hash]

    def real_rows_for(self, file_hash):
        return [r for r in self.rows_for(file_hash) if r.get("RowKey") != "__claim__"]

    def claim_rows_for(self, file_hash):
        return [r for r in self.rows_for(file_hash) if r.get("RowKey") == "__claim__"]


class FakeBlobRepo:
    def __init__(self):
        self._blobs = {}
        self._lock = threading.Lock()

    def upload(self, data, blob_name):
        with self._lock:
            self._blobs[blob_name] = data

    def delete(self, blob_name):
        with self._lock:
            if blob_name not in self._blobs:
                raise ResourceNotFoundError(f"blob {blob_name} missing")
            del self._blobs[blob_name]

    def exists(self, blob_name):
        with self._lock:
            return blob_name in self._blobs


class FakeSearchIndex:
    def __init__(self):
        self._docs = {}  # id -> {"file_hash":..., "content":...}
        self._lock = threading.Lock()

    def add(self, doc_id, file_hash, content):
        with self._lock:
            self._docs[doc_id] = {"file_hash": file_hash, "content": content}

    def remove(self, doc_id):
        with self._lock:
            self._docs.pop(doc_id, None)

    def snapshot(self):
        with self._lock:
            return list(self._docs.items())

    def count_for(self, file_hash):
        with self._lock:
            return sum(1 for d in self._docs.values() if d["file_hash"] == file_hash)


class FakeVectorStore:
    """Stands in for the langchain AzureSearch vector store."""

    def __init__(self, index):
        self.index = index

    def add_documents(self, chunks):
        ids = []
        for c in chunks:
            doc_id = str(uuid.uuid4())
            self.index.add(doc_id, c.metadata.get("file_hash"), c.page_content)
            ids.append(doc_id)
        return ids

    def delete(self, ids):
        for i in ids:
            self.index.remove(i)


class FakeSearchClient:
    """Stands in for the raw azure SearchClient used for thorough chunk
    deletion (FileService._delete_all_chunks_from_index)."""

    def __init__(self, index):
        self.index = index

    def search(self, search_text="*", select=None, **kwargs):
        return [
            {"id": doc_id, "metadata": json.dumps({"file_hash": d["file_hash"]})}
            for doc_id, d in self.index.snapshot()
        ]

    def delete_documents(self, documents=None):
        for doc in documents or []:
            self.index.remove(doc["id"])


class FakeFileProcessor:
    def detect_file_type(self, filename, file_bytes):
        return "text"

    def is_supported(self, file_type):
        return True

    def load_document(self, tmp_path, file_type):
        from langchain_core.documents import Document
        with open(tmp_path, "rb") as f:
            text = f.read().decode("utf-8", errors="ignore")
        return [Document(page_content=text or "placeholder", metadata={})]


class FakeSplitter:
    """Returns the documents unchanged as 'chunks' — metadata (incl the
    file_hash stamped in step 6) carries through, just like a real splitter."""

    def split_documents(self, documents):
        return list(documents)


class FakeUploadFile:
    def __init__(self, name, content):
        self.name = name
        self._buf = io.BytesIO(content)
        self._content = content

    def getvalue(self):
        return self._content

    def seek(self, pos):
        self._buf.seek(pos)


# ---------------------------------------------------------------------------
# Shared fixture wiring the real services over the fake backend
# ---------------------------------------------------------------------------

def _build_stack():
    from core.repositories.metadata_manager import FileMetadataManager
    from core.repositories.metadata_repository import AzureTableMetadataRepository
    from core.processing.deduplication import DeduplicationService

    table = FakeTableClient()
    blob = FakeBlobRepo()
    index = FakeSearchIndex()

    manager = FileMetadataManager.__new__(FileMetadataManager)
    manager.table_client = table

    repo = AzureTableMetadataRepository.__new__(AzureTableMetadataRepository)
    repo.manager = manager

    dedup = DeduplicationService(manager)
    vector_store = FakeVectorStore(index)
    search_client = FakeSearchClient(index)

    return {
        "table": table, "blob": blob, "index": index,
        "manager": manager, "repo": repo, "dedup": dedup,
        "vector_store": vector_store, "search_client": search_client,
    }


def _make_ingest_service(stack):
    from core.services.ingest_service import IngestService

    svc = IngestService(
        metadata_repo=stack["repo"],
        blob_repo=stack["blob"],
        vector_store=stack["vector_store"],
        text_splitter=FakeSplitter(),
        file_processor=FakeFileProcessor(),
        dedup_service=stack["dedup"],
        llm_provider=None,
        graph_repo=None,
        search_client=stack["search_client"],
    )
    # Neutralize LLM-backed enrichment + index-patch steps — out of scope for
    # the dedup/delete lifecycle and would otherwise need a live LLM.
    svc._patch_anonymization_field = lambda *a, **k: None
    svc._patch_chunk_field = lambda *a, **k: None
    svc._generate_and_save_summary = lambda *a, **k: None
    svc._extract_and_save_entities = lambda *a, **k: None
    svc._classify_document_type = lambda *a, **k: None
    return svc


def _make_file_service(stack):
    from core.services.file_service import FileService

    return FileService(
        metadata_repo=stack["repo"],
        blob_repo=stack["blob"],
        vector_store=stack["vector_store"],
        graph_repo=None,
        search_client=stack["search_client"],
    )


# ---------------------------------------------------------------------------
# The end-to-end scenario
# ---------------------------------------------------------------------------

def test_concurrent_upload_dedup_then_delete_then_reupload(mock_env_vars):
    stack = _build_stack()
    content = b"End-to-end identical document content for the dedup race test."
    n_threads = 8

    # --- Phase 1: N concurrent uploads of identical content -------------
    results = []
    results_lock = threading.Lock()
    barrier = threading.Barrier(n_threads)

    def worker(i):
        svc = _make_ingest_service(stack)
        barrier.wait()  # release all workers at once → maximal contention
        res = svc.ingest_and_index(
            [FakeUploadFile(f"contract-{i}.txt", content)],
            tags=["e2e"],
        )
        with results_lock:
            results.append(res)

    threads = [threading.Thread(target=worker, args=(i,)) for i in range(n_threads)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=20)

    assert len(results) == n_threads
    total_processed = sum(r["processed"] for r in results)
    total_skipped = sum(r["skipped"] for r in results)
    total_failed = sum(r["failed"] for r in results)

    assert total_failed == 0, f"no upload should hard-fail: {results}"
    assert total_processed == 1, (
        f"exactly ONE concurrent upload may index the content, got {total_processed}"
    )
    assert total_skipped == n_threads - 1

    # Compute the shared hash the way the system does.
    file_hash = stack["dedup"].calculate_hash(content)

    # Exactly one real metadata row — the whole point of the race fix.
    assert len(stack["table"].real_rows_for(file_hash)) == 1
    # No leaked claim row after a successful finalize.
    assert len(stack["table"].claim_rows_for(file_hash)) == 0
    # At least one of the per-thread blobs landed, and the index has chunks.
    assert any(stack["blob"].exists(f"{file_hash}_contract-{i}.txt") for i in range(n_threads))
    assert stack["index"].count_for(file_hash) >= 1

    # The canonical record reads back cleanly (claim row filtered).
    record = stack["repo"].get_by_hash(file_hash)
    assert record is not None
    assert record["status"] == "indexed"

    # --- Phase 2: delete removes table row + index chunks + blob --------
    file_svc = _make_file_service(stack)
    delete_result = file_svc.delete_file(file_hash)

    assert delete_result["deleted"] is True
    assert delete_result["rows_removed"] == 1
    assert delete_result["chunks_removed"] >= 1
    assert delete_result["blob_removed"] is True

    # Nothing left anywhere for this hash.
    assert stack["table"].rows_for(file_hash) == []
    assert stack["index"].count_for(file_hash) == 0
    assert stack["repo"].get_by_hash(file_hash) is None

    # --- Phase 3: re-upload the same content now succeeds ---------------
    # (Proves delete left no stale claim / orphan row blocking re-ingestion.)
    reupload_svc = _make_ingest_service(stack)
    reupload = reupload_svc.ingest_and_index(
        [FakeUploadFile("contract-again.txt", content)],
        tags=["e2e-again"],
    )
    assert reupload["processed"] == 1, f"re-upload after delete must succeed: {reupload}"
    assert reupload["failed"] == 0
    assert len(stack["table"].real_rows_for(file_hash)) == 1


def test_second_upload_of_existing_file_is_skipped_not_failed(mock_env_vars):
    """Sequential (not racing) duplicate: an identical file uploaded AFTER
    one is already indexed must be SKIPPED as duplicate_existing — a benign
    info-level skip, never a failure."""
    stack = _build_stack()
    content = b"A document uploaded twice, sequentially."

    svc1 = _make_ingest_service(stack)
    first = svc1.ingest_and_index([FakeUploadFile("doc.txt", content)], tags=[])
    assert first["processed"] == 1

    svc2 = _make_ingest_service(stack)
    second = svc2.ingest_and_index([FakeUploadFile("doc-copy.txt", content)], tags=[])

    assert second["processed"] == 0
    assert second["skipped"] == 1
    assert second["failed"] == 0
    # Surfaced as a duplicate needing user awareness, with a reference.
    assert second["duplicates"], "duplicate_existing skip must be reported"

    file_hash = stack["dedup"].calculate_hash(content)
    assert len(stack["table"].real_rows_for(file_hash)) == 1
