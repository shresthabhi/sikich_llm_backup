"""Tests for the Replace (re-upload) feature.

Covers:
- name-conflict SSE payload (single vs. ambiguous multi-candidate)
- get_files_by_filename: OData escaping, most-recent-first sort, error re-raise
- IngestService._process_single_file: name-conflict detection emits candidates
- orchestrator.replace_file: happy path, ingest-fail-keeps-old, tag carryover,
  missing-old-doc raises
"""

from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest


# ── SSE conflict payload (api/routers/documents.py) ─────────────────────────

def test_conflict_payload_single_candidate_is_simple():
    from api.routers.documents import _build_conflict_payload

    candidates = [{"file_hash": "h1", "original_filename": "report.pdf"}]
    payload = _build_conflict_payload("report.pdf", candidates)

    assert payload["status"] == "name_conflict"
    assert payload["reason"] == "name_conflict"
    assert payload["candidates"] == candidates
    # Single match → no "choose which" ambiguity wording.
    assert "choose" not in payload["message"].lower()


def test_conflict_payload_multiple_candidates_warns_to_pick():
    from api.routers.documents import _build_conflict_payload

    candidates = [
        {"file_hash": "h1", "original_filename": "report.pdf"},
        {"file_hash": "h2", "original_filename": "report.pdf"},
    ]
    payload = _build_conflict_payload("report.pdf", candidates)

    assert payload["reason"] == "name_conflict"
    assert len(payload["candidates"]) == 2
    # Ambiguity must be surfaced — user picks which to replace.
    assert "2" in payload["message"]
    assert "choose" in payload["message"].lower() or "which" in payload["message"].lower()


def test_conflict_payload_handles_none_candidates():
    from api.routers.documents import _build_conflict_payload

    payload = _build_conflict_payload("report.pdf", None)

    assert payload["candidates"] == []
    assert payload["status"] == "name_conflict"


# ── get_files_by_filename (metadata_manager) ────────────────────────────────

def test_get_files_by_filename_escapes_single_quotes(monkeypatch):
    from core.repositories.metadata_manager import FileMetadataManager

    mgr = FileMetadataManager.__new__(FileMetadataManager)
    mgr.table_client = MagicMock()
    mgr.table_client.query_entities.return_value = []

    mgr.get_files_by_filename("O'Brien's report.pdf")

    # OData escapes a single quote by doubling it. Stem of the input is
    # "O'Brien's report"; both stem and trailing-dot prefix must be escaped.
    called_filter = mgr.table_client.query_entities.call_args[0][0]
    assert "O''Brien''s report." in called_filter
    assert "O''Brien''s report'" in called_filter  # exact-stem fallback


def test_get_files_by_filename_matches_across_extensions(monkeypatch):
    """Uploading report.docx should surface report.pdf (and vice versa) —
    same logical document, different extension."""
    from core.repositories import metadata_manager
    from core.repositories.metadata_manager import FileMetadataManager

    entities = [
        {
            "file_hash": "old",
            "original_filename": "report.pdf",
            "upload_timestamp": "2026-01-01T00:00:00",
        },
        {
            "file_hash": "new",
            "original_filename": "report.docx",
            "upload_timestamp": "2026-03-01T00:00:00",
        },
        # Different stem — must NOT match "report".
        {
            "file_hash": "other",
            "original_filename": "report-summary.pdf",
            "upload_timestamp": "2026-02-01T00:00:00",
        },
    ]

    mgr = FileMetadataManager.__new__(FileMetadataManager)
    mgr.table_client = MagicMock()
    mgr.table_client.query_entities.return_value = entities

    monkeypatch.setattr(
        metadata_manager.FileMetadata,
        "from_table_entity",
        classmethod(lambda cls, e: SimpleNamespace(to_dict=lambda: e)),
    )

    result = mgr.get_files_by_filename("Report.txt")  # also tests case-insensitive

    # report-summary excluded; report.pdf + report.docx returned, newest first.
    assert [r["file_hash"] for r in result] == ["new", "old"]


