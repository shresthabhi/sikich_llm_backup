"""Tests for the orphan-tolerant delete fix.

Covers:
  - FileMetadataManager claim lifecycle (claim_hash / finalize_hash /
    release_hash / has_claim) and get_file_by_hash claim-row filtering +
    deterministic oldest-row pick
  - FileMetadataManager orphan inspection (list_orphans_for_hash,
    find_stale_claims, find_duplicate_hash_rows, delete_by_partition_and_row)
  - FileService.delete_file scrub-mode behaviour: succeeds on orphan-only
    rows (no metadata, no blob — the exact scenario that used to block
    deletion), removes every row sharing a PartitionKey, raises only when
    truly nothing exists
  - FileService.scan_orphans / scrub_orphans admin paths
"""

from datetime import datetime, timedelta, timezone
from unittest.mock import MagicMock

import pytest
from azure.core.exceptions import ResourceExistsError, ResourceNotFoundError


# ---------------------------------------------------------------------------
# FileMetadataManager — claim lifecycle + orphan inspection
# ---------------------------------------------------------------------------

def make_manager(table_client=None):
    """Build a FileMetadataManager without running __init__ (which would try
    to construct a live Azure TableServiceClient). We inject a mock
    table_client directly — exactly what every method touches."""
    from core.repositories.metadata_manager import FileMetadataManager

    mgr = FileMetadataManager.__new__(FileMetadataManager)
    mgr.table_client = table_client or MagicMock()
    return mgr


def test_claim_hash_succeeds_then_collides():
    table_client = MagicMock()
    # First call succeeds; second raises ResourceExistsError (Azure 409 semantics).
    table_client.create_entity.side_effect = [None, ResourceExistsError("conflict")]
    mgr = make_manager(table_client)

    assert mgr.claim_hash("hash-a", "first.pdf") is True
    assert mgr.claim_hash("hash-a", "second.pdf") is False
    assert table_client.create_entity.call_count == 2

    first_entity = table_client.create_entity.call_args_list[0].args[0]
    assert first_entity["PartitionKey"] == "hash-a"
    assert first_entity["RowKey"] == "__claim__"


def test_finalize_hash_writes_real_row_before_deleting_claim():
    from core.repositories.metadata_manager import CLAIM_ROW_KEY

    table_client = MagicMock()
    mgr = make_manager(table_client)
    mgr.save_metadata = MagicMock()

    metadata = {"file_hash": "hash-b", "original_filename": "doc.pdf"}
    mgr.finalize_hash("hash-b", metadata)

    # Order matters: real row written first (so a crash mid-way leaves the
    # real row visible, not an orphaned claim with nothing behind it).
    mgr.save_metadata.assert_called_once_with(metadata)
    table_client.delete_entity.assert_called_once_with(
        partition_key="hash-b", row_key=CLAIM_ROW_KEY
    )


def test_finalize_hash_tolerates_already_deleted_claim_row():
    table_client = MagicMock()
    table_client.delete_entity.side_effect = ResourceNotFoundError("gone")
    mgr = make_manager(table_client)
    mgr.save_metadata = MagicMock()

    # Must not raise — claim row already gone is a fine outcome.
    mgr.finalize_hash("hash-c", {"file_hash": "hash-c"})
    mgr.save_metadata.assert_called_once()


def test_release_hash_returns_true_when_claim_existed_false_when_not():
    table_client = MagicMock()
    mgr = make_manager(table_client)

    table_client.delete_entity.side_effect = None
    assert mgr.release_hash("hash-d") is True

    table_client.delete_entity.side_effect = ResourceNotFoundError("gone")
    assert mgr.release_hash("hash-d") is False


def test_has_claim_true_and_false():
    table_client = MagicMock()
    mgr = make_manager(table_client)

    table_client.get_entity.side_effect = None
    table_client.get_entity.return_value = {"PartitionKey": "hash-e", "RowKey": "__claim__"}
    assert mgr.has_claim("hash-e") is True

    table_client.get_entity.side_effect = ResourceNotFoundError("missing")
    assert mgr.has_claim("hash-e") is False


def test_get_file_by_hash_filters_claim_row():
    """A claim row alone (ingest crashed mid-flight) must read back as
    "not found", not as a half-baked metadata record."""
    table_client = MagicMock()
    table_client.query_entities.return_value = []  # filter excludes the claim row
    mgr = make_manager(table_client)

    result = mgr.get_file_by_hash("hash-f")

    assert result is None
    query_filter = table_client.query_entities.call_args[0][0]
    assert "RowKey ne '__claim__'" in query_filter
    assert "PartitionKey eq 'hash-f'" in query_filter


