"""Tests for the dedup race-condition fix in core/services/ingest_service.py.

Covers:
  - the in-process per-hash lock registry (_acquire_hash_lock / _release_hash_lock)
  - _process_single_file's three-layer dedup gate (existing-hash check,
    in-process lock, Azure claim row) and the FileUploadOutcome each
    layer returns
  - a real multi-threaded race: N threads uploading byte-identical content
    must produce exactly one PROCESSED/INDEXED outcome
"""

import io
import threading
import time
from unittest.mock import MagicMock

import pytest

from core.models.upload_result import FileUploadOutcome, ReasonCode, Status


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

class FakeUploadFile:
    """Mimics the file-like object _process_single_file expects:
    .name, .getvalue(), .seek()."""

    def __init__(self, name: str, content: bytes):
        self.name = name
        self._buf = io.BytesIO(content)
        self._content = content

    def getvalue(self) -> bytes:
        return self._content

    def seek(self, pos: int) -> None:
        self._buf.seek(pos)


def make_ingest_service(metadata_repo=None, dedup_service=None, **overrides):
    """Build an IngestService with every collaborator mocked.

    Only imports IngestService lazily (after env vars are mocked via the
    mock_env_vars fixture in the calling test) to avoid import-time Azure
    client construction.
    """
    from core.services.ingest_service import IngestService

    metadata_repo = metadata_repo or MagicMock()
    dedup_service = dedup_service or MagicMock()

    kwargs = dict(
        metadata_repo=metadata_repo,
        blob_repo=MagicMock(),
        vector_store=MagicMock(),
        text_splitter=MagicMock(),
        file_processor=MagicMock(),
        dedup_service=dedup_service,
        llm_provider=MagicMock(),
        graph_repo=None,
        search_client=None,
    )
    kwargs.update(overrides)
    return IngestService(**kwargs)


# ---------------------------------------------------------------------------
# In-process lock registry
# ---------------------------------------------------------------------------

def test_acquire_hash_lock_is_exclusive():
    from core.services.ingest_service import _acquire_hash_lock, _release_hash_lock

    file_hash = "lock-exclusive-test-hash-aaa"

    lock1 = _acquire_hash_lock(file_hash)
    assert lock1 is not None, "first acquire must succeed"

    lock2 = _acquire_hash_lock(file_hash)
    assert lock2 is None, "second concurrent acquire of same hash must fail (non-blocking)"

    _release_hash_lock(file_hash, lock1)

    lock3 = _acquire_hash_lock(file_hash)
    assert lock3 is not None, "lock must be re-acquirable after release"
    _release_hash_lock(file_hash, lock3)


def test_acquire_hash_lock_different_hashes_independent():
    from core.services.ingest_service import _acquire_hash_lock, _release_hash_lock

    h1, h2 = "independent-hash-one", "independent-hash-two"

    lock1 = _acquire_hash_lock(h1)
    lock2 = _acquire_hash_lock(h2)

    assert lock1 is not None
    assert lock2 is not None
    assert lock1 is not lock2

    _release_hash_lock(h1, lock1)
    _release_hash_lock(h2, lock2)


def test_release_hash_lock_evicts_when_refcount_drops_to_zero():
    from core.services.ingest_service import (
        _acquire_hash_lock,
        _release_hash_lock,
        _HASH_LOCKS,
        _HASH_LOCKS_REFCOUNT,
    )

    file_hash = "eviction-test-hash"
    lock = _acquire_hash_lock(file_hash)
    assert file_hash in _HASH_LOCKS

    _release_hash_lock(file_hash, lock)

    assert file_hash not in _HASH_LOCKS
    assert file_hash not in _HASH_LOCKS_REFCOUNT


def test_concurrent_threads_race_for_same_hash_lock():
    """Real threads, not mocks: only one of N concurrent acquirers may win."""
    from core.services.ingest_service import _acquire_hash_lock, _release_hash_lock

    file_hash = "thread-race-hash-bbb"
    n_threads = 12
    winners = []
    losers = []
    barrier = threading.Barrier(n_threads)
    results_lock = threading.Lock()

    def worker():
        barrier.wait()  # maximize actual contention
        lock = _acquire_hash_lock(file_hash)
        with results_lock:
            if lock is not None:
                winners.append(lock)
            else:
                losers.append(1)
        if lock is not None:
            time.sleep(0.02)  # hold briefly so losers definitely observe contention
            _release_hash_lock(file_hash, lock)

    threads = [threading.Thread(target=worker) for _ in range(n_threads)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=5)

    assert len(winners) == 1, f"expected exactly 1 winner, got {len(winners)}"
    assert len(losers) == n_threads - 1