def test_get_files_by_filename_reraises_on_error():
    from core.repositories.metadata_manager import FileMetadataManager

    mgr = FileMetadataManager.__new__(FileMetadataManager)
    mgr.table_client = MagicMock()
    mgr.table_client.query_entities.side_effect = RuntimeError("Table Storage down")

    # Must bubble — a swallowed error here would let a name conflict slip
    # through and silently create a duplicate-named document.
    with pytest.raises(RuntimeError):
        mgr.get_files_by_filename("report.pdf")


# ── IngestService._process_single_file name-conflict branch ─────────────────

class _FakeFile:
    def __init__(self, name: str, content: bytes):
        self.name = name
        self._content = content

    def getvalue(self) -> bytes:
        return self._content


def _make_ingest_service():
    from core.services.ingest_service import IngestService

    svc = IngestService.__new__(IngestService)
    svc.logger = MagicMock()
    svc.dedup_service = MagicMock()
    svc.metadata_repo = MagicMock()
    return svc


def test_process_single_file_emits_name_conflict_with_candidates():
    svc = _make_ingest_service()
    svc.dedup_service.calculate_hash.return_value = "newhash"
    svc.dedup_service.check_duplicate.return_value = (False, None)
    svc.metadata_repo.find_by_filename.return_value = [
        {
            "file_hash": "oldhash",
            "original_filename": "report.pdf",
            "upload_timestamp": "2026-01-01T00:00:00",
            "file_size": 1234,
        },
    ]

    result = svc._process_single_file(
        _FakeFile("report.pdf", b"new content"), [], 1, 1, None,
    )

    assert result["status"] == "name_conflict"
    assert result["reason"] == "name_conflict"
    assert result["data"]["filename"] == "report.pdf"
    candidates = result["data"]["candidates"]
    assert len(candidates) == 1
    assert candidates[0]["file_hash"] == "oldhash"
    assert candidates[0]["file_size"] == 1234


def test_process_single_file_skip_conflict_check_bypasses_lookup():
    svc = _make_ingest_service()
    svc.dedup_service.calculate_hash.return_value = "newhash"
    svc.dedup_service.check_duplicate.return_value = (False, None)
    svc.metadata_repo.find_by_filename.side_effect = AssertionError(
        "find_by_filename must not be called when skip_conflict_check=True"
    )
    # Force a clean stop after the bypass so we don't run the full pipeline.
    svc.file_processor = MagicMock()
    svc.file_processor.detect_file_type.side_effect = RuntimeError("stop here")

    result = svc._process_single_file(
        _FakeFile("report.pdf", b"new content"), [], 1, 1, None,
        skip_conflict_check=True,
    )

    # Lookup was skipped (no AssertionError); pipeline proceeded past the
    # conflict gate and failed later, which is fine for this test.
    assert result["status"] == "failed"


def test_process_single_file_lookup_failure_does_not_treat_as_new():
    svc = _make_ingest_service()
    svc.dedup_service.calculate_hash.return_value = "newhash"
    svc.dedup_service.check_duplicate.return_value = (False, None)
    svc.metadata_repo.find_by_filename.side_effect = RuntimeError("lookup boom")

    result = svc._process_single_file(
        _FakeFile("report.pdf", b"new content"), [], 1, 1, None,
    )

    # A failed lookup must NOT silently fall through to ingestion.
    assert result["status"] == "failed"
    assert result["reason"] == "name_lookup_failed"


# ── orchestrator.replace_file ───────────────────────────────────────────────

def _make_orchestrator():
    from core.orchestrator import EnhancedAzureRAGOrchestrator

    orch = EnhancedAzureRAGOrchestrator.__new__(EnhancedAzureRAGOrchestrator)
    orch.logger = MagicMock()
    orch.file_service = MagicMock()
    orch.ingest_service = MagicMock()
    return orch


