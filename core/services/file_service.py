"""Service for file management operations"""

import json
from typing import Any, List, Dict, Optional
from langchain_community.vectorstores import AzureSearch

from .base_service import BaseService
from ..repositories import MetadataRepository, BlobRepository
from ..repositories.graph_repository import GraphRepository


class FileService(BaseService):
    """
    Handles file management operations.

    Responsibilities:
    - List files with filtering
    - Delete files from all storage locations
    - Update file metadata (tags, status)
    """

    def __init__(
        self,
        metadata_repo: MetadataRepository,
        blob_repo: BlobRepository,
        vector_store: AzureSearch,
        graph_repo: Optional[GraphRepository] = None,
        search_client: Optional[Any] = None,
    ):
        """
        Initialize file service with dependencies.

        Args:
            metadata_repo: Repository for file metadata operations
            blob_repo: Repository for blob storage operations
            vector_store: Azure AI Search vector store (for chunk deletion)
            graph_repo: Optional Cosmos DB Gremlin graph repository
            search_client: Optional raw Azure SearchClient for thorough chunk deletion
        """
        super().__init__("file_service")

        self.metadata_repo = metadata_repo
        self.blob_repo = blob_repo
        self.vector_store = vector_store
        self.graph_repo = graph_repo
        self.search_client = search_client

    def list_files(self, tags: Optional[List[str]] = None) -> List[Dict]:
        """
        List all uploaded files with optional tag filtering.

        Args:
            tags: Optional list of tags to filter by

        Returns:
            List of file metadata dictionaries
        """
        self._log_operation_start("list_files", tags=tags)

        try:
            files = self.metadata_repo.list_all(tags=tags)
            self._log_operation_end("list_files", success=True, count=len(files))
            return files

        except Exception as e:
            raise self._handle_error("list_files", e, tags=tags)

    def delete_file(self, file_hash: str) -> Dict[str, Any]:
        """
        Delete a file from every storage location. Tolerant of orphans.

        Pipeline (each step idempotent; failures in earlier steps do NOT
        block later steps so an orphan record always finishes cleanup):
          1. Read metadata (best-effort; may be None for orphans)
          2. Delete ALL chunks for this file_hash from search index
          3. Delete primary blob (if known)
          4. Delete anonymized chunks + blob (if recorded)
          5. Delete graph vertices/edges
          6. Delete EVERY Table row sharing this PartitionKey
             (claim + real + any orphan duplicates)

        Returns:
            {
                "deleted": bool,
                "filename": str,
                "rows_removed": int,
                "scrubbed_orphans": int,
                "chunks_removed": int,
                "blob_removed": bool,
                "warnings": List[str],
            }

        Raises:
            ValueError if nothing at all could be deleted.
        """
        self._log_operation_start("delete_file", file_hash=file_hash[:16])
        warnings: List[str] = []

        try:
            metadata = self.metadata_repo.get_by_hash(file_hash)
            filename = (metadata or {}).get('original_filename') or 'Unknown'
            self.logger.info(f"Deleting file: {filename} ({file_hash[:16]})")

            chunks_removed = 0
            if self.search_client:
                try:
                    chunks_removed = self._delete_all_chunks_from_index(file_hash)
                    self.logger.info(f"Removed {chunks_removed} chunks for {filename}")
                except Exception as e:
                    warnings.append(f"chunk_index_scan_failed: {e}")
                    self.logger.warning(
                        f"Index scan deletion failed for {file_hash[:16]}, "
                        f"falling back to chunk_ids: {e}"
                    )
                    if metadata:
                        self._delete_chunks_by_ids(metadata)
            elif metadata:
                self._delete_chunks_by_ids(metadata)

            blob_removed = False
            blob_name = (metadata or {}).get('blob_name') or ''
            if blob_name:
                try:
                    self.blob_repo.delete(blob_name)
                    blob_removed = True
                except Exception as e:
                    warnings.append(f"blob_delete_failed: {e}")
                    self.logger.warning(f"Could not delete blob {blob_name}: {e}")

            # Parse-once cache blob ({file_hash}_parsed.md). Use the stored name
            # if present, else the deterministic default.
            parsed_blob = (metadata or {}).get('parsed_blob_name') or f"{file_hash}_parsed.md"
            try:
                self.blob_repo.delete(parsed_blob)
            except Exception as e:
                # Cache blob may not exist (old docs) — not an error worth surfacing.
                self.logger.debug(f"Parsed-cache blob delete skipped for {parsed_blob}: {e}")

            if metadata:
                for chunk_id in metadata.get('anonymized_chunk_ids', []) or []:
                    try:
                        self.vector_store.delete([chunk_id])
                    except Exception as e:
                        warnings.append(f"anon_chunk_failed: {e}")
                anon_blob = metadata.get('anonymized_blob_name', '')
                if anon_blob:
                    try:
                        self.blob_repo.delete(anon_blob)
                    except Exception as e:
                        warnings.append(f"anon_blob_failed: {e}")

            if self.graph_repo:
                try:
                    self.graph_repo.delete_document_and_edges(file_hash)
                except Exception as e:
                    warnings.append(f"graph_delete_failed: {e}")
                    self.logger.warning(f"Could not delete graph data for {file_hash}: {e}")

            all_rows = self.metadata_repo.list_orphans_for_hash(file_hash)
            rows_removed = 0
            for entity in all_rows:
                pk = entity.get('PartitionKey', file_hash)
                rk = entity.get('RowKey', '')
                if not rk:
                    continue
                if self.metadata_repo.delete_by_partition_and_row(pk, rk):
                    rows_removed += 1

            if rows_removed == 0 and not blob_removed and chunks_removed == 0:
                raise ValueError(f"File with hash {file_hash} not found")

            scrubbed_orphans = max(0, rows_removed - 1)
            self._log_operation_end(
                "delete_file", success=True, filename=filename,
                rows_removed=rows_removed,
                scrubbed_orphans=scrubbed_orphans,
                chunks_removed=chunks_removed,
            )
            return {
                "deleted": True,
                "filename": filename,
                "rows_removed": rows_removed,
                "scrubbed_orphans": scrubbed_orphans,
                "chunks_removed": chunks_removed,
                "blob_removed": blob_removed,
                "warnings": warnings,
            }

        except ValueError:
            raise
        except Exception as e:
            raise self._handle_error("delete_file", e, file_hash=file_hash[:16])

    # ------------------------------------------------------------------
    # Orphan scan + scrub (admin)
    # ------------------------------------------------------------------

    def scan_orphans(self, claim_ttl_seconds: int = 1800) -> Dict[str, Any]:
        """List stale claim rows + duplicate hash rows in Azure Table."""
        try:
            stale_claims = self.metadata_repo.find_stale_claims(claim_ttl_seconds)
            duplicates = self.metadata_repo.find_duplicate_hash_rows()
            return {
                "stale_claims": [
                    {
                        "file_hash": c.get("PartitionKey", ""),
                        "original_filename": c.get("original_filename", ""),
                        "claim_timestamp": c.get("claim_timestamp", ""),
                    }
                    for c in stale_claims
                ],
                "duplicate_rows": duplicates,
                "stale_claim_count": len(stale_claims),
                "duplicate_row_count": len(duplicates),
            }
        except Exception as e:
            raise self._handle_error("scan_orphans", e)

    def scrub_orphans(self, claim_ttl_seconds: int = 1800) -> Dict[str, Any]:
        """Delete stale claim rows + orphan duplicate rows."""
        try:
            report = self.scan_orphans(claim_ttl_seconds=claim_ttl_seconds)
            stale_removed = 0
            for c in report["stale_claims"]:
                pk = c["file_hash"]
                if self.metadata_repo.delete_by_partition_and_row(pk, "__claim__"):
                    stale_removed += 1
            orphan_removed = 0
            for d in report["duplicate_rows"]:
                if self.metadata_repo.delete_by_partition_and_row(
                    d["PartitionKey"], d["RowKey"]
                ):
                    orphan_removed += 1
            self.logger.info(
                f"scrub_orphans: removed {stale_removed} stale claims and "
                f"{orphan_removed} duplicate rows"
            )
            return {
                "stale_claims_removed": stale_removed,
                "orphan_rows_removed": orphan_removed,
            }
        except Exception as e:
            raise self._handle_error("scrub_orphans", e)

    # ------------------------------------------------------------------
    # Orphan BLOB scan + scrub (admin)
    # ------------------------------------------------------------------

    def scan_orphan_blobs(self, min_age_seconds: int = 86400) -> Dict[str, Any]:
        """List blobs in the container that have no metadata row.

        Result of the L2 design: a retryable-failure blob stays in storage
        so /ingestion can retry from blob. If the user never retries, the
        blob accumulates with no corresponding metadata row. This scan
        finds them.

        Safety filter: `min_age_seconds` (default 24h) excludes very
        recent blobs to avoid racing live uploads — the L2 pipeline
        uploads the blob seconds before writing the metadata row, so a
        zero-age check would false-positive every in-flight upload.

        Returns:
            {"orphan_blobs": [...], "orphan_blob_count": N}
        """
        try:
            from datetime import datetime, timezone, timedelta

            all_blobs = self.blob_repo.list_blobs_with_metadata()
            known_files = self.metadata_repo.list_all()
            known_blob_names = {
                f.get("blob_name") for f in known_files if f.get("blob_name")
            }

            cutoff = datetime.now(timezone.utc) - timedelta(seconds=min_age_seconds)

            orphans: List[Dict[str, Any]] = []
            for b in all_blobs:
                name = b.get("name", "")
                if not name or name in known_blob_names:
                    continue
                lm = b.get("last_modified")
                # last_modified from Azure SDK is tz-aware UTC; skip too-young.
                if lm is not None and lm > cutoff:
                    continue
                orphans.append({
                    "blob_name": name,
                    "size": b.get("size", 0),
                    "last_modified": lm.isoformat() if lm is not None else None,
                })
            return {
                "orphan_blobs": orphans,
                "orphan_blob_count": len(orphans),
                "min_age_seconds": min_age_seconds,
            }
        except Exception as e:
            raise self._handle_error("scan_orphan_blobs", e)

    def scrub_orphan_blobs(self, min_age_seconds: int = 86400) -> Dict[str, Any]:
        """Delete blobs that have no metadata row and are older than the cutoff.

        Per-blob failures are logged and counted but never abort the sweep.
        """
        try:
            report = self.scan_orphan_blobs(min_age_seconds=min_age_seconds)
            removed = 0
            failed = 0
            for o in report["orphan_blobs"]:
                try:
                    self.blob_repo.delete(o["blob_name"])
                    removed += 1
                except Exception as e:
                    failed += 1
                    self.logger.warning(
                        f"scrub_orphan_blobs: failed to delete {o['blob_name']}: {e}"
                    )
            self.logger.info(
                f"scrub_orphan_blobs: removed {removed} orphan blobs "
                f"(failed {failed}, min_age_seconds={min_age_seconds})"
            )
            return {
                "orphan_blobs_removed": removed,
                "orphan_blobs_failed": failed,
                "orphan_blobs_scanned": report["orphan_blob_count"],
                "min_age_seconds": min_age_seconds,
            }
        except Exception as e:
            raise self._handle_error("scrub_orphan_blobs", e)

    def _delete_all_chunks_from_index(self, file_hash: str) -> int:
        """Delete all Azure AI Search documents belonging to a file_hash.

        Scans the entire index, parses the JSON metadata field, and deletes
        all chunks (original + anonymized) matching the file_hash.
        """
        ids_to_delete = []
        for result in self.search_client.search(
            search_text="*",
            select=["id", "metadata"],
        ):
            raw_meta = result.get("metadata") or "{}"
            try:
                meta = json.loads(raw_meta) if isinstance(raw_meta, str) else raw_meta
            except Exception:
                meta = {}
            if meta.get("file_hash") == file_hash:
                ids_to_delete.append(result["id"])

        if not ids_to_delete:
            self.logger.info(f"No index chunks found for {file_hash[:8]}")
            return 0

        batch_size = 1000
        deleted = 0
        for i in range(0, len(ids_to_delete), batch_size):
            batch = [{"id": id_} for id_ in ids_to_delete[i : i + batch_size]]
            self.search_client.delete_documents(documents=batch)
            deleted += len(batch)

        return deleted

    def _delete_chunks_by_ids(self, metadata: dict) -> None:
        """Fallback: delete chunks using chunk_ids from metadata."""
        chunk_count = len(metadata.get('chunk_ids', []))
        self.logger.info(f"Deleting {chunk_count} chunks from vector store (by chunk_ids)")
        for chunk_id in metadata.get('chunk_ids', []):
            try:
                self.vector_store.delete([chunk_id])
            except Exception as e:
                self.logger.warning(f"Could not delete chunk {chunk_id}: {e}")

    def update_file_tags(self, file_hash: str, tags: List[str]) -> bool:
        """
        Update tags for an existing file.

        Args:
            file_hash: SHA-256 hash of the file
            tags: New list of tags

        Returns:
            True if successful
        """
        self._log_operation_start("update_tags", file_hash=file_hash[:16], tags=tags)

        try:
            self.metadata_repo.update_tags(file_hash, tags)
            self._log_operation_end("update_tags", success=True)
            return True

        except Exception as e:
            raise self._handle_error("update_tags", e, file_hash=file_hash[:16])

    def update_file_status(self, file_hash: str, status: str, error_message: str = "") -> bool:
        """
        Update status for an existing file.

        Args:
            file_hash: SHA-256 hash of the file
            status: New status value
            error_message: Optional error message

        Returns:
            True if successful
        """
        self._log_operation_start("update_status", file_hash=file_hash[:16], status=status)

        try:
            self.metadata_repo.update_status(file_hash, status, error_message)
            self._log_operation_end("update_status", success=True)
            return True

        except Exception as e:
            raise self._handle_error("update_status", e, file_hash=file_hash[:16])

    # ------------------------------------------------------------------
    # New methods for Task 2.2
    # ------------------------------------------------------------------

    def search_files(
        self,
        q: Optional[str] = None,
        tags: Optional[List[str]] = None,
        file_type: Optional[str] = None,
        status: Optional[str] = None,
        date_from: Optional[str] = None,
        date_to: Optional[str] = None,
        sort_by: str = "upload_timestamp",
        sort_order: str = "desc",
        page: int = 1,
        page_size: int = 20,
    ) -> Dict[str, Any]:
        """Advanced search with filtering, sorting, and pagination."""
        self._log_operation_start("search_files", q=q, file_type=file_type, page=page)

        try:
            result = self.metadata_repo.search(
                q=q, tags=tags, file_type=file_type, status=status,
                date_from=date_from, date_to=date_to,
                sort_by=sort_by, sort_order=sort_order,
                page=page, page_size=page_size,
            )
            self._log_operation_end("search_files", success=True, total=result["total"])
            return result

        except Exception as e:
            raise self._handle_error("search_files", e)

    def bulk_delete_files(self, file_hashes: List[str]) -> Dict[str, Any]:
        """Delete multiple files, reusing the full 3-step cleanup per file.

        Returns:
            {"deleted": [...], "failed": [...]}
        """
        self._log_operation_start("bulk_delete_files", count=len(file_hashes))

        deleted: List[str] = []
        failed: List[Dict[str, str]] = []

        for fh in file_hashes:
            try:
                self.delete_file(fh)
                deleted.append(fh)
            except Exception as e:
                failed.append({"file_hash": fh, "error": str(e)})

        self._log_operation_end(
            "bulk_delete_files", success=True,
            deleted=len(deleted), failed=len(failed),
        )
        return {"deleted": deleted, "failed": failed}

    def bulk_tag_files(self, file_hashes: List[str], tags: List[str]) -> Dict[str, Any]:
        """Merge tags into existing tag lists for multiple files."""
        self._log_operation_start("bulk_tag_files", count=len(file_hashes), tags=tags)

        try:
            result = self.metadata_repo.bulk_update_tags(file_hashes, tags)
            self._log_operation_end("bulk_tag_files", success=True)
            return result

        except Exception as e:
            raise self._handle_error("bulk_tag_files", e)