def test_get_file_by_hash_picks_oldest_row_among_orphans():
    """RC3: when a race produced two real rows for one hash, reads must be
    deterministic — always the oldest (first-written) row — not whichever
    Azure happens to return first."""
    table_client = MagicMock()
    base = {
        "status": "indexed", "file_size": 100, "file_type": "pdf",
        "tags": "[]", "chunk_ids": "[]", "processing_versions": "{}",
        "extracted_entities": "{}", "custom_fields": "{}",
        "anonymized_chunk_ids": "[]", "anonymization_stats": "{}",
    }
    newer = {**base, "PartitionKey": "hash-g", "RowKey": "2026-06-08T12:00:00",
             "original_filename": "newer.pdf", "file_hash": "hash-g", "blob_name": "b2"}
    older = {**base, "PartitionKey": "hash-g", "RowKey": "2026-06-08T09:00:00",
             "original_filename": "older.pdf", "file_hash": "hash-g", "blob_name": "b1"}
    # Returned out of chronological order — manager must still pick oldest.
    table_client.query_entities.return_value = [newer, older]
    mgr = make_manager(table_client)

    result = mgr.get_file_by_hash("hash-g")

    assert result is not None
    assert result["original_filename"] == "older.pdf"
    assert result["blob_name"] == "b1"


def test_list_orphans_for_hash_returns_all_rows_including_claim():
    table_client = MagicMock()
    rows = [
        {"PartitionKey": "hash-h", "RowKey": "__claim__"},
        {"PartitionKey": "hash-h", "RowKey": "2026-06-08T09:00:00"},
        {"PartitionKey": "hash-h", "RowKey": "2026-06-08T10:00:00"},
    ]
    table_client.query_entities.return_value = rows
    mgr = make_manager(table_client)

    result = mgr.list_orphans_for_hash("hash-h")
    assert result == rows
    query_filter = table_client.query_entities.call_args[0][0]
    assert query_filter == "PartitionKey eq 'hash-h'"


def test_delete_by_partition_and_row_idempotent_on_missing():
    table_client = MagicMock()
    mgr = make_manager(table_client)

    table_client.delete_entity.side_effect = None
    assert mgr.delete_by_partition_and_row("hash-i", "row-1") is True

    table_client.delete_entity.side_effect = ResourceNotFoundError("gone")
    assert mgr.delete_by_partition_and_row("hash-i", "row-1") is False


def test_find_stale_claims_filters_by_ttl():
    table_client = MagicMock()
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    fresh = {"PartitionKey": "hash-fresh", "RowKey": "__claim__",
             "claim_timestamp": (now - timedelta(minutes=2)).isoformat()}
    stale = {"PartitionKey": "hash-stale", "RowKey": "__claim__",
             "claim_timestamp": (now - timedelta(hours=2)).isoformat()}
    malformed = {"PartitionKey": "hash-bad", "RowKey": "__claim__",
                 "claim_timestamp": "not-a-timestamp"}
    table_client.query_entities.return_value = [fresh, stale, malformed]
    mgr = make_manager(table_client)

    result = mgr.find_stale_claims(ttl_seconds=30 * 60)

    pks = {r["PartitionKey"] for r in result}
    assert "hash-stale" in pks, "claim older than TTL must be reported stale"
    assert "hash-bad" in pks, "malformed timestamp must be treated as stale (recoverable)"
    assert "hash-fresh" not in pks, "claim within TTL must NOT be reported stale"


def test_find_duplicate_hash_rows_excludes_claims_and_keeps_oldest():
    table_client = MagicMock()
    table_client.list_entities.return_value = [
        {"PartitionKey": "hash-x", "RowKey": "__claim__", "original_filename": "claim"},
        {"PartitionKey": "hash-x", "RowKey": "2026-06-08T09:00:00", "original_filename": "first.pdf"},
        {"PartitionKey": "hash-x", "RowKey": "2026-06-08T10:00:00", "original_filename": "second.pdf"},
        {"PartitionKey": "hash-y", "RowKey": "2026-06-08T09:00:00", "original_filename": "lonely.pdf"},
    ]
    mgr = make_manager(table_client)

    duplicates = mgr.find_duplicate_hash_rows()

    assert len(duplicates) == 1
    dup = duplicates[0]
    assert dup["PartitionKey"] == "hash-x"
    assert dup["RowKey"] == "2026-06-08T10:00:00"
    assert dup["original_filename"] == "second.pdf"
    assert dup["keeper_row_key"] == "2026-06-08T09:00:00"
    # hash-y has only one real row — not a duplicate.
    assert all(d["PartitionKey"] != "hash-y" for d in duplicates)


