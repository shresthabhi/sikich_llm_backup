"""Abstract base repository interfaces"""

from abc import ABC, abstractmethod
from typing import Any, Dict, List, Optional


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

    @abstractmethod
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
        """
        Advanced search with filtering, sorting, and pagination.

        Returns:
            Dict with keys: items, total, page, page_size, total_pages
        """
        pass

    @abstractmethod
    def bulk_delete(self, file_hashes: List[str]) -> Dict[str, Any]:
        """
        Delete metadata for multiple file hashes.

        Returns:
            Dict with keys: deleted (list), failed (list)
        """
        pass

    @abstractmethod
    def bulk_update_tags(self, file_hashes: List[str], tags: List[str]) -> Dict[str, Any]:
        """
        Merge tags into existing tag lists for multiple files.

        Returns:
            Dict with keys: updated (list), failed (list)
        """
        pass

    @abstractmethod
    def update_custom_fields(self, file_hash: str, custom_fields: Dict[str, Any]) -> Dict[str, Any]:
        """
        Merge custom_fields into the existing custom_fields for a file.

        Returns:
            The merged custom_fields dict.
        """
        pass

    @abstractmethod
    def find_files_without_version(self, process_name: str, target_version: str) -> List[Dict]:
        """
        Find files that do not have a specific processing version stamped.

        Args:
            process_name: The processing step key (e.g., "summarization")
            target_version: The version string to check for

        Returns:
            List of metadata dicts for files missing the target version
        """
        pass

    @abstractmethod
    def update_metadata(self, file_hash: str, updates: Dict[str, Any]) -> bool:
        """
        Merge arbitrary field updates into an existing metadata record.

        Args:
            file_hash: SHA-256 hash of the file
            updates: Dict of field names to new values (JSON-serialisable dicts
                     are automatically encoded)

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
    def download(self, blob_name: str) -> Optional[bytes]:
        """Download blob content.

        Args:
            blob_name: Name of the blob

        Returns:
            Blob content as bytes, or None if not found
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

    @abstractmethod
    def list_blobs_with_metadata(self) -> List[Dict[str, Any]]:
        """
        List every blob in the container with name + last_modified + size.

        Used by the admin orphan-blob sweep to find blobs whose owning
        metadata row no longer exists (or never existed because a
        retryable failure was never retried).

        Returns:
            List of dicts: {"name": str, "last_modified": datetime, "size": int}
        """
        pass
