"""Deduplication service for file hash calculation and duplicate detection"""

import hashlib
from typing import Tuple, Optional, Dict


class DeduplicationService:
    """Service for calculating file hashes and checking for duplicates"""

    def __init__(self, metadata_manager):
        """
        Initialize deduplication service

        Args:
            metadata_manager: FileMetadataManager instance for checking existing files
        """
        self.metadata_manager = metadata_manager

    def calculate_hash(self, file_bytes: bytes) -> str:
        """
        Calculate SHA-256 hash of file contents

        Args:
            file_bytes: File contents as bytes

        Returns:
            SHA-256 hash as hex string
        """
        hash_obj = hashlib.sha256()
        hash_obj.update(file_bytes)
        return hash_obj.hexdigest()

    def calculate_hash_streaming(self, file, chunk_size: int = 4096) -> str:
        """
        Calculate SHA-256 hash using streaming (for large files)

        Args:
            file: File object with read() and seek() methods
            chunk_size: Size of chunks to read (default: 4096 bytes)

        Returns:
            SHA-256 hash as hex string
        """
        hash_obj = hashlib.sha256()
        file.seek(0)

        while True:
            chunk = file.read(chunk_size)
            if not chunk:
                break
            hash_obj.update(chunk)

        file.seek(0)  # Reset file pointer
        return hash_obj.hexdigest()

    def check_duplicate(self, file_hash: str) -> Tuple[bool, Optional[Dict]]:
        """
        Check if a file with the given hash already exists

        Args:
            file_hash: SHA-256 hash of the file

        Returns:
            Tuple of (is_duplicate, existing_metadata)
            - is_duplicate: True if file already exists
            - existing_metadata: Metadata dict if duplicate, None otherwise
        """
        existing_metadata = self.metadata_manager.get_file_by_hash(file_hash)

        if existing_metadata:
            return (True, existing_metadata)
        else:
            return (False, None)