# ---------------------------------------------------------------------------
# _process_single_file dedup gate — layer by layer
# ---------------------------------------------------------------------------

def test_process_single_file_empty_file_short_circuits(mock_env_vars):
    dedup = MagicMock()
    svc = make_ingest_service(dedup_service=dedup)

    outcome = svc._process_single_file(
        FakeUploadFile("empty.txt", b""), tags=[], idx=1, total_files=1,
        progress_callback=None,
    )

    assert isinstance(outcome, FileUploadOutcome)
    assert outcome.status == Status.FAILED
    assert outcome.reason_code == ReasonCode.EMPTY_FILE
    # Must short-circuit before ever computing a hash.
    dedup.calculate_hash.assert_not_called()


def test_process_single_file_skips_when_hash_already_in_library(mock_env_vars):
    dedup = MagicMock()
    dedup.calculate_hash.return_value = "deadbeef" * 8
    dedup.check_duplicate.return_value = (
        True,
        {"file_hash": "deadbeef" * 8, "original_filename": "existing.pdf"},
    )
    metadata_repo = MagicMock()
    svc = make_ingest_service(metadata_repo=metadata_repo, dedup_service=dedup)

    outcome = svc._process_single_file(
        FakeUploadFile("dup.pdf", b"identical bytes"), tags=[], idx=1, total_files=1,
        progress_callback=None,
    )

    assert outcome.status == Status.SKIPPED
    assert outcome.reason_code == ReasonCode.DUPLICATE_EXISTING
    assert outcome.duplicate_of is not None
    assert outcome.duplicate_of.filename == "existing.pdf"
    # Must never reach the claim layer for a hash that already has a real row.
    metadata_repo.claim_hash.assert_not_called()


def test_process_single_file_skips_on_inprocess_lock_collision(mock_env_vars):
    from core.services.ingest_service import _acquire_hash_lock, _release_hash_lock

    file_hash = "lock-collision-hash-ccc"
    dedup = MagicMock()
    dedup.calculate_hash.return_value = file_hash
    dedup.check_duplicate.return_value = (False, None)
    metadata_repo = MagicMock()
    svc = make_ingest_service(metadata_repo=metadata_repo, dedup_service=dedup)

    # Simulate "another worker in this process already grabbed the lock".
    held_lock = _acquire_hash_lock(file_hash)
    assert held_lock is not None
    try:
        outcome = svc._process_single_file(
            FakeUploadFile("racer.pdf", b"same content"), tags=[], idx=1, total_files=1,
            progress_callback=None,
        )
        assert outcome.status == Status.SKIPPED
        assert outcome.reason_code == ReasonCode.DUPLICATE_IN_BATCH
        assert outcome.file_hash == file_hash
        # Never reaches the Azure claim layer — the in-process lock gates it first.
        metadata_repo.claim_hash.assert_not_called()
    finally:
        _release_hash_lock(file_hash, held_lock)


def test_process_single_file_skips_on_azure_claim_collision(mock_env_vars):
    file_hash = "claim-collision-hash-ddd"
    dedup = MagicMock()
    dedup.calculate_hash.return_value = file_hash
    dedup.check_duplicate.return_value = (False, None)

    metadata_repo = MagicMock()
    metadata_repo.claim_hash.return_value = False  # cross-process worker already owns it
    svc = make_ingest_service(metadata_repo=metadata_repo, dedup_service=dedup)

    outcome = svc._process_single_file(
        FakeUploadFile("crosser.pdf", b"unique enough content"), tags=[], idx=1, total_files=1,
        progress_callback=None,
    )

    assert outcome.status == Status.SKIPPED
    assert outcome.reason_code == ReasonCode.DUPLICATE_IN_BATCH
    assert outcome.file_hash == file_hash
    metadata_repo.claim_hash.assert_called_once()
    # Failure path: claim was never ours, so we must not try to release it.
    metadata_repo.release_hash.assert_not_called()