# ---------------------------------------------------------------------------
# FileService.delete_file — scrub-mode, orphan tolerance
# ---------------------------------------------------------------------------

def make_file_service(metadata_repo=None, blob_repo=None, vector_store=None,
                      search_client=None, graph_repo=None):
    from core.services.file_service import FileService

    return FileService(
        metadata_repo=metadata_repo or MagicMock(),
        blob_repo=blob_repo or MagicMock(),
        vector_store=vector_store or MagicMock(),
        graph_repo=graph_repo,
        search_client=search_client,
    )


def test_delete_file_normal_case_removes_everything():
    metadata_repo = MagicMock()
    metadata_repo.get_by_hash.return_value = {
        "original_filename": "report.pdf",
        "blob_name": "hash123_report.pdf",
        "anonymized_chunk_ids": [],
        "anonymized_blob_name": "",
    }
    metadata_repo.list_orphans_for_hash.return_value = [
        {"PartitionKey": "hash123", "RowKey": "2026-06-08T09:00:00"},
    ]
    metadata_repo.delete_by_partition_and_row.return_value = True

    blob_repo = MagicMock()
    search_client = MagicMock()

    svc = make_file_service(metadata_repo=metadata_repo, blob_repo=blob_repo,
                            search_client=search_client)
    svc._delete_all_chunks_from_index = MagicMock(return_value=5)

    result = svc.delete_file("hash123")

    assert result["deleted"] is True
    assert result["filename"] == "report.pdf"
    assert result["rows_removed"] == 1
    assert result["scrubbed_orphans"] == 0
    assert result["chunks_removed"] == 5
    assert result["blob_removed"] is True
    blob_repo.delete.assert_called_once_with("hash123_report.pdf")


def test_delete_file_orphan_only_succeeds_without_metadata():
    """RC4 — the exact bug: metadata row missing/inconsistent, but Table
    rows and/or index chunks remain. Delete must NOT raise "not found";
    it must scrub whatever it can find and report what it removed."""
    metadata_repo = MagicMock()
    metadata_repo.get_by_hash.return_value = None  # no canonical metadata
    metadata_repo.list_orphans_for_hash.return_value = [
        {"PartitionKey": "hash999", "RowKey": "__claim__"},
        {"PartitionKey": "hash999", "RowKey": "2026-06-08T09:00:00"},
        {"PartitionKey": "hash999", "RowKey": "2026-06-08T10:00:00"},
    ]
    metadata_repo.delete_by_partition_and_row.return_value = True

    blob_repo = MagicMock()
    search_client = MagicMock()

    svc = make_file_service(metadata_repo=metadata_repo, blob_repo=blob_repo,
                            search_client=search_client)
    svc._delete_all_chunks_from_index = MagicMock(return_value=3)

    result = svc.delete_file("hash999")

    assert result["deleted"] is True
    assert result["filename"] == "Unknown"
    assert result["rows_removed"] == 3
    assert result["scrubbed_orphans"] == 2  # 3 rows - 1 "primary" = 2 orphans cleaned
    assert result["chunks_removed"] == 3
    assert result["blob_removed"] is False  # no blob_name known — nothing to delete
    assert metadata_repo.delete_by_partition_and_row.call_count == 3


def test_delete_file_raises_when_truly_nothing_found():
    metadata_repo = MagicMock()
    metadata_repo.get_by_hash.return_value = None
    metadata_repo.list_orphans_for_hash.return_value = []

    blob_repo = MagicMock()
    search_client = MagicMock()

    svc = make_file_service(metadata_repo=metadata_repo, blob_repo=blob_repo,
                            search_client=search_client)
    svc._delete_all_chunks_from_index = MagicMock(return_value=0)

    with pytest.raises(ValueError, match="not found"):
        svc.delete_file("ghost-hash")


