"""Tests for L1 (encoding-robust text loader), L2 (blob-before-extract +
retry-aware cleanup) and L3 (is_retryable taxonomy).

These three layers fix the reported chain:
  cp1252 .txt fails to parse → extract step raised → (old order) no blob
  stored → "Retry" shows but the blob is missing → "Original blob is missing
  or empty; cannot retry."
"""

from unittest.mock import MagicMock

import pytest

from core.models.upload_result import (
    FileUploadOutcome,
    ReasonCode,
    Status,
    REASON_REGISTRY,
)


# ===========================================================================
# L1 — encoding-robust text loader
# ===========================================================================

def test_load_text_decodes_cp1252_smart_quotes(tmp_path):
    """The exact failure mode: a .txt saved as Windows-1252 with smart quotes
    is invalid UTF-8. Loader must fall back to cp1252 and decode cleanly."""
    from core.processing.file_processor import MultiFormatProcessor

    # 0x93/0x94 = cp1252 curly double quotes; 0x92 = curly apostrophe.
    raw = b"The \x93Agreement\x94 between Sparta\x92s team and Company."
    p = tmp_path / "win.txt"
    p.write_bytes(raw)

    docs = MultiFormatProcessor()._load_text(str(p))

    assert len(docs) == 1
    text = docs[0].page_content
    assert "“Agreement”" in text  # decoded curly quotes “ ”
    assert "Sparta’s" in text          # decoded apostrophe ’
    assert "�" not in text             # no replacement char / mojibake


def test_load_text_plain_utf8_still_works(tmp_path):
    from core.processing.file_processor import MultiFormatProcessor

    p = tmp_path / "plain.txt"
    p.write_text("Hello UTF-8 world — em dash and ✓ check.", encoding="utf-8")

    docs = MultiFormatProcessor()._load_text(str(p))
    assert "Hello UTF-8 world" in docs[0].page_content
    assert "✓" in docs[0].page_content


def test_load_text_latin1_last_resort_never_raises(tmp_path):
    """Arbitrary high bytes that aren't valid UTF-8 must still load (latin-1
    maps every byte), never hard-fail."""
    from core.processing.file_processor import MultiFormatProcessor

    p = tmp_path / "binary_ish.txt"
    p.write_bytes(bytes(range(0x80, 0x100)) + b"\nreadable tail")

    docs = MultiFormatProcessor()._load_text(str(p))
    assert len(docs) == 1
    assert "readable tail" in docs[0].page_content


# ===========================================================================
# L3 — is_retryable taxonomy
# ===========================================================================

@pytest.mark.parametrize("code,expected", [
    (ReasonCode.INDEXED, False),
    (ReasonCode.DUPLICATE_EXISTING, False),
    (ReasonCode.DUPLICATE_IN_BATCH, False),
    (ReasonCode.EMPTY_FILE, False),
    (ReasonCode.UNSUPPORTED_TYPE, False),
    (ReasonCode.BLOB_UPLOAD_FAILED, False),
    (ReasonCode.CHUNKING_FAILED, True),
    (ReasonCode.INDEXING_FAILED, True),
    (ReasonCode.METADATA_SAVE_FAILED, True),
    (ReasonCode.INGEST_FAILED_UNKNOWN, True),
])
def test_reason_retryable_matrix(code, expected):
    """Only downstream-of-blob failures are retryable. Pre-blob failures
    (empty/unsupported/blob-upload) and successes/skips are not."""
    assert REASON_REGISTRY[code].retryable is expected


def test_outcome_exposes_is_retryable_and_serializes_it():
    o = FileUploadOutcome(
        filename="x.pdf", file_id="1",
        status=Status.FAILED, reason_code=ReasonCode.METADATA_SAVE_FAILED,
    )
    assert o.is_retryable is True
    assert o.as_event_payload()["is_retryable"] is True
    assert o.as_dict()["is_retryable"] is True

    o2 = FileUploadOutcome(
        filename="x.txt", file_id="2",
        status=Status.FAILED, reason_code=ReasonCode.UNSUPPORTED_TYPE,
    )
    assert o2.is_retryable is False
    assert o2.as_event_payload()["is_retryable"] is False


# ===========================================================================
# L2 — blob-before-extract + retry-aware cleanup
# ===========================================================================

