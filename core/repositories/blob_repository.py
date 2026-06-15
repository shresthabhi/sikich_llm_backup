"""Azure Blob Storage implementation of BlobRepository"""

from typing import Optional, List, Dict, Any
from datetime import datetime, timedelta
from azure.storage.blob import BlobServiceClient, generate_blob_sas, BlobSasPermissions, ContentSettings
from .base_repository import BlobRepository


class AzureBlobRepository(BlobRepository):
    """
    Azure Blob Storage implementation of the blob repository.

    Handles all blob storage operations including upload, delete,
    and SAS URL generation.
    """

    def __init__(self, blob_service_client: BlobServiceClient, container_name: str):
        """
        Initialize Azure Blob repository.

        Args:
            blob_service_client: Azure BlobServiceClient instance
            container_name: Name of the storage container
        """
        self.blob_service = blob_service_client
        self.container_name = container_name

    def upload(self, file_content: bytes, blob_name: str, content_type: str = None) -> str:
        """
        Upload file to Azure Blob Storage.

        Args:
            file_content: File content as bytes
            blob_name: Name for the blob
            content_type: Optional MIME type (auto-detected from extension if not provided)

        Returns:
            URL of the uploaded blob
        """
        blob_client = self.blob_service.get_blob_client(
            container=self.container_name,
            blob=blob_name
        )

        # Auto-detect content type if not provided
        if not content_type:
            content_type = self._detect_content_type(blob_name)

        # Set content settings for inline display
        content_settings = ContentSettings(
            content_type=content_type,
            content_disposition='inline'
        )

        blob_client.upload_blob(
            file_content,
            overwrite=True,
            content_settings=content_settings
        )

        return blob_client.url

    def download(self, blob_name: str) -> Optional[bytes]:
        """Download blob content from Azure Blob Storage."""
        try:
            blob_client = self.blob_service.get_blob_client(
                container=self.container_name,
                blob=blob_name
            )
            return blob_client.download_blob().readall()
        except Exception:
            return None

    def delete(self, blob_name: str) -> bool:
        """
        Delete blob from Azure Blob Storage.

        Args:
            blob_name: Name of the blob to delete

        Returns:
            True if successful

        Raises:
            Exception if deletion fails
        """
        blob_client = self.blob_service.get_blob_client(
            container=self.container_name,
            blob=blob_name
        )
        blob_client.delete_blob()
        return True

    def generate_sas_url(self, blob_name: str, expiry_hours: int = 1) -> Optional[str]:
        """
        Generate time-limited SAS URL for blob access.

        Args:
            blob_name: Name of the blob
            expiry_hours: Number of hours until URL expires

        Returns:
            SAS URL string or None if credentials unavailable
        """
        # Get account credentials from connection string
        account_name, account_key = self._get_account_credentials()

        if not account_name or not account_key:
            return None

        # Determine content type for inline display
        ext = blob_name.lower().rsplit('.', 1)[-1] if '.' in blob_name else ''
        content_type = self._get_content_type_for_extension(ext)

        # Generate SAS token
        sas_token = generate_blob_sas(
            account_name=account_name,
            container_name=self.container_name,
            blob_name=blob_name,
            account_key=account_key,
            permission=BlobSasPermissions(read=True),
            expiry=datetime.utcnow() + timedelta(hours=expiry_hours),
            content_disposition='inline',
            content_type=content_type
        )

        # Construct full URL
        sas_url = f"https://{account_name}.blob.core.windows.net/{self.container_name}/{blob_name}?{sas_token}"

        return sas_url

    def exists(self, blob_name: str) -> bool:
        """
        Check if blob exists in Azure Blob Storage.

        Args:
            blob_name: Name of the blob

        Returns:
            True if blob exists
        """
        blob_client = self.blob_service.get_blob_client(
            container=self.container_name,
            blob=blob_name
        )
        return blob_client.exists()

    def list_blobs_with_metadata(self) -> List[Dict[str, Any]]:
        """
        List every blob in the container with name, last_modified, size.

        Used by the admin orphan-blob sweep. Returns an empty list on any
        underlying SDK failure rather than raising, so the sweep can
        report partial progress and the caller can retry.
        """
        try:
            container_client = self.blob_service.get_container_client(
                self.container_name
            )
            out: List[Dict[str, Any]] = []
            for blob in container_client.list_blobs():
                out.append({
                    "name": blob.name,
                    "last_modified": blob.last_modified,
                    "size": int(getattr(blob, "size", 0) or 0),
                })
            return out
        except Exception:
            return []

    def _get_account_credentials(self) -> tuple[Optional[str], Optional[str]]:
        """
        Extract account name and key from blob service client.

        Returns:
            Tuple of (account_name, account_key)
        """
        try:
            # Get connection string from environment or service client
            import os
            conn_str = os.getenv("AZURE_STORAGE_CONNECTION_STRING")

            if not conn_str:
                return None, None

            account_name = None
            account_key = None

            for part in conn_str.split(';'):
                if part.startswith('AccountName='):
                    account_name = part.split('=', 1)[1]
                elif part.startswith('AccountKey='):
                    account_key = part.split('=', 1)[1]

            return account_name, account_key

        except Exception:
            return None, None

    def _detect_content_type(self, blob_name: str) -> str:
        """
        Detect content type from file extension.

        Args:
            blob_name: Name of the blob

        Returns:
            MIME type string
        """
        ext = blob_name.lower().rsplit('.', 1)[-1] if '.' in blob_name else ''
        return self._get_content_type_for_extension(ext)

    def _get_content_type_for_extension(self, ext: str) -> str:
        """
        Get MIME type for file extension.

        Args:
            ext: File extension (without dot)

        Returns:
            MIME type string
        """
        content_types = {
            'pdf': 'application/pdf',
            'docx': 'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
            'doc': 'application/msword',
            'pptx': 'application/vnd.openxmlformats-officedocument.presentationml.presentation',
            'ppt': 'application/vnd.ms-powerpoint',
            'xlsx': 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
            'xls': 'application/vnd.ms-excel',
            'txt': 'text/plain',
            'md': 'text/markdown',
            'png': 'image/png',
            'jpg': 'image/jpeg',
            'jpeg': 'image/jpeg'
        }
        return content_types.get(ext, 'application/octet-stream')
