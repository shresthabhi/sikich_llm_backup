"""Tests for the duplicate/fail SSE message enrichment.

Covers the friendly skip/fail reasons surfaced on the Files upload panel:
- duplicate (same name, and same content under a different name)
- duplicate_in_batch
- empty-file rejection
- failed-lookup propagation (no silent "treat as new")
"""

import pytest


# ── SSE payload builders (api/routers/documents.py) ─────────────────────────

def test_skip_payload_same_name_says_already_uploaded():
    from api.routers.documents import _build_skip_payload

    existing = {"original_filename": "report.pdf", "upload_timestamp": "2026-02-01T10:00:00"}
    payload = _build_skip_payload("report.pdf", existing, in_batch=False)

    assert payload["status"] == "skipped"
    assert payload["reason"] == "duplicate"
    assert "already uploaded" in payload["message"].lower()
    assert payload["existing"]["original_filename"] == "report.pdf"
    assert payload["existing"]["upload_timestamp"] == "2026-02-01T10:00:00"


def test_skip_payload_different_name_names_the_original():
    from api.routers.documents import _build_skip_payload

    existing = {"original_filename": "report.pdf", "upload_timestamp": "2026-02-01T10:00:00"}
    payload = _build_skip_payload("report_v2.pdf", existing, in_batch=False)

    assert payload["reason"] == "duplicate"
    assert "report.pdf" in payload["message"]


def test_skip_payload_in_batch_is_distinguished():
    from api.routers.documents import _build_skip_payload

    existing = {"original_filename": "a.pdf"}
    payload = _build_skip_payload("a.pdf", existing, in_batch=True)

    assert payload["reason"] == "duplicate_in_batch"
    assert "batch" in payload["message"].lower()


def test_fail_payload_prefers_real_message_over_generic():
    from api.routers.documents import _build_fail_payload

    payload = _build_fail_payload("x.pdf", "extraction_failed", "x.pdf: PDF is encrypted")

    assert payload["status"] == "failed"
    assert payload["reason"] == "extraction_failed"
    assert "encrypted" in payload["message"]
    # Legacy field kept for older consumers.
    assert payload["error"] == payload["message"]


def test_fail_payload_falls_back_to_reason_message():
    from api.routers.documents import _build_fail_payload

    payload = _build_fail_payload("x.pdf", "empty_file", None)

    assert payload["reason"] == "empty_file"
    assert "empty" in payload["message"].lower()
    # Never the old useless "Unknown error".
    assert "unknown error" not in payload["message"].lower()


def test_fail_payload_unknown_reason_has_human_default():
    from api.routers.documents import _build_fail_payload

    payload = _build_fail_payload("x.pdf", None, None)

    assert payload["reason"] == "unknown"
    assert payload["message"]  # non-empty
    assert "unknown error" not in payload["message"].lower()


# ── dedup lookup error propagation (metadata_manager) ───────────────────────

def test_get_file_by_hash_reraises_transient_errors():
    from unittest.mock import MagicMock
    from core.repositories.metadata_manager import FileMetadataManager

    mgr = FileMetadataManager.__new__(FileMetadataManager)
    mgr.table_client = MagicMock()
    mgr.table_client.query_entities.side_effect = RuntimeError("Table Storage timeout")

    # A transient failure must bubble — NOT be swallowed into a false "not found",
    # which would let the dedup path re-index an existing document.
    with pytest.raises(RuntimeError):
        mgr.get_file_by_hash("abc123")
