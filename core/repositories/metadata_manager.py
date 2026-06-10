"""Metadata manager for Azure Table Storage operations"""

import os
import json
from datetime import datetime, timezone
from typing import List, Dict, Optional, Any
from azure.data.tables import TableServiceClient
from azure.core.exceptions import ResourceNotFoundError, ResourceExistsError

from ..models.metadata import FileMetadata


def _utc_now() -> datetime:
    """tz-aware UTC now, returned as naive datetime.

    Replaces deprecated `datetime.utcnow()`. Returned naive (tzinfo
    stripped) so `.isoformat()` and `.timestamp()` continue to produce
    the same wire format used by existing claim rows in Azure Table.
    """
    return datetime.now(timezone.utc).replace(tzinfo=None)


# Deterministic RowKey for the placeholder "claim" row created at the start
# of ingestion. Used to serialize concurrent ingest_and_index calls on the
# same file_hash across processes (Azure Table create_entity is atomic on
# the composite key, returning ResourceExistsError on collision).
#
# Reader contract: get_file_by_hash and list_all_files MUST exclude rows
# with this RowKey from their returned set. Cleanup paths may target them
# explicitly via delete_by_partition_and_row.
CLAIM_ROW_KEY = "__claim__"

# Claim rows older than this are considered stale (process crashed before
# finalize). Cleanup endpoints may remove them.
CLAIM_TTL_SECONDS = 30 * 60  # 30 minutes


