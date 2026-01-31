"""Azure Table Storage implementation of MetadataRepository"""

from typing import Dict, List, Optional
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
