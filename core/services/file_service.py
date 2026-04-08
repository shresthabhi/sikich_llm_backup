"""Service for file management operations"""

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
    ):
        """
        Initialize file service with dependencies.

        Args:
            metadata_repo: Repository for file metadata operations
            blob_repo: Repository for blob storage operations
            vector_store: Azure AI Search vector store (for chunk deletion)
            graph_repo: Optional Cosmos DB Gremlin graph repository
        """
        super().__init__("file_service")

        self.metadata_repo = metadata_repo
        self.blob_repo = blob_repo
        self.vector_store = vector_store
        self.graph_repo = graph_repo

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
        1. Deletes chunks from vector store
        2. Deletes blob from storage
        3. Deletes metadata from table storage

        Args:
            file_hash: SHA-256 hash of the file to delete

        Returns:
            True if successful

        Raises:
            Exception if deletion fails
        """
        self._log_operation_start("delete_file", file_hash=file_hash[:16])

        try:
            # 1. Get metadata with chunk IDs
            metadata = self.metadata_repo.get_by_hash(file_hash)
            if not metadata:
                raise ValueError(f"File with hash {file_hash} not found")

            filename = metadata.get('original_filename', 'Unknown')
            self.logger.info(f"Deleting file: {filename}")

            # 2. Delete from vector store
            chunk_count = len(metadata.get('chunk_ids', []))
            self.logger.info(f"Deleting {chunk_count} chunks from vector store")
            for chunk_id in metadata.get('chunk_ids', []):
                try:
                    # Attempt to delete by document_id
                    self.vector_store.delete([chunk_id])
                    self.logger.debug(f"Deleted chunk: {chunk_id}")
                except Exception as e:
                    # Fallback: mark for manual cleanup
                    self.logger.warning(f"Could not delete chunk {chunk_id}: {e}")

            # 3. Delete from blob storage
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

            # 5. Delete metadata
            self.metadata_repo.delete(file_hash)
            self.logger.info(f"Successfully deleted file: {filename}")

            self._log_operation_end("delete_file", success=True, filename=filename)

            return True

        except Exception as e:
            raise self._handle_error("delete_file", e, file_hash=file_hash[:16])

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