def test_process_single_file_releases_claim_and_lock_on_chunking_failure(mock_env_vars):
    file_hash = "chunk-fail-hash-eee"
    dedup = MagicMock()
    dedup.calculate_hash.return_value = file_hash
    dedup.check_duplicate.return_value = (False, None)

    metadata_repo = MagicMock()
    metadata_repo.claim_hash.return_value = True

    file_processor = MagicMock()
    file_processor.detect_file_type.return_value = "pdf"
    file_processor.is_supported.return_value = True
    file_processor.load_document.return_value = [MagicMock(metadata={}, page_content="x")]

    text_splitter = MagicMock()
    text_splitter.split_documents.side_effect = RuntimeError("splitter exploded")

    svc = make_ingest_service(
        metadata_repo=metadata_repo,
        dedup_service=dedup,
        file_processor=file_processor,
        text_splitter=text_splitter,
    )
    svc._cleanup_failed_ingest = MagicMock()

    outcome = svc._process_single_file(
        FakeUploadFile("breaks.pdf", b"some pdf bytes here"), tags=[], idx=1, total_files=1,
        progress_callback=None,
    )

    assert outcome.status == Status.FAILED
    assert outcome.reason_code == ReasonCode.CHUNKING_FAILED
    assert outcome.file_hash == file_hash

    # L2: failure cleanup is centralized through _cleanup_failed_ingest (mocked
    # here). chunking_failed is RETRYABLE and the blob was already uploaded, so
    # cleanup must be asked to KEEP the blob (delete_blob=False) while still
    # rolling back chunks + releasing the claim.
    svc._cleanup_failed_ingest.assert_called_once()
    _, cleanup_kwargs = svc._cleanup_failed_ingest.call_args
    assert cleanup_kwargs.get("delete_blob") is False
    # finalize_hash must NOT be called — nothing was successfully indexed.
    metadata_repo.finalize_hash.assert_not_called()


def test_process_single_file_success_finalizes_and_does_not_release(mock_env_vars):
    file_hash = "success-hash-fff"
    dedup = MagicMock()
    dedup.calculate_hash.return_value = file_hash
    dedup.check_duplicate.return_value = (False, None)

    metadata_repo = MagicMock()
    metadata_repo.claim_hash.return_value = True

    fake_doc = MagicMock()
    fake_doc.metadata = {}
    fake_doc.page_content = "hello world"

    file_processor = MagicMock()
    file_processor.detect_file_type.return_value = "pdf"
    file_processor.is_supported.return_value = True
    file_processor.load_document.return_value = [fake_doc]

    fake_chunk = MagicMock()
    fake_chunk.metadata = {}
    text_splitter = MagicMock()
    text_splitter.split_documents.return_value = [fake_chunk]

    vector_store = MagicMock()
    vector_store.add_documents.return_value = ["chunk-id-1"]

    svc = make_ingest_service(
        metadata_repo=metadata_repo,
        dedup_service=dedup,
        file_processor=file_processor,
        text_splitter=text_splitter,
        vector_store=vector_store,
    )
    # Stub enrichment + helper steps so this test isolates the claim lifecycle.
    svc._patch_anonymization_field = MagicMock()
    svc._generate_and_save_summary = MagicMock()
    svc._extract_and_save_entities = MagicMock()
    svc._classify_document_type = MagicMock()

    outcome = svc._process_single_file(
        FakeUploadFile("ok.pdf", b"valid pdf bytes"), tags=["t1"], idx=1, total_files=1,
        progress_callback=None,
    )

    assert outcome.status == Status.PROCESSED
    assert outcome.reason_code == ReasonCode.INDEXED
    assert outcome.file_hash == file_hash
    assert outcome.chunks == 1

    metadata_repo.finalize_hash.assert_called_once()
    finalize_args = metadata_repo.finalize_hash.call_args[0]
    assert finalize_args[0] == file_hash

    # Ownership transferred to finalize_hash — must NOT also release.
    metadata_repo.release_hash.assert_not_called()


# ---------------------------------------------------------------------------
# True multi-threaded race through _process_single_file
# ---------------------------------------------------------------------------