class FakeUploadFile:
    def __init__(self, name, content):
        self.name = name
        self._content = content

    def getvalue(self):
        return self._content

    def seek(self, _):
        return None


def make_ingest_service(**overrides):
    from core.services.ingest_service import IngestService

    kwargs = dict(
        metadata_repo=MagicMock(),
        blob_repo=MagicMock(),
        vector_store=MagicMock(),
        text_splitter=MagicMock(),
        file_processor=MagicMock(),
        dedup_service=MagicMock(),
        llm_provider=MagicMock(),
        graph_repo=None,
        search_client=None,
    )
    kwargs.update(overrides)
    return IngestService(**kwargs)


def _base_mocks(file_hash):
    dedup = MagicMock()
    dedup.calculate_hash.return_value = file_hash
    dedup.check_duplicate.return_value = (False, None)
    metadata_repo = MagicMock()
    metadata_repo.claim_hash.return_value = True
    return dedup, metadata_repo


def test_blob_uploaded_before_extract(mock_env_vars):
    """L2 core: blob.upload must happen BEFORE file_processor.load_document,
    so a later extract failure still leaves the original stored."""
    file_hash = "order-hash-1"
    dedup, metadata_repo = _base_mocks(file_hash)

    call_order = []
    blob_repo = MagicMock()
    blob_repo.upload.side_effect = lambda *a, **k: call_order.append("blob_upload")

    file_processor = MagicMock()
    file_processor.detect_file_type.return_value = "pdf"
    file_processor.is_supported.return_value = True
    file_processor.load_document.side_effect = lambda *a, **k: (
        call_order.append("extract") or [MagicMock(metadata={}, page_content="t")]
    )

    fake_chunk = MagicMock(); fake_chunk.metadata = {}
    text_splitter = MagicMock(); text_splitter.split_documents.return_value = [fake_chunk]
    vector_store = MagicMock(); vector_store.add_documents.return_value = ["c1"]

    svc = make_ingest_service(
        dedup_service=dedup, metadata_repo=metadata_repo, blob_repo=blob_repo,
        file_processor=file_processor, text_splitter=text_splitter,
        vector_store=vector_store,
    )
    svc._patch_anonymization_field = MagicMock()
    svc._generate_and_save_summary = MagicMock()
    svc._extract_and_save_entities = MagicMock()
    svc._classify_document_type = MagicMock()

    svc._process_single_file(
        FakeUploadFile("doc.pdf", b"bytes"), [], 1, 1, progress_callback=None,
    )

    assert call_order[:2] == ["blob_upload", "extract"], (
        f"blob upload must precede extract, got {call_order}"
    )


def test_extract_failure_keeps_no_blob_when_unsupported(mock_env_vars):
    """Unsupported type = NOT retryable → finally must DELETE the blob it
    uploaded, so storage isn't polluted by junk files."""
    file_hash = "unsupported-hash"
    dedup, metadata_repo = _base_mocks(file_hash)
    blob_repo = MagicMock()

    file_processor = MagicMock()
    # detect/convert raises → UNSUPPORTED_TYPE path
    file_processor.detect_file_type.side_effect = RuntimeError("weird format")

    svc = make_ingest_service(
        dedup_service=dedup, metadata_repo=metadata_repo, blob_repo=blob_repo,
        file_processor=file_processor,
    )

    outcome = svc._process_single_file(
        FakeUploadFile("weird.xyz", b"bytes"), [], 1, 1, progress_callback=None,
    )

    assert outcome.status == Status.FAILED
    assert outcome.reason_code == ReasonCode.UNSUPPORTED_TYPE
    assert outcome.is_retryable is False
    # Blob was uploaded (before extract) then deleted in cleanup.
    blob_repo.upload.assert_called_once()
    blob_repo.delete.assert_called_once()
    deleted_name = blob_repo.delete.call_args[0][0]
    assert deleted_name == f"{file_hash}_weird.xyz"
    metadata_repo.release_hash.assert_called()


