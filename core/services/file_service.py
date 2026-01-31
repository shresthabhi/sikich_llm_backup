"""Service for file management operations"""

from typing import List, Dict, Optional
from langchain_community.vectorstores import AzureSearch

from .base_service import BaseService
from ..repositories import MetadataRepository, BlobRepository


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
        vector_store: AzureSearch
    ):
        """
        Initialize file service with dependencies.

        Args:
            metadata_repo: Repository for file metadata operations
            blob_repo: Repository for blob storage operations
            vector_store: Azure AI Search vector store (for chunk deletion)
        """
        super().__init__("file_service")

        self.metadata_repo = metadata_repo
        self.blob_repo = blob_repo
        self.vector_store = vector_store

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

            # 4. Delete metadata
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