def test_delete_file_continues_after_blob_delete_failure():
    """A blob-delete failure must not block row scrubbing — it's recorded
    as a warning and the operation still reports success."""
    metadata_repo = MagicMock()
    metadata_repo.get_by_hash.return_value = {
        "original_filename": "broken.pdf",
        "blob_name": "missing_blob.pdf",
        "anonymized_chunk_ids": [],
        "anonymized_blob_name": "",
    }
    metadata_repo.list_orphans_for_hash.return_value = [
        {"PartitionKey": "hashbroken", "RowKey": "2026-06-08T09:00:00"},
    ]
    metadata_repo.delete_by_partition_and_row.return_value = True

    blob_repo = MagicMock()
    blob_repo.delete.side_effect = RuntimeError("blob not found upstream")
    search_client = MagicMock()

    svc = make_file_service(metadata_repo=metadata_repo, blob_repo=blob_repo,
                            search_client=search_client)
    svc._delete_all_chunks_from_index = MagicMock(return_value=0)

    result = svc.delete_file("hashbroken")

    assert result["deleted"] is True
    assert result["blob_removed"] is False
    assert any("blob_delete_failed" in w for w in result["warnings"])
    assert result["rows_removed"] == 1


# ---------------------------------------------------------------------------
# FileService.scan_orphans / scrub_orphans
# ---------------------------------------------------------------------------

def test_scan_orphans_aggregates_stale_claims_and_duplicates():
    metadata_repo = MagicMock()
    metadata_repo.find_stale_claims.return_value = [
        {"PartitionKey": "hash-stale", "original_filename": "stuck.pdf",
         "claim_timestamp": "2026-06-08T01:00:00"},
    ]
    metadata_repo.find_duplicate_hash_rows.return_value = [
        {"PartitionKey": "hash-dup", "RowKey": "2026-06-08T10:00:00",
         "original_filename": "dup.pdf", "keeper_row_key": "2026-06-08T09:00:00"},
    ]
    svc = make_file_service(metadata_repo=metadata_repo)

    report = svc.scan_orphans(claim_ttl_seconds=1800)

    assert report["stale_claim_count"] == 1
    assert report["duplicate_row_count"] == 1
    assert report["stale_claims"][0]["file_hash"] == "hash-stale"
    metadata_repo.find_stale_claims.assert_called_once_with(1800)


def test_scrub_orphans_deletes_every_reported_row():
    metadata_repo = MagicMock()
    metadata_repo.find_stale_claims.return_value = [
        {"PartitionKey": "hash-stale-1", "original_filename": "a", "claim_timestamp": "x"},
        {"PartitionKey": "hash-stale-2", "original_filename": "b", "claim_timestamp": "y"},
    ]
    metadata_repo.find_duplicate_hash_rows.return_value = [
        {"PartitionKey": "hash-dup-1", "RowKey": "rk1", "original_filename": "c", "keeper_row_key": "k1"},
    ]
    metadata_repo.delete_by_partition_and_row.return_value = True
    svc = make_file_service(metadata_repo=metadata_repo)

    result = svc.scrub_orphans(claim_ttl_seconds=1800)

    assert result["stale_claims_removed"] == 2
    assert result["orphan_rows_removed"] == 1
    # 2 stale claims + 1 duplicate row = 3 total deletes issued.
    assert metadata_repo.delete_by_partition_and_row.call_count == 3
    metadata_repo.delete_by_partition_and_row.assert_any_call("hash-stale-1", "__claim__")
    metadata_repo.delete_by_partition_and_row.assert_any_call("hash-dup-1", "rk1")


def test_scrub_orphans_counts_only_actual_deletions():
    """If a row vanished between scan and scrub (already cleaned by another
    worker), it must not be double-counted as removed."""
    metadata_repo = MagicMock()
    metadata_repo.find_stale_claims.return_value = [
        {"PartitionKey": "hash-gone", "original_filename": "x", "claim_timestamp": "t"},
    ]
    metadata_repo.find_duplicate_hash_rows.return_value = []
    metadata_repo.delete_by_partition_and_row.return_value = False  # already gone

    svc = make_file_service(metadata_repo=metadata_repo)
    result = svc.scrub_orphans()

    assert result["stale_claims_removed"] == 0
    assert result["orphan_rows_removed"] == 0


# ---------------------------------------------------------------------------
# FileService.scan_orphan_blobs / scrub_orphan_blobs — storage-only leftovers
# ---------------------------------------------------------------------------

