"""Azure Table Storage implementation of MetadataRepository"""

from typing import Any, Dict, List, Optional
from .metadata_manager import FileMetadataManager
from .base_repository import MetadataRepository


class AzureTableMetadataRepository(MetadataRepository):
    """
    Azure Table Storage implementation of the metadata repository.

    This wraps the existing FileMetadataManager to provide a clean
    repository interface while reusing all existing Azure Table Storage logic.
    """

    def __init__(self, connection_string: str, table_name: str):
        """
        Initialize Azure Table metadata repository.

        Args:
            connection_string: Azure Storage connection string
            table_name: Name of the Azure Table
        """
        self.manager = FileMetadataManager(
            connection_string=connection_string,
            table_name=table_name
        )

    def save(self, metadata: Dict) -> str:
        """
        Save file metadata to Azure Table Storage.

        Args:
            metadata: Dictionary containing file metadata

        Returns:
            File hash (partition key) as the unique identifier
        """
        self.manager.save_metadata(metadata)
        return metadata['file_hash']

    def get_by_hash(self, file_hash: str) -> Optional[Dict]:
        """
        Retrieve file metadata by hash.

        Args:
            file_hash: SHA-256 hash of the file

        Returns:
            Dictionary with file metadata, or None if not found
        """
        return self.manager.get_file_by_hash(file_hash)

    def list_all(self, tags: Optional[List[str]] = None) -> List[Dict]:
        """
        List all files with optional tag filtering.

        Args:
            tags: Optional list of tags to filter by

        Returns:
            List of file metadata dictionaries
        """
        return self.manager.list_all_files(tags=tags)

    def delete(self, file_hash: str) -> Dict:
        """
        Delete file metadata from Azure Table Storage.

        Args:
            file_hash: SHA-256 hash of the file

        Returns:
            Dictionary with deleted file metadata

        Raises:
            Exception if deletion fails or file not found
        """
        return self.manager.delete_file(file_hash)

    def update_tags(self, file_hash: str, tags: List[str]) -> bool:
        """
        Update tags for an existing file.

        Args:
            file_hash: SHA-256 hash of the file
            tags: New list of tags

        Returns:
            True if successful

        Raises:
            Exception if update fails
        """
        self.manager.update_tags(file_hash, tags)
        return True

    def update_status(self, file_hash: str, status: str, error_message: str = "") -> bool:
        """
        Update status for an existing file.

        Args:
            file_hash: SHA-256 hash of the file
            status: New status value
            error_message: Optional error message

        Returns:
            True if successful

        Raises:
            Exception if update fails
        """
        self.manager.update_status(file_hash, status, error_message)
        return True

    def search(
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
        return self.manager.search_files(
            q=q, tags=tags, file_type=file_type, status=status,
            date_from=date_from, date_to=date_to,
            sort_by=sort_by, sort_order=sort_order,
            page=page, page_size=page_size,
        )

    def bulk_delete(self, file_hashes: List[str]) -> Dict[str, Any]:
        return self.manager.bulk_delete(file_hashes)

    def bulk_update_tags(self, file_hashes: List[str], tags: List[str]) -> Dict[str, Any]:
        return self.manager.bulk_update_tags(file_hashes, tags)

    def update_custom_fields(self, file_hash: str, custom_fields: Dict[str, Any]) -> Dict[str, Any]:
        return self.manager.update_custom_fields(file_hash, custom_fields)

    def find_files_without_version(self, process_name: str, target_version: str) -> List[Dict]:
        return self.manager.find_files_without_version(process_name, target_version)

    def update_metadata(self, file_hash: str, updates: Dict[str, Any]) -> bool:
        return self.manager.update_metadata(file_hash, updates)

    # ------------------------------------------------------------------
    # Claim lifecycle pass-through (used by IngestService for race-free
    # ingestion). See metadata_manager.CLAIM_ROW_KEY for the convention.
    # ------------------------------------------------------------------

    def claim_hash(self, file_hash: str, filename: str) -> bool:
        return self.manager.claim_hash(file_hash, filename)

    def finalize_hash(self, file_hash: str, metadata) -> None:
        self.manager.finalize_hash(file_hash, metadata)

    def release_hash(self, file_hash: str) -> bool:
        return self.manager.release_hash(file_hash)

    def has_claim(self, file_hash: str) -> bool:
        return self.manager.has_claim(file_hash)

    def list_orphans_for_hash(self, file_hash: str) -> List[Dict[str, Any]]:
        return self.manager.list_orphans_for_hash(file_hash)

    def delete_by_partition_and_row(self, partition_key: str, row_key: str) -> bool:
        return self.manager.delete_by_partition_and_row(partition_key, row_key)

    def find_stale_claims(self, ttl_seconds: int = 1800) -> List[Dict[str, Any]]:
        return self.manager.find_stale_claims(ttl_seconds=ttl_seconds)

    def find_duplicate_hash_rows(self) -> List[Dict[str, Any]]:
        return self.manager.find_duplicate_hash_rows()