class FileMetadataManager:
    """Manages file metadata in Azure Table Storage"""

    def __init__(self, connection_string: str = None, table_name: str = None):
        """
        Initialize metadata manager

        Args:
            connection_string: Azure Storage connection string (from env if not provided)
            table_name: Table name (from env if not provided)
        """
        self.connection_string = connection_string or os.getenv("AZURE_STORAGE_CONNECTION_STRING")
        self.table_name = table_name or os.getenv("AZURE_METADATA_TABLE_NAME", "file_metadata")

        if not self.connection_string:
            raise ValueError("Azure Storage connection string not provided")

        # Initialize Table Service Client
        self.table_service = TableServiceClient.from_connection_string(self.connection_string)

        # Create table if it doesn't exist
        self._ensure_table_exists()

        # Get table client
        self.table_client = self.table_service.get_table_client(self.table_name)

    def _ensure_table_exists(self):
        """Create table if it doesn't exist"""
        try:
            self.table_service.create_table(self.table_name)
        except Exception:
            # Table already exists, which is fine
            pass

    def save_metadata(self, metadata) -> None:
        """
        Save file metadata to Table Storage.

        Accepts either a FileMetadata instance or a plain dict (backward compat).
        """
        if isinstance(metadata, FileMetadata):
            entity = metadata.to_table_entity()
        elif isinstance(metadata, dict):
            # Validate required fields
            required_fields = ['file_hash', 'original_filename', 'file_size', 'file_type',
                              'upload_timestamp', 'blob_name', 'chunk_ids', 'status']
            for field in required_fields:
                if field not in metadata:
                    raise ValueError(f"Missing required field: {field}")

            # Prepare entity for Table Storage
            entity = {
                'PartitionKey': metadata['file_hash'],
                'RowKey': metadata['upload_timestamp'],
                'original_filename': metadata['original_filename'],
                'file_size': metadata['file_size'],
                'file_type': metadata['file_type'],
                'blob_name': metadata['blob_name'],
                'chunk_ids': json.dumps(metadata['chunk_ids']),
                'status': metadata['status'],
                'tags': json.dumps(metadata.get('tags', [])),
                'uploader': metadata.get('uploader', ''),
                'error_message': metadata.get('error_message', ''),
                # Extensible fields
                'short_summary': metadata.get('short_summary', ''),
                'long_summary': metadata.get('long_summary', ''),
                'extracted_entities': json.dumps(metadata.get('extracted_entities', {})),
                'custom_fields': json.dumps(metadata.get('custom_fields', {})),
                # Generated-document fields
                'document_id': metadata.get('document_id', ''),
                'template_id': metadata.get('template_id', ''),
                'generation_date': metadata.get('generation_date', ''),
                'client_name': metadata.get('client_name', ''),
                'document_type': metadata.get('document_type', ''),
                'variables_used': metadata.get('variables_used', ''),
                'processing_versions': json.dumps(metadata.get('processing_versions', {})),
                # Document classification
                'document_category': metadata.get('document_category', ''),
                # Anonymization fields
                'anonymized_blob_name': metadata.get('anonymized_blob_name', ''),
                'anonymized_chunk_ids': json.dumps(metadata.get('anonymized_chunk_ids', [])),
                'anonymization_stats': json.dumps(metadata.get('anonymization_stats', {})),
            }
        else:
            raise TypeError(f"Expected FileMetadata or dict, got {type(metadata)}")

        # Insert or update entity
        self.table_client.upsert_entity(entity)

    def get_file_by_hash(self, file_hash: str) -> Optional[Dict]:
        """
        Retrieve file metadata by hash.

        Skips placeholder claim rows (RowKey == CLAIM_ROW_KEY). When more
        than one real row exists for the same hash (orphan from a prior
        race), returns the OLDEST by RowKey (which is the upload_timestamp
        ISO string) and logs a warning so ops can scrub.

        Returns:
            Dictionary with file metadata, or None if not found
        """
        try:
            query_filter = (
                f"PartitionKey eq '{file_hash}' and RowKey ne '{CLAIM_ROW_KEY}'"
            )
            entities = list(self.table_client.query_entities(query_filter))

            if not entities:
                return None

            # Deterministic pick: oldest RowKey wins. ISO timestamps sort
            # lexicographically. Belt-and-suspenders sort even though
            # the filter already excludes the claim row.
            entities.sort(key=lambda e: e.get("RowKey", ""))
            if len(entities) > 1:
                print(
                    f"WARN: orphan rows detected for hash {file_hash[:16]}: "
                    f"{len(entities)} rows present; returning oldest"
                )

            return FileMetadata.from_table_entity(entities[0]).to_dict()

        except ResourceNotFoundError:
            return None
        except Exception as e:
            print(f"Error retrieving metadata: {e}")
            return None

    # ------------------------------------------------------------------
    # Atomic claim / finalize / release lifecycle (race-free ingestion)
    # ------------------------------------------------------------------

    def claim_hash(self, file_hash: str, filename: str) -> bool:
        """
        Atomically claim a file_hash for ingestion.

        Inserts a placeholder row with RowKey=CLAIM_ROW_KEY. Azure Table
        create_entity is strongly consistent — only one writer wins on
        collision; the rest get ResourceExistsError.

        Returns:
            True  if claim acquired (this caller should ingest)
            False if hash is already claimed (caller should skip as
                  DUPLICATE_IN_BATCH)

        Raises:
            On unexpected Azure errors (network, throttle).
        """
        entity = {
            "PartitionKey": file_hash,
            "RowKey": CLAIM_ROW_KEY,
            "status": "indexing",
            "original_filename": filename,
            "claim_timestamp": _utc_now().isoformat(),
        }
        try:
            self.table_client.create_entity(entity)
            return True
        except ResourceExistsError:
            return False

    def finalize_hash(self, file_hash: str, metadata) -> None:
        """
        Atomically replace the claim row with the real metadata row.

        Order matters: write real row first, then delete claim. If we
        crash between, get_file_by_hash returns the real row (claim is
        filtered) and the orphan-scrub job removes the stale claim.

        Args:
            file_hash: SHA-256 hash.
            metadata: FileMetadata or dict.
        """
        # Step 1: write the real row (upsert is safe; RowKey != claim).
        self.save_metadata(metadata)

        # Step 2: best-effort delete the claim row.
        try:
            self.table_client.delete_entity(
                partition_key=file_hash, row_key=CLAIM_ROW_KEY
            )
        except ResourceNotFoundError:
            # Already gone — fine.
            pass
        except Exception as e:
            print(f"WARN: finalize_hash could not delete claim row for "
                  f"{file_hash[:16]}: {e}")

    def release_hash(self, file_hash: str) -> bool:
        """
        Release a hash claim without finalizing (failure path).

        Returns:
            True  if claim row was deleted
            False if no claim row existed
        """
        try:
            self.table_client.delete_entity(
                partition_key=file_hash, row_key=CLAIM_ROW_KEY
            )
            return True
        except ResourceNotFoundError:
            return False
        except Exception as e:
            print(f"WARN: release_hash failed for {file_hash[:16]}: {e}")
            return False

    def has_claim(self, file_hash: str) -> bool:
        """Return True if an active claim row exists for this hash."""
        try:
            self.table_client.get_entity(
                partition_key=file_hash, row_key=CLAIM_ROW_KEY
            )
            return True
        except ResourceNotFoundError:
            return False
        except Exception:
            return False

    # ------------------------------------------------------------------
    # Orphan inspection + scrub
    # ------------------------------------------------------------------

    def list_orphans_for_hash(self, file_hash: str) -> List[Dict[str, Any]]:
        """
        Return ALL rows for a hash (claim + real). Used by delete /
        scrub paths that must clean every row.
        """
        try:
            query_filter = f"PartitionKey eq '{file_hash}'"
            return list(self.table_client.query_entities(query_filter))
        except Exception as e:
            print(f"Error listing orphans for {file_hash[:16]}: {e}")
            return []

    def delete_by_partition_and_row(
        self, partition_key: str, row_key: str
    ) -> bool:
        """Delete a single Table row by composite key. Idempotent on 404."""
        try:
            self.table_client.delete_entity(
                partition_key=partition_key, row_key=row_key
            )
            return True
        except ResourceNotFoundError:
            return False
        except Exception as e:
            print(f"Error deleting row ({partition_key[:16]}, {row_key}): {e}")
            return False

    def find_stale_claims(self, ttl_seconds: int = CLAIM_TTL_SECONDS) -> List[Dict[str, Any]]:
        """
        Return claim rows older than ttl_seconds. Used by admin scrub.
        """
        cutoff = _utc_now().timestamp() - ttl_seconds
        try:
            query_filter = f"RowKey eq '{CLAIM_ROW_KEY}'"
            stale: List[Dict[str, Any]] = []
            for entity in self.table_client.query_entities(query_filter):
                ts_str = entity.get("claim_timestamp", "")
                try:
                    ts = datetime.fromisoformat(ts_str).timestamp()
                except (ValueError, TypeError):
                    # Malformed timestamp — treat as stale to recover.
                    stale.append(dict(entity))
                    continue
                if ts < cutoff:
                    stale.append(dict(entity))
            return stale
        except Exception as e:
            print(f"Error finding stale claims: {e}")
            return []

    def find_duplicate_hash_rows(self) -> List[Dict[str, Any]]:
        """
        Return real rows (RowKey != CLAIM_ROW_KEY) that share a PartitionKey
        with at least one other real row — i.e. orphans from a past race.

        Returned dicts include PartitionKey, RowKey, original_filename.
        Admin tooling decides which to keep (typically the oldest).
        """
        try:
            by_hash: Dict[str, List[Dict[str, Any]]] = {}
            for entity in self.table_client.list_entities():
                row_key = entity.get("RowKey", "")
                if row_key == CLAIM_ROW_KEY:
                    continue
                pk = entity.get("PartitionKey", "")
                by_hash.setdefault(pk, []).append(dict(entity))
            duplicates: List[Dict[str, Any]] = []
            for pk, rows in by_hash.items():
                if len(rows) > 1:
                    rows.sort(key=lambda r: r.get("RowKey", ""))
                    # All rows after the first are orphans.
                    for r in rows[1:]:
                        duplicates.append({
                            "PartitionKey": pk,
                            "RowKey": r.get("RowKey", ""),
                            "original_filename": r.get("original_filename", ""),
                            "keeper_row_key": rows[0].get("RowKey", ""),
                        })
            return duplicates
        except Exception as e:
            print(f"Error scanning for duplicate hash rows: {e}")
            return []

    def list_all_files(self, tags: Optional[List[str]] = None) -> List[Dict]:
        """
        List all uploaded files with optional tag filtering.

        Args:
            tags: Optional list of tags to filter by

        Returns:
            List of file metadata dictionaries
        """
        try:
            entities = list(self.table_client.list_entities())

            # Group by PartitionKey (file_hash) to de-orphan; keep oldest
            # RowKey per hash (matches get_file_by_hash semantics so the
            # UI never disagrees with the delete target).
            by_hash: Dict[str, Any] = {}
            for entity in entities:
                if entity.get("RowKey") == CLAIM_ROW_KEY:
                    continue
                pk = entity.get("PartitionKey", "")
                existing = by_hash.get(pk)
                if existing is None or entity.get("RowKey", "") < existing.get("RowKey", ""):
                    by_hash[pk] = entity

            files = []
            for entity in by_hash.values():
                metadata = FileMetadata.from_table_entity(entity).to_dict()

                # Filter by tags if provided
                if tags:
                    file_tags = set(metadata['tags'])
                    if not any(tag in file_tags for tag in tags):
                        continue

                files.append(metadata)

            # Sort by upload timestamp (most recent first)
            files.sort(key=lambda x: x.get('upload_timestamp', '') or '', reverse=True)

            return files

        except Exception as e:
            print(f"Error listing files: {e}")
            return []

    def delete_file(self, file_hash: str) -> Dict:
        """
        Delete file metadata from Table Storage.

        Args:
            file_hash: SHA-256 hash of the file

        Returns:
            Dictionary with deleted file metadata
        """
        try:
            metadata = self.get_file_by_hash(file_hash)

            if not metadata:
                raise ValueError(f"File with hash {file_hash} not found")

            self.table_client.delete_entity(
                partition_key=file_hash,
                row_key=metadata['upload_timestamp']
            )

            return metadata

        except Exception as e:
            raise Exception(f"Failed to delete metadata: {e}")

    def update_tags(self, file_hash: str, tags: List[str]) -> None:
        """
        Update tags for an existing file (full replacement).
        """
        try:
            metadata = self.get_file_by_hash(file_hash)

            if not metadata:
                raise ValueError(f"File with hash {file_hash} not found")

            entity = {
                'PartitionKey': file_hash,
                'RowKey': metadata['upload_timestamp'],
                'tags': json.dumps(tags)
            }

            self.table_client.update_entity(entity, mode='merge')

        except Exception as e:
            raise Exception(f"Failed to update tags: {e}")

    def update_status(self, file_hash: str, status: str, error_message: str = "") -> None:
        """
        Update status for an existing file.
        """
        try:
            metadata = self.get_file_by_hash(file_hash)

            if not metadata:
                raise ValueError(f"File with hash {file_hash} not found")

            entity = {
                'PartitionKey': file_hash,
                'RowKey': metadata['upload_timestamp'],
                'status': status,
                'error_message': error_message
            }

            self.table_client.update_entity(entity, mode='merge')

        except Exception as e:
            raise Exception(f"Failed to update status: {e}")

    # ------------------------------------------------------------------
    # New methods for Task 2.1 / 2.2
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
        """Advanced search with server-side OData filters where possible,
        client-side filtering for substring/tag matching, and client-side
        pagination (Azure Table Storage has no OFFSET/LIMIT).

        Returns:
            {
                "items": [...],
                "total": int,
                "page": int,
                "page_size": int,
                "total_pages": int,
            }
        """
        try:
            # Build OData filter parts for fields Azure Table supports natively
            odata_parts: List[str] = []
            if file_type:
                odata_parts.append(f"file_type eq '{file_type}'")
            if status:
                odata_parts.append(f"status eq '{status}'")
            if date_from:
                odata_parts.append(f"RowKey ge '{date_from}'")
            if date_to:
                odata_parts.append(f"RowKey le '{date_to}'")

            odata_filter = " and ".join(odata_parts) if odata_parts else None

            # Always exclude claim rows.
            claim_filter = f"RowKey ne '{CLAIM_ROW_KEY}'"
            if odata_filter:
                odata_filter = f"({odata_filter}) and {claim_filter}"
            else:
                odata_filter = claim_filter
            entities = list(self.table_client.query_entities(odata_filter))

            # De-orphan: keep oldest RowKey per PartitionKey.
            by_hash: Dict[str, Any] = {}
            for entity in entities:
                pk = entity.get("PartitionKey", "")
                existing = by_hash.get(pk)
                if existing is None or entity.get("RowKey", "") < existing.get("RowKey", ""):
                    by_hash[pk] = entity
            entities = list(by_hash.values())

            # Convert to dicts via FileMetadata
            results: List[Dict] = []
            for entity in entities:
                meta = FileMetadata.from_table_entity(entity).to_dict()

                # Client-side: filename substring search
                if q and q.lower() not in meta.get("original_filename", "").lower():
                    continue

                # Client-side: tag filtering (any match)
                if tags:
                    file_tags = set(meta.get("tags", []))
                    if not any(t in file_tags for t in tags):
                        continue

                results.append(meta)

            # Sorting
            reverse = sort_order == "desc"
            results.sort(key=lambda x: x.get(sort_by, ""), reverse=reverse)

            # Pagination
            total = len(results)
            total_pages = max(1, (total + page_size - 1) // page_size)
            page = max(1, min(page, total_pages))
            start = (page - 1) * page_size
            end = start + page_size
            page_items = results[start:end]

            return {
                "items": page_items,
                "total": total,
                "page": page,
                "page_size": page_size,
                "total_pages": total_pages,
            }

        except Exception as e:
            print(f"Error searching files: {e}")
            return {
                "items": [],
                "total": 0,
                "page": page,
                "page_size": page_size,
                "total_pages": 0,
            }

    def bulk_delete(self, file_hashes: List[str]) -> Dict[str, Any]:
        """Delete metadata for multiple file hashes.

        Returns:
            {"deleted": [...], "failed": [...]}
        """
        deleted: List[str] = []
        failed: List[Dict[str, str]] = []

        for fh in file_hashes:
            try:
                self.delete_file(fh)
                deleted.append(fh)
            except Exception as e:
                failed.append({"file_hash": fh, "error": str(e)})

        return {"deleted": deleted, "failed": failed}

    def bulk_update_tags(self, file_hashes: List[str], tags: List[str]) -> Dict[str, Any]:
        """Merge *tags* into existing tag lists for multiple files.

        Returns:
            {"updated": [...], "failed": [...]}
        """
        updated: List[str] = []
        failed: List[Dict[str, str]] = []

        for fh in file_hashes:
            try:
                meta = self.get_file_by_hash(fh)
                if not meta:
                    failed.append({"file_hash": fh, "error": "Not found"})
                    continue

                existing_tags = set(meta.get("tags", []))
                merged = list(existing_tags | set(tags))

                entity = {
                    "PartitionKey": fh,
                    "RowKey": meta["upload_timestamp"],
                    "tags": json.dumps(merged),
                }
                self.table_client.update_entity(entity, mode="merge")
                updated.append(fh)

            except Exception as e:
                failed.append({"file_hash": fh, "error": str(e)})

        return {"updated": updated, "failed": failed}

    def find_files_without_version(self, process_name: str, target_version: str) -> List[Dict]:
        """Return metadata dicts for files missing *target_version* under *process_name*."""
        try:
            entities = list(self.table_client.list_entities())
            results: List[Dict] = []
            for entity in entities:
                if entity.get("RowKey") == CLAIM_ROW_KEY:
                    continue
                meta = FileMetadata.from_table_entity(entity).to_dict()
                versions = meta.get("processing_versions", {})
                if versions.get(process_name) != target_version:
                    results.append(meta)
            return results
        except Exception as e:
            print(f"Error finding files without version: {e}")
            return []

    def update_metadata(self, file_hash: str, updates: Dict[str, Any]) -> bool:
        """Merge *updates* into an existing metadata record (Azure Table merge mode)."""
        meta = self.get_file_by_hash(file_hash)
        if not meta:
            raise ValueError(f"File with hash {file_hash} not found")

        entity: Dict[str, Any] = {
            "PartitionKey": file_hash,
            "RowKey": meta["upload_timestamp"],
        }
        for key, value in updates.items():
            if isinstance(value, (dict, list)):
                entity[key] = json.dumps(value)
            else:
                entity[key] = value

        self.table_client.update_entity(entity, mode="merge")
        return True

    def update_custom_fields(self, file_hash: str, custom_fields: Dict[str, Any]) -> Dict[str, Any]:
        """Merge *custom_fields* into the existing ``custom_fields`` JSON column.

        Returns:
            The merged custom_fields dict.
        """
        meta = self.get_file_by_hash(file_hash)
        if not meta:
            raise ValueError(f"File with hash {file_hash} not found")

        existing = meta.get("custom_fields", {})
        if isinstance(existing, str):
            try:
                existing = json.loads(existing)
            except (json.JSONDecodeError, TypeError):
                existing = {}

        merged = {**existing, **custom_fields}

        entity = {
            "PartitionKey": file_hash,
            "RowKey": meta["upload_timestamp"],
            "custom_fields": json.dumps(merged),
        }
        self.table_client.update_entity(entity, mode="merge")

        return merged