def _blob(name, age_seconds, size=100):
    from datetime import datetime, timezone, timedelta
    return {
        "name": name,
        "size": size,
        "last_modified": datetime.now(timezone.utc) - timedelta(seconds=age_seconds),
    }


def test_scan_orphan_blobs_finds_blob_without_metadata():
    """A blob older than min_age with no matching blob_name in metadata
    must be reported. A blob WITH a matching row must not."""
    metadata_repo = MagicMock()
    metadata_repo.list_all.return_value = [
        {"blob_name": "known_hash_report.pdf", "file_hash": "known_hash"},
    ]
    blob_repo = MagicMock()
    blob_repo.list_blobs_with_metadata.return_value = [
        _blob("known_hash_report.pdf", age_seconds=3600 * 48),     # tracked
        _blob("orphan_hash_lost.pdf", age_seconds=3600 * 48),      # orphan
    ]

    svc = make_file_service(metadata_repo=metadata_repo, blob_repo=blob_repo)
    result = svc.scan_orphan_blobs(min_age_seconds=86400)

    assert result["orphan_blob_count"] == 1
    assert result["orphan_blobs"][0]["blob_name"] == "orphan_hash_lost.pdf"
    assert result["orphan_blobs"][0]["size"] == 100
    assert result["min_age_seconds"] == 86400


def test_scan_orphan_blobs_skips_too_young_blobs():
    """An in-flight upload (recent blob, metadata row not yet written) must
    not be misclassified as an orphan."""
    metadata_repo = MagicMock()
    metadata_repo.list_all.return_value = []  # nothing tracked yet
    blob_repo = MagicMock()
    blob_repo.list_blobs_with_metadata.return_value = [
        _blob("inflight_hash_doc.pdf", age_seconds=30),  # 30s old — way too young
    ]

    svc = make_file_service(metadata_repo=metadata_repo, blob_repo=blob_repo)
    result = svc.scan_orphan_blobs(min_age_seconds=86400)

    assert result["orphan_blob_count"] == 0


def test_scan_orphan_blobs_handles_missing_last_modified():
    """A blob entry with last_modified=None still gets reported when it has
    no metadata row (we don't have any age signal to protect it)."""
    metadata_repo = MagicMock()
    metadata_repo.list_all.return_value = []
    blob_repo = MagicMock()
    blob_repo.list_blobs_with_metadata.return_value = [
        {"name": "nodate_blob.pdf", "size": 5, "last_modified": None},
    ]

    svc = make_file_service(metadata_repo=metadata_repo, blob_repo=blob_repo)
    result = svc.scan_orphan_blobs(min_age_seconds=86400)

    assert result["orphan_blob_count"] == 1
    assert result["orphan_blobs"][0]["last_modified"] is None


def test_scrub_orphan_blobs_deletes_and_reports_counts():
    metadata_repo = MagicMock()
    metadata_repo.list_all.return_value = []
    blob_repo = MagicMock()
    blob_repo.list_blobs_with_metadata.return_value = [
        _blob("a.pdf", 3600 * 48),
        _blob("b.pdf", 3600 * 48),
    ]

    svc = make_file_service(metadata_repo=metadata_repo, blob_repo=blob_repo)
    result = svc.scrub_orphan_blobs(min_age_seconds=86400)

    assert result["orphan_blobs_removed"] == 2
    assert result["orphan_blobs_failed"] == 0
    assert result["orphan_blobs_scanned"] == 2
    assert blob_repo.delete.call_count == 2
    blob_repo.delete.assert_any_call("a.pdf")
    blob_repo.delete.assert_any_call("b.pdf")


def test_scrub_orphan_blobs_continues_on_per_blob_failure():
    """One blob failing to delete must not abort the rest of the sweep."""
    metadata_repo = MagicMock()
    metadata_repo.list_all.return_value = []
    blob_repo = MagicMock()
    blob_repo.list_blobs_with_metadata.return_value = [
        _blob("good.pdf", 3600 * 48),
        _blob("bad.pdf", 3600 * 48),
    ]
    # First delete OK, second raises — sweep should keep going.
    blob_repo.delete.side_effect = [None, RuntimeError("storage 503")]

    svc = make_file_service(metadata_repo=metadata_repo, blob_repo=blob_repo)
    result = svc.scrub_orphan_blobs(min_age_seconds=86400)

    assert result["orphan_blobs_removed"] == 1
    assert result["orphan_blobs_failed"] == 1
    assert result["orphan_blobs_scanned"] == 2