def test_metadata_save_failure_keeps_blob_for_retry(mock_env_vars):
    """metadata_save_failed = retryable → finally must KEEP the blob (retry
    needs it) but roll back the indexed chunks (so retry re-indexes clean)."""
    file_hash = "retryable-hash"
    dedup, metadata_repo = _base_mocks(file_hash)
    metadata_repo.finalize_hash.side_effect = RuntimeError("table throttled")

    blob_repo = MagicMock()

    fake_doc = MagicMock(); fake_doc.metadata = {}; fake_doc.page_content = "t"
    file_processor = MagicMock()
    file_processor.detect_file_type.return_value = "pdf"
    file_processor.is_supported.return_value = True
    file_processor.load_document.return_value = [fake_doc]

    fake_chunk = MagicMock(); fake_chunk.metadata = {}
    text_splitter = MagicMock(); text_splitter.split_documents.return_value = [fake_chunk]
    vector_store = MagicMock(); vector_store.add_documents.return_value = ["c1", "c2"]

    svc = make_ingest_service(
        dedup_service=dedup, metadata_repo=metadata_repo, blob_repo=blob_repo,
        file_processor=file_processor, text_splitter=text_splitter,
        vector_store=vector_store,
    )
    svc._patch_anonymization_field = MagicMock()
    svc._generate_and_save_summary = MagicMock()
    svc._extract_and_save_entities = MagicMock()
    svc._classify_document_type = MagicMock()

    outcome = svc._process_single_file(
        FakeUploadFile("ok.pdf", b"bytes"), [], 1, 1, progress_callback=None,
    )

    assert outcome.status == Status.FAILED
    assert outcome.reason_code == ReasonCode.METADATA_SAVE_FAILED
    assert outcome.is_retryable is True
    # Blob KEPT (no delete) so retry_from_blob can find it.
    blob_repo.upload.assert_called_once()
    blob_repo.delete.assert_not_called()
    # Chunks rolled back (no search_client → per-id vector_store.delete).
    assert vector_store.delete.called
    # Claim released so a retry can re-claim.
    metadata_repo.release_hash.assert_called()


def test_blob_upload_failure_is_not_retryable(mock_env_vars):
    """If the blob write itself fails there is nothing to retry from."""
    file_hash = "blobfail-hash"
    dedup, metadata_repo = _base_mocks(file_hash)
    blob_repo = MagicMock()
    blob_repo.upload.side_effect = RuntimeError("storage 503")

    svc = make_ingest_service(
        dedup_service=dedup, metadata_repo=metadata_repo, blob_repo=blob_repo,
    )

    outcome = svc._process_single_file(
        FakeUploadFile("x.pdf", b"bytes"), [], 1, 1, progress_callback=None,
    )

    assert outcome.status == Status.FAILED
    assert outcome.reason_code == ReasonCode.BLOB_UPLOAD_FAILED
    assert outcome.is_retryable is False
    # Nothing to delete (upload never succeeded); claim released.
    blob_repo.delete.assert_not_called()
    metadata_repo.release_hash.assert_called()


def test_successful_ingest_uploads_blob_and_finalizes(mock_env_vars):
    file_hash = "success-hash-l2"
    dedup, metadata_repo = _base_mocks(file_hash)
    blob_repo = MagicMock()

    fake_doc = MagicMock(); fake_doc.metadata = {}; fake_doc.page_content = "t"
    file_processor = MagicMock()
    file_processor.detect_file_type.return_value = "pdf"
    file_processor.is_supported.return_value = True
    file_processor.load_document.return_value = [fake_doc]

    fake_chunk = MagicMock(); fake_chunk.metadata = {}
    text_splitter = MagicMock(); text_splitter.split_documents.return_value = [fake_chunk]
    vector_store = MagicMock(); vector_store.add_documents.return_value = ["c1"]

    svc = make_ingest_service(
        dedup_service=dedup, metadata_repo=metadata_repo, blob_repo=blob_repo,
        file_processor=file_processor, text_splitter=text_splitter,
        vector_store=vector_store,
    )
    svc._patch_anonymization_field = MagicMock()
    svc._generate_and_save_summary = MagicMock()
    svc._extract_and_save_entities = MagicMock()
    svc._classify_document_type = MagicMock()

    outcome = svc._process_single_file(
        FakeUploadFile("ok.pdf", b"bytes"), [], 1, 1, progress_callback=None,
    )

    assert outcome.status == Status.PROCESSED
    assert outcome.is_retryable is False  # success is not "retryable"
    blob_repo.upload.assert_called_once()
    blob_repo.delete.assert_not_called()
    metadata_repo.finalize_hash.assert_called_once()
    metadata_repo.release_hash.assert_not_called()  # ownership transferred