class FakeAzureTable:
    """Minimal stand-in for the Azure Table claim semantics:
    create_entity raises on a (PartitionKey, RowKey) collision, exactly the
    behaviour _process_single_file's claim layer depends on for cross-thread
    mutual exclusion."""

    def __init__(self):
        self._rows = {}
        self._guard = threading.Lock()

    def claim_hash(self, file_hash, filename):
        with self._guard:
            key = (file_hash, "__claim__")
            if key in self._rows:
                return False
            self._rows[key] = {"original_filename": filename}
            return True

    def finalize_hash(self, file_hash, metadata):
        with self._guard:
            self._rows[(file_hash, "real")] = metadata
            self._rows.pop((file_hash, "__claim__"), None)

    def release_hash(self, file_hash):
        with self._guard:
            return self._rows.pop((file_hash, "__claim__"), None) is not None

    def get_file_by_hash(self, file_hash):
        with self._guard:
            return self._rows.get((file_hash, "real"))

    def real_row_count(self, file_hash):
        with self._guard:
            return sum(1 for (h, rk) in self._rows if h == file_hash and rk == "real")


def test_concurrent_uploads_of_identical_content_index_exactly_once(mock_env_vars):
    """The actual race scenario from the bug report: N threads upload the
    SAME bytes simultaneously. Exactly one must reach PROCESSED/INDEXED;
    the rest must be cleanly SKIPPED with a structured reason — never a
    duplicate index entry, never an unhandled exception."""
    content = b"identical content uploaded N times concurrently"
    n_threads = 6

    table = FakeAzureTable()

    class RacingMetadataRepo:
        def get_file_by_hash(self, h):
            return table.get_file_by_hash(h)

        def claim_hash(self, h, name):
            return table.claim_hash(h, name)

        def finalize_hash(self, h, metadata):
            table.finalize_hash(h, metadata)

        def release_hash(self, h):
            return table.release_hash(h)

    metadata_repo = RacingMetadataRepo()

    from core.processing.deduplication import DeduplicationService
    real_dedup = DeduplicationService(metadata_repo)

    fake_doc = MagicMock()
    fake_doc.metadata = {}
    fake_doc.page_content = "shared text"

    file_processor = MagicMock()
    file_processor.detect_file_type.return_value = "pdf"
    file_processor.is_supported.return_value = True
    file_processor.load_document.return_value = [fake_doc]

    fake_chunk = MagicMock()
    fake_chunk.metadata = {}
    text_splitter = MagicMock()
    text_splitter.split_documents.return_value = [fake_chunk]

    vector_store = MagicMock()
    vector_store.add_documents.return_value = ["chunk-id-shared"]

    outcomes = []
    outcomes_lock = threading.Lock()
    barrier = threading.Barrier(n_threads)

    def worker(idx):
        svc = make_ingest_service(
            metadata_repo=metadata_repo,
            dedup_service=real_dedup,
            file_processor=file_processor,
            text_splitter=text_splitter,
            vector_store=vector_store,
        )
        svc._patch_anonymization_field = MagicMock()
        svc._generate_and_save_summary = MagicMock()
        svc._extract_and_save_entities = MagicMock()
        svc._classify_document_type = MagicMock()

        barrier.wait()
        outcome = svc._process_single_file(
            FakeUploadFile(f"racer-{idx}.pdf", content),
            tags=[], idx=idx, total_files=n_threads, progress_callback=None,
        )
        with outcomes_lock:
            outcomes.append(outcome)

    threads = [threading.Thread(target=worker, args=(i,)) for i in range(n_threads)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=15)

    assert len(outcomes) == n_threads

    processed = [o for o in outcomes if o.status == Status.PROCESSED]
    skipped = [o for o in outcomes if o.status == Status.SKIPPED]
    failed = [o for o in outcomes if o.status == Status.FAILED]

    assert failed == [], f"no thread should hard-fail: {[ (f.filename, f.reason_code, f.reason_detail) for f in failed ]}"
    assert len(processed) == 1, (
        f"expected exactly ONE indexed outcome (race must be serialized), got "
        f"{len(processed)}: {[p.filename for p in processed]}"
    )
    assert len(skipped) == n_threads - 1
    for s in skipped:
        assert s.reason_code in (ReasonCode.DUPLICATE_IN_BATCH, ReasonCode.DUPLICATE_EXISTING)
        assert s.file_hash == processed[0].file_hash

    # The whole point of the fix: exactly one real row landed in the table —
    # never two index entries for the same content.
    assert table.real_row_count(processed[0].file_hash) == 1
