"""Service for managing redact-names and do-not-redact-names tables."""

import json
import os
import tempfile
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Set

from azure.data.tables import TableServiceClient

from .base_service import BaseService
from ..models.metadata import FileMetadata
from ..processing.anonymizer_v2 import AnonymizationServiceV2
from ..repositories import MetadataRepository, BlobRepository
from ..processing.file_processor import MultiFormatProcessor


class NameListService(BaseService):
    """CRUD for redactnames + donotredactnames tables, plus extraction logic."""

    def __init__(
        self,
        table_service_client: TableServiceClient,
        redact_table_name: str = "redactnames",
        dnr_table_name: str = "donotredactnames",
        anonymizer: Optional[AnonymizationServiceV2] = None,
        blob_repo: Optional[BlobRepository] = None,
        metadata_repo: Optional[MetadataRepository] = None,
        file_processor: Optional[MultiFormatProcessor] = None,
        llm_provider=None,
    ):
        super().__init__("name_list_service")
        self._table_service = table_service_client
        self._redact_table_name = redact_table_name
        self._dnr_table_name = dnr_table_name
        self._redact_client = None
        self._dnr_client = None

        self.anonymizer = anonymizer
        self.blob_repo = blob_repo
        self.metadata_repo = metadata_repo
        self.file_processor = file_processor
        self.llm_provider = llm_provider
        self.llm_extraction_enabled = False  # Set by orchestrator from settings

    # ------------------------------------------------------------------
    # Key sanitization (Azure Table RowKey restrictions)
    # ------------------------------------------------------------------

    @staticmethod
    def _sanitize_row_key(value: str) -> str:
        """Sanitize a value for use as an Azure Table Storage RowKey.

        RowKeys cannot contain: / \\ # ? or control characters.
        Single quotes break OData path syntax in get_entity/upsert_entity calls.
        """
        sanitized = value.lower().strip()
        for ch in ('/', '\\', '#', '?', "'"):
            sanitized = sanitized.replace(ch, '_')
        # Remove control characters (0x00-0x1F, 0x7F-0x9F)
        sanitized = ''.join(c for c in sanitized if ord(c) > 0x1F and ord(c) not in range(0x7F, 0xA0))
        return sanitized

    # ------------------------------------------------------------------
    # Table client helpers (lazy init)
    # ------------------------------------------------------------------

    def _get_redact_client(self):
        if self._redact_client is None:
            self._redact_client = self._table_service.create_table_if_not_exists(
                self._redact_table_name
            )
        return self._redact_client

    def _get_dnr_client(self):
        if self._dnr_client is None:
            self._dnr_client = self._table_service.create_table_if_not_exists(
                self._dnr_table_name
            )
        return self._dnr_client

    # ==================================================================
    # REDACT NAMES
    # ==================================================================

    def list_redact_names(self, status: Optional[str] = None) -> List[Dict[str, Any]]:
        """List all redact names, optionally filtered by status."""
        table = self._get_redact_client()
        if status:
            entities = table.query_entities(f"PartitionKey eq 'redact' and status eq '{status}'")
        else:
            entities = table.query_entities("PartitionKey eq 'redact'")

        result = []
        for e in entities:
            result.append({
                "name": e.get("original_form", e.get("RowKey", "")),
                "status": e.get("status", "pending"),
                "source_type": e.get("source_type", ""),
                "entity_label": e.get("entity_label", "ORG"),
                "source_file_hashes": self._safe_json(e.get("source_file_hashes", "[]")),
                "added_timestamp": e.get("added_timestamp", ""),
                "approved_timestamp": e.get("approved_timestamp", ""),
            })
        return result

    def add_redact_name(
        self,
        name: str,
        status: str = "pending",
        source_type: str = "manual",
        source_file_hashes: Optional[List[str]] = None,
        entity_label: str = "ORG",
    ) -> Dict[str, Any]:
        """Add a name to the redact list. Returns the created entity."""
        # Check DNR: cannot add if in DNR
        if self._is_in_dnr(name):
            return {"error": f"'{name}' is in the Do Not Redact list. Remove from DNR first."}

        table = self._get_redact_client()
        now = datetime.now(timezone.utc).isoformat()
        row_key = self._sanitize_row_key(name)

        # Check if already exists — merge source_file_hashes
        existing = None
        try:
            existing = table.get_entity("redact", row_key)
        except Exception:
            pass

        if existing:
            # Merge file hashes
            old_hashes = self._safe_json(existing.get("source_file_hashes", "[]"))
            new_hashes = list(set(old_hashes + (source_file_hashes or [])))
            entity = {
                "PartitionKey": "redact",
                "RowKey": row_key,
                "original_form": name.strip(),
                "status": existing.get("status", status),
                "source_type": existing.get("source_type", source_type),
                "entity_label": existing.get("entity_label", entity_label),
                "source_file_hashes": json.dumps(new_hashes),
                "added_timestamp": existing.get("added_timestamp", now),
                "approved_timestamp": existing.get("approved_timestamp", ""),
            }
        else:
            entity = {
                "PartitionKey": "redact",
                "RowKey": row_key,
                "original_form": name.strip(),
                "status": status,
                "source_type": source_type,
                "entity_label": entity_label,
                "source_file_hashes": json.dumps(source_file_hashes or []),
                "added_timestamp": now,
                "approved_timestamp": now if status == "approved" else "",
            }

        table.upsert_entity(entity)
        self.logger.info(f"Added/updated redact name: '{name}' (label={entity_label}, status={entity['status']})")
        return {
            "name": name.strip(),
            "status": entity["status"],
            "source_type": entity["source_type"],
            "entity_label": entity["entity_label"],
        }

    def approve_redact_names(self, names: List[str]) -> Dict[str, Any]:
        """Bulk approve pending names."""
        table = self._get_redact_client()
        now = datetime.now(timezone.utc).isoformat()
        approved = []
        failed = []

        for name in names:
            row_key = self._sanitize_row_key(name)
            try:
                entity = table.get_entity("redact", row_key)
                entity["status"] = "approved"
                entity["approved_timestamp"] = now
                table.upsert_entity(entity)
                approved.append(name)
            except Exception as e:
                failed.append({"name": name, "reason": str(e)})

        self.logger.info(f"Approved {len(approved)} names, {len(failed)} failed")
        return {"approved": approved, "failed": failed}

    def delete_redact_name(self, name: str) -> bool:
        """Delete a name from the redact list."""
        table = self._get_redact_client()
        row_key = self._sanitize_row_key(name)
        try:
            table.delete_entity("redact", row_key)
            self.logger.info(f"Deleted redact name: '{name}'")
            return True
        except Exception as e:
            self.logger.warning(f"Failed to delete redact name '{name}': {e}")
            return False

    def bulk_delete_redact_names(self, names: List[str]) -> Dict[str, Any]:
        """Bulk delete names from the redact list."""
        deleted = []
        failed = []
        for name in names:
            if self.delete_redact_name(name):
                deleted.append(name)
            else:
                failed.append(name)
        return {"deleted": deleted, "failed": failed}

    def bulk_move_to_dnr(self, names: List[str], reason: str = "Bulk moved from redact list") -> Dict[str, Any]:
        """Bulk move names from redact list to DNR."""
        moved = []
        failed = []
        for name in names:
            try:
                self.add_dnr_name(name, reason)
                moved.append(name)
            except Exception as e:
                failed.append({"name": name, "reason": str(e)})
        return {"moved": moved, "failed": failed}

    def update_redact_name_label(self, name: str, new_label: str) -> Dict[str, Any]:
        """Update the entity_label of an existing redact name."""
        table = self._get_redact_client()
        row_key = self._sanitize_row_key(name)
        try:
            entity = table.get_entity("redact", row_key)
            entity["entity_label"] = new_label
            table.upsert_entity(entity)
            self.logger.info(f"Updated label for '{name}' to '{new_label}'")
            return {"name": name, "entity_label": new_label}
        except Exception as e:
            return {"error": f"Failed to update '{name}': {str(e)}"}

    def get_approved_names(self) -> List[str]:
        """Get all approved names (original form) for redaction."""
        names = self.list_redact_names(status="approved")
        return [n["name"] for n in names]

    def get_approved_names_with_labels(self) -> List[Dict[str, str]]:
        """Get all approved names with their entity labels for label-aware redaction."""
        names = self.list_redact_names(status="approved")
        return [{"name": n["name"], "label": n.get("entity_label", "ORG")} for n in names]

    # ==================================================================
    # DO NOT REDACT NAMES
    # ==================================================================

    def list_dnr_names(self) -> List[Dict[str, Any]]:
        """List all do-not-redact names."""
        table = self._get_dnr_client()
        entities = table.query_entities("PartitionKey eq 'donotredact'")
        result = []
        for e in entities:
            result.append({
                "name": e.get("original_form", e.get("RowKey", "")),
                "reason": e.get("reason", ""),
                "added_timestamp": e.get("added_timestamp", ""),
            })
        return result

    def add_dnr_name(self, name: str, reason: str = "") -> Dict[str, Any]:
        """Add a name to the DNR list. Auto-removes from redact list."""
        table = self._get_dnr_client()
        now = datetime.now(timezone.utc).isoformat()
        row_key = self._sanitize_row_key(name)

        entity = {
            "PartitionKey": "donotredact",
            "RowKey": row_key,
            "original_form": name.strip(),
            "reason": reason,
            "added_timestamp": now,
        }
        table.upsert_entity(entity)

        # Auto-remove from redact list
        self.delete_redact_name(name)

        self.logger.info(f"Added DNR name: '{name}', removed from redact list")
        return {"name": name.strip(), "reason": reason}

    def delete_dnr_name(self, name: str) -> bool:
        """Delete a name from the DNR list."""
        table = self._get_dnr_client()
        row_key = self._sanitize_row_key(name)
        try:
            table.delete_entity("donotredact", row_key)
            self.logger.info(f"Deleted DNR name: '{name}'")
            return True
        except Exception as e:
            self.logger.warning(f"Failed to delete DNR name '{name}': {e}")
            return False

    def _is_in_dnr(self, name: str) -> bool:
        """Check if a name is in the DNR list."""
        table = self._get_dnr_client()
        row_key = self._sanitize_row_key(name)
        try:
            table.get_entity("donotredact", row_key)
            return True
        except Exception:
            return False

    # ==================================================================
    # NAME EXTRACTION (from files)
    # ==================================================================

    def extract_candidates_from_files(
        self,
        file_hashes: List[str],
        force: bool = False,
        progress_callback=None,
    ) -> Dict[str, Any]:
        """Extract candidate names from selected files.

        Downloads blobs, extracts text, runs discovery pipeline, filters
        against existing approved/DNR lists. Saves candidates per-file
        and tags files with 'entities_extracted' in processing_versions.

        Args:
            file_hashes: Files to extract from.
            force: When True, include names already in approved list (reprocess mode).
            progress_callback: Optional fn(current, total, file_hash, filename, status, candidates_found)
        """
        if not self.blob_repo or not self.metadata_repo or not self.file_processor:
            return {"error": "Service not fully configured for extraction"}

        if not self.anonymizer:
            return {"error": "AnonymizationServiceV2 not configured"}

        existing_approved = set() if force else set(n.lower() for n in self.get_approved_names())
        existing_dnr = set(n["name"].lower() for n in self.list_dnr_names())

        llm = self.llm_provider.get_llm("fast") if self.llm_provider else None

        all_candidates: Dict[str, Dict[str, Any]] = {}
        per_file_results = []
        total = len(file_hashes)

        for idx, file_hash in enumerate(file_hashes):
            try:
                meta_dict = self.metadata_repo.get_by_hash(file_hash)
                if not meta_dict:
                    per_file_results.append({"file_hash": file_hash, "error": "Not found"})
                    if progress_callback:
                        progress_callback(idx + 1, total, file_hash, "", "skipped", 0)
                    continue

                blob_name = meta_dict.get("blob_name", "")
                filename = meta_dict.get("original_filename", "")
                file_type = meta_dict.get("file_type", "")

                self.logger.info(f"Extracting entities from file {idx+1}/{total}: {filename}")

                if progress_callback:
                    progress_callback(idx + 1, total, file_hash, filename, "processing", 0)

                if not blob_name:
                    per_file_results.append({"file_hash": file_hash, "error": "No blob"})
                    if progress_callback:
                        progress_callback(idx + 1, total, file_hash, filename, "skipped", 0)
                    continue

                blob_data = self.blob_repo.download(blob_name)
                if not blob_data:
                    per_file_results.append({"file_hash": file_hash, "error": "Blob download failed"})
                    if progress_callback:
                        progress_callback(idx + 1, total, file_hash, filename, "failed", 0)
                    continue

                text = self._extract_text_from_blob(blob_data, filename, file_type)
                if not text:
                    per_file_results.append({"file_hash": file_hash, "error": "No text extracted"})
                    if progress_callback:
                        progress_callback(idx + 1, total, file_hash, filename, "failed", 0)
                    continue

                # Run discovery (llm_extraction controlled by env var)
                candidates = self.anonymizer.discover_entities(
                    text, llm=llm,
                    existing_approved=existing_approved,
                    existing_dnr=existing_dnr,
                    use_llm_extraction=self.llm_extraction_enabled,
                )

                # Save candidates to redact table IMMEDIATELY (per-file, not batched)
                for c in candidates:
                    name_lower = c["name"].lower()
                    if name_lower in all_candidates:
                        all_candidates[name_lower]["source_file_hashes"].append(file_hash)
                    else:
                        all_candidates[name_lower] = {
                            "name": c["name"],
                            "source_type": c["source_type"],
                            "entity_label": c.get("label", "ORG"),
                            "confidence": c.get("confidence", 1.0),
                            "source_file_hashes": [file_hash],
                        }
                    try:
                        self.add_redact_name(
                            name=c["name"],
                            status="pending",
                            source_type=c["source_type"],
                            source_file_hashes=[file_hash],
                            entity_label=c.get("label", "ORG"),
                        )
                    except Exception as e:
                        self.logger.warning(f"Failed to save candidate '{c['name']}': {e}")

                # Tag file as extracted
                self._tag_file_extracted(file_hash, meta_dict)

                per_file_results.append({
                    "file_hash": file_hash,
                    "filename": filename,
                    "candidates_found": len(candidates),
                })

                self.logger.info(f"  Done: {len(candidates)} candidates found in {filename}")

                if progress_callback:
                    progress_callback(idx + 1, total, file_hash, filename, "done", len(candidates))

            except Exception as e:
                self.logger.error(f"Extraction failed for {file_hash}: {e}")
                per_file_results.append({"file_hash": file_hash, "error": str(e)})
                if progress_callback:
                    progress_callback(idx + 1, total, file_hash, "", "failed", 0)

        return {
            "candidates": list(all_candidates.values()),
            "total_candidates": len(all_candidates),
            "per_file": per_file_results,
        }

    def _tag_file_extracted(self, file_hash: str, meta_dict: dict) -> None:
        """Tag a file's processing_versions with 'entities_extracted'."""
        try:
            pv = meta_dict.get("processing_versions", {})
            if isinstance(pv, str):
                try:
                    pv = json.loads(pv)
                except (ValueError, TypeError):
                    pv = {}
            pv["entities_extracted"] = "v1"
            self.metadata_repo.update_metadata(file_hash, {"processing_versions": pv})
        except Exception as e:
            self.logger.warning(f"Failed to tag file {file_hash} as extracted: {e}")

    def discover_names_from_text(
        self,
        text: str,
        file_hash: str,
    ) -> List[Dict[str, Any]]:
        """Run entity discovery on text and add to pending list. Used during ingestion."""
        if not self.anonymizer:
            return []

        existing_approved = set(n.lower() for n in self.get_approved_names())
        existing_dnr = set(n["name"].lower() for n in self.list_dnr_names())

        llm = self.llm_provider.get_llm("fast") if self.llm_provider else None

        candidates = self.anonymizer.discover_entities(
            text, llm=llm,
            existing_approved=existing_approved,
            existing_dnr=existing_dnr,
            use_llm_extraction=self.llm_extraction_enabled,
        )

        for c in candidates:
            self.add_redact_name(
                name=c["name"],
                status="pending",
                source_type=c["source_type"],
                source_file_hashes=[file_hash],
                entity_label=c.get("label", "ORG"),
            )

        return candidates

    def _extract_text_from_blob(self, blob_data: bytes, filename: str, file_type: str) -> Optional[str]:
        """Extract text from blob data."""
        tmp_path = None
        try:
            suffix = os.path.splitext(filename)[1] or f".{file_type}"
            with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
                tmp.write(blob_data)
                tmp_path = tmp.name

            documents = self.file_processor.load_document(tmp_path, file_type)
            return " ".join([d.page_content for d in documents])
        except Exception as e:
            self.logger.warning(f"Text extraction failed for {filename}: {e}")
            return None
        finally:
            if tmp_path and os.path.exists(tmp_path):
                os.remove(tmp_path)

    # ==================================================================
    # ANONYMIZATION STATUS
    # ==================================================================

    def get_anonymization_status(self) -> Dict[str, Any]:
        """Get overall anonymization status."""
        redact_names = self.list_redact_names()
        pending_count = sum(1 for n in redact_names if n["status"] == "pending")
        approved_count = sum(1 for n in redact_names if n["status"] == "approved")
        dnr_names = self.list_dnr_names()

        # Calculate current version (auto-incrementing)
        current_version = f"anon_v{approved_count}"  # Simple version based on list state

        return {
            "pending_count": pending_count,
            "approved_count": approved_count,
            "dnr_count": len(dnr_names),
            "current_version": current_version,
        }

    # ==================================================================
    # CLEANUP (remove old anonymization artifacts)
    # ==================================================================

    def cleanup_anonymization_data(
        self,
        search_client,
        metadata_repo: MetadataRepository,
        blob_repo: BlobRepository,
        old_table_name: str = "knownclientnames",
    ) -> Dict[str, Any]:
        """Remove all existing anonymization artifacts and reset name lists.

        1. Delete anonymized chunks from Azure Search (is_anonymized eq 'true')
        2. Delete anonymized blobs (*_anon_*)
        3. Clear anonymization metadata on all files
        4. Clear old knownclientnames table
        5. Clear redact-names table
        6. Clear do-not-redact-names table
        """
        stats = {
            "chunks_deleted": 0,
            "blobs_deleted": 0,
            "files_cleaned": 0,
            "old_table_cleared": False,
            "redact_table_cleared": False,
            "dnr_table_cleared": False,
        }

        # 1. Delete anonymized chunks from search index
        try:
            ids_to_delete = []
            results = search_client.search(
                search_text="*",
                filter="is_anonymized eq 'true'",
                select=["id"],
                top=1000,
            )
            for r in results:
                ids_to_delete.append(r["id"])

            # Paginate deletion
            for i in range(0, len(ids_to_delete), 1000):
                batch = [{"id": id_} for id_ in ids_to_delete[i:i + 1000]]
                search_client.delete_documents(documents=batch)
            stats["chunks_deleted"] = len(ids_to_delete)
            self.logger.info(f"Deleted {len(ids_to_delete)} anonymized chunks from index")
        except Exception as e:
            self.logger.error(f"Failed to delete anonymized chunks: {e}")

        # 2 & 3. Clean per-file anonymization data
        try:
            all_files = metadata_repo.list_all()
            for meta in all_files:
                file_hash = meta.get("file_hash", meta.get("PartitionKey", ""))
                anon_blob = meta.get("anonymized_blob_name", "")

                if anon_blob:
                    try:
                        blob_repo.delete(anon_blob)
                        stats["blobs_deleted"] += 1
                    except Exception:
                        pass

                # Clear anonymization fields
                updates = {
                    "anonymized_blob_name": "",
                    "anonymized_chunk_ids": [],
                    "anonymization_stats": {},
                }
                # Remove anonymization from processing_versions
                pv = meta.get("processing_versions", {})
                if isinstance(pv, str):
                    try:
                        pv = json.loads(pv)
                    except Exception:
                        pv = {}
                if "anonymization" in pv:
                    del pv["anonymization"]
                    updates["processing_versions"] = pv

                metadata_repo.update_metadata(file_hash, updates)
                stats["files_cleaned"] += 1

        except Exception as e:
            self.logger.error(f"Failed to clean file metadata: {e}")

        # 4. Clear old knownclientnames table
        try:
            old_table = self._table_service.create_table_if_not_exists(old_table_name)
            entities = list(old_table.query_entities("PartitionKey eq 'clients'"))
            for entity in entities:
                try:
                    old_table.delete_entity(entity["PartitionKey"], entity["RowKey"])
                except Exception:
                    pass
            stats["old_table_cleared"] = True
            self.logger.info(f"Cleared {len(entities)} entries from {old_table_name}")
        except Exception as e:
            self.logger.warning(f"Failed to clear old table: {e}")

        # 5. Clear redact-names table
        try:
            count = self._clear_table(self._get_redact_client())
            stats["redact_table_cleared"] = True
            self.logger.info(f"Cleared {count} entries from redact-names table")
        except Exception as e:
            self.logger.error(f"Failed to clear redact-names table: {e}")

        # 6. Clear do-not-redact-names table
        try:
            count = self._clear_table(self._get_dnr_client())
            stats["dnr_table_cleared"] = True
            self.logger.info(f"Cleared {count} entries from DNR table")
        except Exception as e:
            self.logger.error(f"Failed to clear DNR table: {e}")

        return stats

    def _clear_table(self, table_client) -> int:
        """Delete all entities from a table. Returns count deleted."""
        count = 0
        entities = list(table_client.list_entities())
        for entity in entities:
            try:
                table_client.delete_entity(entity["PartitionKey"], entity["RowKey"])
                count += 1
            except Exception:
                pass
        return count

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    # ==================================================================
    # ANONYMIZATION MAPPING TABLE
    # ==================================================================

    def _get_mapping_client(self):
        mapping_table = getattr(self, '_mapping_table_name', 'anonymizationmappings')
        if not hasattr(self, '_mapping_client') or self._mapping_client is None:
            self._mapping_client = self._table_service.create_table_if_not_exists(mapping_table)
        return self._mapping_client

    def set_mapping_table_name(self, name: str):
        """Set the mapping table name (called during init from orchestrator)."""
        self._mapping_table_name = name
        self._mapping_client = None

    def store_mapping(self, version: str, entity_mapping: Dict[str, str],
                      filename_mapping: Optional[Dict[str, str]] = None) -> None:
        """Store placeholder→original mappings for a version.

        Args:
            version: Anonymization version (e.g. "v1.0")
            entity_mapping: {placeholder: original_value} from EntityMapper
            filename_mapping: {anon_filename: original_filename}
        """
        table = self._get_mapping_client()
        now = datetime.now(timezone.utc).isoformat()

        for placeholder, original in entity_mapping.items():
            prefix = placeholder.strip("[]").rsplit("_", 1)[0] if "_" in placeholder else "ENTITY"
            row_key = self._sanitize_row_key(placeholder)
            entity = {
                "PartitionKey": version,
                "RowKey": row_key,
                "placeholder": placeholder,
                "original_value": original,
                "mapping_type": "entity",
                "prefix": prefix,
                "created_timestamp": now,
            }
            table.upsert_entity(entity)

        if filename_mapping:
            for anon_name, original_name in filename_mapping.items():
                row_key = self._sanitize_row_key(f"file_{anon_name}")
                entity = {
                    "PartitionKey": version,
                    "RowKey": row_key,
                    "placeholder": anon_name,
                    "original_value": original_name,
                    "mapping_type": "filename",
                    "prefix": "FILE",
                    "created_timestamp": now,
                }
                table.upsert_entity(entity)

        self.logger.info(
            f"Stored {len(entity_mapping)} entity mappings + "
            f"{len(filename_mapping or {})} filename mappings for version {version}"
        )

    def get_mapping(self, version: str) -> Dict[str, Any]:
        """Retrieve mappings for a version (admin use)."""
        table = self._get_mapping_client()
        entities = list(table.query_entities(f"PartitionKey eq '{version}'"))

        entity_mappings = {}
        filename_mappings = {}
        for e in entities:
            if e.get("mapping_type") == "filename":
                filename_mappings[e.get("placeholder", "")] = e.get("original_value", "")
            else:
                entity_mappings[e.get("placeholder", "")] = e.get("original_value", "")

        return {
            "version": version,
            "entity_mappings": entity_mappings,
            "filename_mappings": filename_mappings,
            "total_entities": len(entity_mappings),
            "total_filenames": len(filename_mappings),
        }

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _safe_json(value: Any) -> Any:
        if isinstance(value, (list, dict)):
            return value
        if isinstance(value, str):
            try:
                return json.loads(value)
            except (json.JSONDecodeError, TypeError):
                return []
        return []
