"""Metadata manager for Azure Table Storage operations"""

import os
import json
from datetime import datetime
from typing import List, Dict, Optional
from azure.data.tables import TableServiceClient, TableClient
from azure.core.exceptions import ResourceNotFoundError


class FileMetadataManager:
    """Manages file metadata in Azure Table Storage"""

    def __init__(self, connection_string: str = None, table_name: str = None):
        """
        Initialize metadata manager

        Args:
            connection_string: Azure Storage connection string (from env if not provided)
            table_name: Table name (from env if not provided)
        """
        self.connection_string = connection_string or os.getenv("AZURE_STORAGE_CONNECTION_STRING")
        self.table_name = table_name or os.getenv("AZURE_METADATA_TABLE_NAME", "file_metadata")

        if not self.connection_string:
            raise ValueError("Azure Storage connection string not provided")

        # Initialize Table Service Client
        self.table_service = TableServiceClient.from_connection_string(self.connection_string)

        # Create table if it doesn't exist
        self._ensure_table_exists()

        # Get table client
        self.table_client = self.table_service.get_table_client(self.table_name)

    def _ensure_table_exists(self):
        """Create table if it doesn't exist"""
        try:
            self.table_service.create_table(self.table_name)
        except Exception:
            # Table already exists, which is fine
            pass

    def save_metadata(self, metadata: Dict) -> None:
        """
        Save file metadata to Table Storage

        Args:
            metadata: Dictionary containing file metadata
                Required fields: file_hash, original_filename, file_size, file_type,
                                upload_timestamp, blob_name, chunk_ids, status
                Optional fields: tags, uploader, error_message
        """
        # Validate required fields
        required_fields = ['file_hash', 'original_filename', 'file_size', 'file_type',
                          'upload_timestamp', 'blob_name', 'chunk_ids', 'status']
        for field in required_fields:
            if field not in metadata:
                raise ValueError(f"Missing required field: {field}")

        # Prepare entity for Table Storage
        entity = {
            'PartitionKey': metadata['file_hash'],  # Use hash as partition key
            'RowKey': metadata['upload_timestamp'],  # Use timestamp as row key
            'original_filename': metadata['original_filename'],
            'file_size': metadata['file_size'],
            'file_type': metadata['file_type'],
            'blob_name': metadata['blob_name'],
            'chunk_ids': json.dumps(metadata['chunk_ids']),  # Store as JSON string
            'status': metadata['status'],
            'tags': json.dumps(metadata.get('tags', [])),  # Store as JSON string
            'uploader': metadata.get('uploader', ''),
            'error_message': metadata.get('error_message', ''),
        }

        # Insert or update entity
        self.table_client.upsert_entity(entity)

    def get_file_by_hash(self, file_hash: str) -> Optional[Dict]:
        """
        Retrieve file metadata by hash

        Args:
            file_hash: SHA-256 hash of the file

        Returns:
            Dictionary with file metadata, or None if not found
        """
        try:
            # Query all entities with this partition key (file_hash)
            query_filter = f"PartitionKey eq '{file_hash}'"
            entities = list(self.table_client.query_entities(query_filter))

            if not entities:
                return None

            # Get the most recent entry (should only be one, but just in case)
            entity = entities[0]

            # Convert back to metadata dict
            metadata = {
                'file_hash': entity['PartitionKey'],
                'upload_timestamp': entity['RowKey'],
                'original_filename': entity['original_filename'],
                'file_size': entity['file_size'],
                'file_type': entity['file_type'],
                'blob_name': entity['blob_name'],
                'chunk_ids': json.loads(entity['chunk_ids']),
                'status': entity['status'],
                'tags': json.loads(entity.get('tags', '[]')),
                'uploader': entity.get('uploader', ''),
                'error_message': entity.get('error_message', ''),
            }

            return metadata

        except ResourceNotFoundError:
            return None
        except Exception as e:
            print(f"Error retrieving metadata: {e}")
            return None

    def list_all_files(self, tags: Optional[List[str]] = None) -> List[Dict]:
        """
        List all uploaded files with optional tag filtering

        Args:
            tags: Optional list of tags to filter by

        Returns:
            List of file metadata dictionaries
        """
        try:
            # Get all entities
            entities = list(self.table_client.list_entities())

            # Convert to metadata dicts
            files = []
            for entity in entities:
                metadata = {
                    'file_hash': entity['PartitionKey'],
                    'upload_timestamp': entity['RowKey'],
                    'original_filename': entity['original_filename'],
                    'file_size': entity['file_size'],
                    'file_type': entity['file_type'],
                    'blob_name': entity['blob_name'],
                    'chunk_ids': json.loads(entity['chunk_ids']),
                    'status': entity['status'],
                    'tags': json.loads(entity.get('tags', '[]')),
                    'uploader': entity.get('uploader', ''),
                    'error_message': entity.get('error_message', ''),
                }

                # Filter by tags if provided
                if tags:
                    file_tags = set(metadata['tags'])
                    if not any(tag in file_tags for tag in tags):
                        continue

                files.append(metadata)

            # Sort by upload timestamp (most recent first)
            files.sort(key=lambda x: x['upload_timestamp'], reverse=True)

            return files

        except Exception as e:
            print(f"Error listing files: {e}")
            return []

    def delete_file(self, file_hash: str) -> Dict:
        """
        Delete file metadata from Table Storage

        Args:
            file_hash: SHA-256 hash of the file

        Returns:
            Dictionary with deleted file metadata
        """
        try:
            # Get metadata before deletion
            metadata = self.get_file_by_hash(file_hash)

            if not metadata:
                raise ValueError(f"File with hash {file_hash} not found")

            # Delete entity
            self.table_client.delete_entity(
                partition_key=file_hash,
                row_key=metadata['upload_timestamp']
            )

            return metadata

        except Exception as e:
            raise Exception(f"Failed to delete metadata: {e}")

    def update_tags(self, file_hash: str, tags: List[str]) -> None:
        """
        Update tags for an existing file

        Args:
            file_hash: SHA-256 hash of the file
            tags: New list of tags
        """
        try:
            # Get existing metadata
            metadata = self.get_file_by_hash(file_hash)

            if not metadata:
                raise ValueError(f"File with hash {file_hash} not found")

            # Update tags
            entity = {
                'PartitionKey': file_hash,
                'RowKey': metadata['upload_timestamp'],
                'tags': json.dumps(tags)
            }

            # Merge update (only update tags field)
            self.table_client.update_entity(entity, mode='merge')

        except Exception as e:
            raise Exception(f"Failed to update tags: {e}")

    def update_status(self, file_hash: str, status: str, error_message: str = "") -> None:
        """
        Update status for an existing file

        Args:
            file_hash: SHA-256 hash of the file
            status: New status value
            error_message: Optional error message
        """
        try:
            # Get existing metadata
            metadata = self.get_file_by_hash(file_hash)

            if not metadata:
                raise ValueError(f"File with hash {file_hash} not found")

            # Update status
            entity = {
                'PartitionKey': file_hash,
                'RowKey': metadata['upload_timestamp'],
                'status': status,
                'error_message': error_message
            }

            # Merge update
            self.table_client.update_entity(entity, mode='merge')

        except Exception as e:
            raise Exception(f"Failed to update status: {e}")