def test_replace_file_happy_path_ingests_then_deletes_old():
    orch = _make_orchestrator()
    orch.file_service.metadata_repo.get_by_hash.return_value = {"tags": ["legal", "2026"]}
    orch.ingest_service._process_single_file.return_value = {
        "status": "processed", "file_hash": "newhash", "chunks": 7,
    }

    result = orch.replace_file("oldhash", _FakeFile("report.pdf", b"x"))

    assert result["replaced"] is True
    assert result["new_file_hash"] == "newhash"
    assert result["chunks"] == 7
    # Old doc deleted only after a successful new ingest.
    orch.file_service.delete_file.assert_called_once_with("oldhash")


def test_replace_file_carries_old_tags():
    orch = _make_orchestrator()
    orch.file_service.metadata_repo.get_by_hash.return_value = {"tags": ["legal", "2026"]}
    orch.ingest_service._process_single_file.return_value = {
        "status": "processed", "file_hash": "newhash", "chunks": 1,
    }

    orch.replace_file("oldhash", _FakeFile("report.pdf", b"x"))

    # Tags from the old doc are passed into the new ingest.
    call = orch.ingest_service._process_single_file.call_args
    assert call.args[1] == ["legal", "2026"]
    assert call.kwargs["skip_conflict_check"] is True


def test_replace_file_keeps_old_when_ingest_fails():
    orch = _make_orchestrator()
    orch.file_service.metadata_repo.get_by_hash.return_value = {"tags": []}
    orch.ingest_service._process_single_file.return_value = {
        "status": "failed", "reason": "extraction_failed", "message": "bad pdf",
    }

    result = orch.replace_file("oldhash", _FakeFile("report.pdf", b"x"))

    assert result["replaced"] is False
    assert result["reason"] == "extraction_failed"
    # Old doc must survive a failed replace — no data loss.
    orch.file_service.delete_file.assert_not_called()


def test_replace_file_raises_when_old_doc_missing():
    orch = _make_orchestrator()
    orch.file_service.metadata_repo.get_by_hash.return_value = None

    with pytest.raises(ValueError):
        orch.replace_file("missinghash", _FakeFile("report.pdf", b"x"))


# ── FileService.rename_file ─────────────────────────────────────────────────

def _make_file_service():
    from core.services.file_service import FileService

    svc = FileService.__new__(FileService)
    svc.logger = MagicMock()
    svc.metadata_repo = MagicMock()
    # BaseService helpers are no-ops here.
    svc._log_operation_start = MagicMock()
    svc._log_operation_end = MagicMock()
    svc._handle_error = lambda op, e, **k: e
    return svc


def test_rename_file_updates_only_original_filename():
    svc = _make_file_service()
    svc.metadata_repo.get_by_hash.return_value = {
        "file_hash": "h1",
        "original_filename": "old_name.pdf",
    }

    result = svc.rename_file("h1", "new_name.pdf")

    assert result == {
        "old_filename": "old_name.pdf",
        "new_filename": "new_name.pdf",
        "file_hash": "h1",
    }
    # Exactly one metadata write, only the filename column.
    svc.metadata_repo.update_metadata.assert_called_once_with(
        "h1", {"original_filename": "new_name.pdf"}
    )


def test_rename_file_is_noop_when_name_unchanged():
    """No write when the new name matches the stored one — avoids needless
    Table Storage churn (and silent no-op feedback in the UI)."""
    svc = _make_file_service()
    svc.metadata_repo.get_by_hash.return_value = {
        "file_hash": "h1",
        "original_filename": "report.pdf",
    }

    svc.rename_file("h1", "report.pdf")

    svc.metadata_repo.update_metadata.assert_not_called()


def test_rename_file_rejects_empty_name():
    svc = _make_file_service()
    with pytest.raises(ValueError):
        svc.rename_file("h1", "   ")


def test_rename_file_raises_when_doc_missing():
    svc = _make_file_service()
    svc.metadata_repo.get_by_hash.return_value = None
    with pytest.raises(ValueError):
        svc.rename_file("missing", "x.pdf")
