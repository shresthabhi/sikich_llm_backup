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

    def delete_file(self, file_hash: str) -> bool:
        """
        Delete file from all storage locations.

        This performs a complete cleanup:
        1. Deletes ALL chunks from Azure AI Search (full scan by file_hash)
        2. Deletes blob(s) from storage (original + anonymized if present)
        3. Deletes graph data (vertices + orphan cleanup)
        4. Deletes metadata from table storage

        Args:
            file_hash: SHA-256 hash of the file to delete

        Returns:
            True if successful

        Raises:
            Exception if deletion fails
        """
        self._log_operation_start("delete_file", file_hash=file_hash[:16])

        try:
            # 1. Get metadata
            metadata = self.metadata_repo.get_by_hash(file_hash)
            if not metadata:
                raise ValueError(f"File with hash {file_hash} not found")

            filename = metadata.get('original_filename', 'Unknown')
            self.logger.info(f"Deleting file: {filename}")

            # 2. Delete ALL chunks from Azure AI Search (thorough scan)
            if self.search_client:
                try:
                    deleted_count = self._delete_all_chunks_from_index(file_hash)
                    self.logger.info(f"Deleted {deleted_count} chunks from search index for: {filename}")
                except Exception as e:
                    self.logger.warning(f"Full index scan deletion failed for {file_hash}, falling back to chunk_ids: {e}")
                    self._delete_chunks_by_ids(metadata)
            else:
                self._delete_chunks_by_ids(metadata)

            # 3. Delete blob(s) from storage
            self.blob_repo.delete(metadata['blob_name'])
            self.logger.info(f"Deleted blob: {metadata['blob_name']}")

            # 3a. Delete anonymized chunks from vector store
            anon_chunk_ids = metadata.get('anonymized_chunk_ids', [])
            if anon_chunk_ids:
                self.logger.info(f"Deleting {len(anon_chunk_ids)} anonymized chunks")
                for chunk_id in anon_chunk_ids:
                    try:
                        self.vector_store.delete([chunk_id])
                    except Exception as e:
                        self.logger.warning(f"Could not delete anonymized chunk {chunk_id}: {e}")

            # 3b. Delete anonymized blob from storage
            anon_blob = metadata.get('anonymized_blob_name', '')
            if anon_blob:
                try:
                    self.blob_repo.delete(anon_blob)
                    self.logger.info(f"Deleted anonymized blob: {anon_blob}")
                except Exception as e:
                    self.logger.warning(f"Could not delete anonymized blob {anon_blob}: {e}")

            # 4. Delete from graph database (if configured)
            if self.graph_repo:
                try:
                    self.graph_repo.delete_document_and_edges(file_hash)
                    self.logger.info(f"Deleted graph data for: {filename}")
                except Exception as e:
                    self.logger.warning(f"Could not delete graph data for {file_hash}: {e}")

            # 5. Delete metadata (last — so retries are possible if earlier steps fail)
            self.metadata_repo.delete(file_hash)
            self.logger.info(f"Successfully deleted file: {filename}")

            self._log_operation_end("delete_file", success=True, filename=filename)

            return True

        except Exception as e:
            raise self._handle_error("delete_file", e, file_hash=file_hash[:16])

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

    def rename_file(self, file_hash: str, new_filename: str) -> Dict:
        """
        Rename a stored document — updates the displayed filename only.

        Content (blob, chunks, embeddings, hash) is untouched. This is the
        right primitive when a user re-uploads identical content under a
        different name: re-ingesting would waste embedding cost and produce
        duplicate chunks. Just relabel the existing record.

        Returns:
            {"old_filename": str, "new_filename": str, "file_hash": str}

        Raises:
            ValueError if the file does not exist or the new name is empty.
        """
        new_filename = (new_filename or "").strip()
        if not new_filename:
            raise ValueError("new_filename must not be empty")

        self._log_operation_start("rename_file", file_hash=file_hash[:16], new_filename=new_filename)
        try:
            meta = self.metadata_repo.get_by_hash(file_hash)
            if not meta:
                raise ValueError(f"File with hash {file_hash} not found")

            old_filename = meta.get("original_filename") or ""
            if old_filename == new_filename:
                # No-op — already named that.
                self._log_operation_end("rename_file", success=True, noop=True)
                return {"old_filename": old_filename, "new_filename": new_filename, "file_hash": file_hash}

            self.metadata_repo.update_metadata(file_hash, {"original_filename": new_filename})
            self._log_operation_end("rename_file", success=True)
            return {"old_filename": old_filename, "new_filename": new_filename, "file_hash": file_hash}

        except ValueError:
            raise
        except Exception as e:
            raise self._handle_error("rename_file", e, file_hash=file_hash[:16])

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
