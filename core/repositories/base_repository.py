"""Abstract base repository interfaces"""

from abc import ABC, abstractmethod
from typing import Dict, List, Optional


class MetadataRepository(ABC):
    """
    Abstract interface for file metadata storage operations.

    This allows for swapping out Azure Table Storage with other
    implementations (e.g., PostgreSQL, MongoDB) without changing
    service layer code.
    """

    @abstractmethod
    def save(self, metadata: Dict) -> str:
        """
        Save file metadata.

        Args:
            metadata: Dictionary containing file metadata

        Returns:
            Unique identifier for the saved metadata
        """
        pass

    @abstractmethod
    def get_by_hash(self, file_hash: str) -> Optional[Dict]:
        """
        Retrieve file metadata by hash.

        Args:
            file_hash: SHA-256 hash of the file

        Returns:
            Dictionary with file metadata, or None if not found
        """
        pass

    @abstractmethod
    def list_all(self, tags: Optional[List[str]] = None) -> List[Dict]:
        """
        List all files with optional tag filtering.

        Args:
            tags: Optional list of tags to filter by

        Returns:
            List of file metadata dictionaries
        """
        pass

    @abstractmethod
    def delete(self, file_hash: str) -> Dict:
        """
        Delete file metadata.

        Args:
            file_hash: SHA-256 hash of the file

        Returns:
            Dictionary with deleted file metadata
        """
        pass

    @abstractmethod
    def update_tags(self, file_hash: str, tags: List[str]) -> bool:
        """
        Update tags for an existing file.

        Args:
            file_hash: SHA-256 hash of the file
            tags: New list of tags

        Returns:
            True if successful
        """
        pass

    @abstractmethod
    def update_status(self, file_hash: str, status: str, error_message: str = "") -> bool:
        """
        Update status for an existing file.

        Args:
            file_hash: SHA-256 hash of the file
            status: New status value
            error_message: Optional error message

        Returns:
            True if successful
        """
        pass


class BlobRepository(ABC):
    """
    Abstract interface for blob storage operations.

    This allows for swapping out Azure Blob Storage with other
    implementations (e.g., AWS S3, local filesystem) without changing
    service layer code.
    """

    @abstractmethod
    def upload(self, file_content: bytes, blob_name: str, content_type: str = None) -> str:
        """
        Upload file to blob storage.

        Args:
            file_content: File content as bytes
            blob_name: Name for the blob
            content_type: Optional MIME type

        Returns:
            URL of the uploaded blob
        """
        pass

    @abstractmethod
    def delete(self, blob_name: str) -> bool:
        """
        Delete blob from storage.

        Args:
            blob_name: Name of the blob to delete

        Returns:
            True if successful
        """
        pass

    @abstractmethod
    def generate_sas_url(self, blob_name: str, expiry_hours: int = 1) -> Optional[str]:
        """
        Generate time-limited SAS URL for blob access.

        Args:
            blob_name: Name of the blob
            expiry_hours: Number of hours until URL expires

        Returns:
            SAS URL string or None if blob not found
        """
        pass

    @abstractmethod
    def exists(self, blob_name: str) -> bool:
        """
        Check if blob exists.

        Args:
            blob_name: Name of the blob

        Returns:
            True if blob exists
        """
        pass
