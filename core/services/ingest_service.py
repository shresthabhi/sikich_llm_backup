"""Service for file ingestion and indexing operations"""

import os
import uuid
import tempfile
from datetime import datetime
from typing import List, Dict, Optional, Callable
from langchain_community.vectorstores import AzureSearch
from langchain_text_splitters import RecursiveCharacterTextSplitter

from .base_service import BaseService
from ..models.metadata import FileMetadata
from ..repositories import MetadataRepository, BlobRepository
from ..processing.file_processor import MultiFormatProcessor
from ..processing.deduplication import DeduplicationService


class IngestService(BaseService):
    """
    Handles file upload, processing, and indexing operations.

    Responsibilities:
    - File upload to blob storage
    - Document processing (multi-format loading)
    - Text chunking and embedding
    - Vector store indexing
    - Metadata management
    - Deduplication handling
    """

    def __init__(
        self,
        metadata_repo: MetadataRepository,
        blob_repo: BlobRepository,
        vector_store: AzureSearch,
        text_splitter: RecursiveCharacterTextSplitter,
        file_processor: MultiFormatProcessor,
        dedup_service: DeduplicationService
    ):
        """
        Initialize ingest service with dependencies.

        Args:
            metadata_repo: Repository for file metadata operations
            blob_repo: Repository for blob storage operations
            vector_store: Azure AI Search vector store
            text_splitter: Text chunking utility
            file_processor: Multi-format document processor
            dedup_service: Deduplication service
        """
        super().__init__("ingest_service")

        self.metadata_repo = metadata_repo
        self.blob_repo = blob_repo
        self.vector_store = vector_store
        self.text_splitter = text_splitter
        self.file_processor = file_processor
        self.dedup_service = dedup_service

    def ingest_and_index(
        self,
        uploaded_files: List,
        tags: List[str] = None,
        progress_callback: Optional[Callable[[int, int, str], Optional[bool]]] = None
    ) -> Dict:
        """
        Process and index multiple files with deduplication.

        Args:
            uploaded_files: List of uploaded file objects from Streamlit
            tags: Optional list of tags to apply to all files
            progress_callback: Optional callback function(current, total, status_message)
                             Returns False to cancel processing

        Returns:
            Dictionary with results:
            {
                'processed': int,
                'skipped': int,
                'failed': int,
                'details': List[str],
                'duplicates': List[Dict]  # Files that need user decision
            }
        """
        self._log_operation_start("ingest_and_index", file_count=len(uploaded_files) if isinstance(uploaded_files, list) else 1)

        results = {
            'processed': 0,
            'skipped': 0,
            'failed': 0,
            'details': [],
            'duplicates': []
        }

        # Handle single file or list of files
        if not isinstance(uploaded_files, list):
            uploaded_files = [uploaded_files]

        total_files = len(uploaded_files)

        for idx, file in enumerate(uploaded_files, 1):
            if file is None:
                continue

            # Progress update with cancellation check
            if progress_callback:
                should_continue = progress_callback(idx, total_files, f"Processing {file.name}...")
                if should_continue is False:
                    self.logger.warning(f"Upload cancelled by user at file {idx}/{total_files}")
                    results['details'].append(f"⚠️ Upload cancelled after processing {idx-1}/{total_files} files")
                    break

            try:
                # Process single file
                file_result = self._process_single_file(
                    file, tags, idx, total_files, progress_callback
                )

                # Update results based on file_result
                if file_result['status'] == 'processed':
                    results['processed'] += 1
                    results['details'].append(file_result['message'])
                elif file_result['status'] == 'duplicate':
                    results['duplicates'].append(file_result['data'])
                    results['skipped'] += 1
                elif file_result['status'] == 'cancelled':
                    results['details'].append(file_result['message'])
                    break
                elif file_result['status'] == 'failed':
                    results['failed'] += 1
                    results['details'].append(file_result['message'])

            except Exception as e:
                self.logger.error(f"[{idx}/{total_files}] Error processing {file.name}: {str(e)}", exc_info=True)
                results['failed'] += 1
                results['details'].append(f"❌ {file.name}: {str(e)}")

        self._log_operation_end(
            "ingest_and_index",
            success=True,
            processed=results['processed'],
            skipped=results['skipped'],
            failed=results['failed']
        )

        return results

    def _process_single_file(
        self,
        file,
        tags: List[str],
        idx: int,
        total_files: int,
        progress_callback: Optional[Callable]
    ) -> Dict:
        """
        Process a single file through the ingestion pipeline.

        Returns:
            Dictionary with status and message/data
        """
        # 1. Calculate hash
        if progress_callback:
            if progress_callback(idx, total_files, f"Calculating hash for {file.name}...") is False:
                return {'status': 'cancelled', 'message': '⚠️ Upload cancelled'}

        file_hash = self.dedup_service.calculate_hash(file.getvalue())
        self.logger.debug(f"[{idx}/{total_files}] File hash: {file_hash[:16]}...")

        # 2. Check duplicates
        if progress_callback:
            if progress_callback(idx, total_files, f"Checking for duplicates: {file.name}...") is False:
                return {'status': 'cancelled', 'message': '⚠️ Upload cancelled'}

        is_dup, existing = self.dedup_service.check_duplicate(file_hash)
        if is_dup:
            self.logger.warning(f"Duplicate detected: {file.name} (hash: {file_hash[:16]}...)")
            return {
                'status': 'duplicate',
                'data': {
                    'file': file,
                    'filename': file.name,
                    'existing_metadata': existing
                }
            }

        # 3. Create temporary file for processing
        tmp_path = None
        blob_name = None

        try:
            with tempfile.NamedTemporaryFile(delete=False, suffix=f"_{file.name}") as tmp:
                tmp.write(file.getvalue())
                tmp_path = tmp.name

            # 4. Detect file type
            if progress_callback:
                if progress_callback(idx, total_files, f"Detecting file type: {file.name}...") is False:
                    return {'status': 'cancelled', 'message': '⚠️ Upload cancelled'}

            file_type = self.file_processor.detect_file_type(file.name, file.getvalue())
            self.logger.info(f"[{idx}/{total_files}] Detected file type: {file_type} for {file.name}")

            # 5. Auto-convert if unsupported
            if not self.file_processor.is_supported(file_type):
                self.logger.warning(f"Unsupported file type {file_type}, attempting conversion for {file.name}")
                try:
                    tmp_path = self.file_processor.convert_to_pdf(tmp_path, file_type)
                    file_type = 'pdf'
                    self.logger.info(f"Successfully converted {file.name} to PDF")
                except Exception as e:
                    self.logger.error(f"Failed to convert {file.name}: {str(e)}")
                    return {
                        'status': 'failed',
                        'message': f"❌ {file.name}: Unsupported format ({file_type})"
                    }

            # 6. Upload to Blob Storage
            if progress_callback:
                if progress_callback(idx, total_files, f"Uploading to Azure Blob: {file.name}...") is False:
                    return {'status': 'cancelled', 'message': '⚠️ Upload cancelled'}

            blob_name = f"{file_hash}_{file.name}"
            file.seek(0)
            self.blob_repo.upload(file.getvalue(), blob_name)
            self.logger.info(f"Successfully uploaded {file.name} to blob storage")

            # 7. Load document with appropriate loader
            if progress_callback:
                if progress_callback(idx, total_files, f"Loading document: {file.name}...") is False:
                    # Cleanup: Delete blob
                    try:
                        self.blob_repo.delete(blob_name)
                    except:
                        pass
                    return {'status': 'cancelled', 'message': '⚠️ Upload cancelled'}

            documents = self.file_processor.load_document(tmp_path, file_type)
            self.logger.info(f"Loaded {len(documents)} document(s) from {file.name}")

            # 8. Add metadata to chunks
            chunk_ids = []
            for doc in documents:
                doc_id = str(uuid.uuid4())
                doc.metadata.update({
                    'document_id': doc_id,
                    'file_hash': file_hash,
                    'original_filename': file.name,
                    'upload_timestamp': datetime.utcnow().isoformat()
                })
                chunk_ids.append(doc_id)

            # 9. Chunk and index
            if progress_callback:
                if progress_callback(idx, total_files, f"Chunking text: {file.name}...") is False:
                    # Cleanup partial upload
                    try:
                        self.blob_repo.delete(blob_name)
                    except:
                        pass
                    return {'status': 'cancelled', 'message': '⚠️ Upload cancelled'}

            chunks = self.text_splitter.split_documents(documents)
            self.logger.info(f"Split {file.name} into {len(chunks)} chunks")

            if progress_callback:
                if progress_callback(idx, total_files, f"Indexing {len(chunks)} chunks: {file.name}...") is False:
                    # Cleanup partial upload
                    try:
                        self.blob_repo.delete(blob_name)
                    except:
                        pass
                    return {'status': 'cancelled', 'message': '⚠️ Upload cancelled'}

            self.vector_store.add_documents(chunks)
            self.logger.info(f"Successfully indexed {len(chunks)} chunks for {file.name}")

            # 10. Save metadata
            if progress_callback:
                progress_callback(idx, total_files, f"Saving metadata: {file.name}...")

            file_metadata = FileMetadata(
                file_hash=file_hash,
                original_filename=file.name,
                file_size=len(file.getvalue()),
                file_type=file_type,
                tags=tags or [],
                blob_name=blob_name,
                chunk_ids=chunk_ids,
                status='indexed',
                upload_timestamp=datetime.utcnow().isoformat(),
            )
            self.metadata_repo.save(file_metadata.to_dict())

            self.logger.info(f"[{idx}/{total_files}] ✅ Successfully processed {file.name}")

            return {
                'status': 'processed',
                'message': f"✅ {file.name}: Successfully indexed ({len(chunks)} chunks)"
            }

        finally:
            # Cleanup temp file
            if tmp_path and os.path.exists(tmp_path):
                try:
                    os.remove(tmp_path)
                    self.logger.debug(f"Cleaned up temporary file: {tmp_path}")
                except Exception as cleanup_error:
                    self.logger.warning(f"Failed to cleanup temporary file {tmp_path}: {cleanup_error}")

    def process_single_duplicate(
        self,
        file,
        file_hash: str,
        action: str,
        new_tags: List[str] = None
    ) -> Dict:
        """
        Handle a single duplicate file based on user action.

        Args:
            file: Uploaded file object
            file_hash: SHA-256 hash (from existing metadata)
            action: 'skip', 'update', or 'force'
            new_tags: New tags to add if action is 'update'

        Returns:
            Result dictionary with status and message
        """
        self._log_operation_start("process_duplicate", action=action, filename=file.name)

        if action == 'skip':
            return {'status': 'skipped', 'message': f"Skipped duplicate: {file.name}"}

        elif action == 'update':
            if new_tags:
                self.metadata_repo.update_tags(file_hash, new_tags)
            return {'status': 'updated', 'message': f"Updated tags for: {file.name}"}

        elif action == 'force':
            # First delete the existing entry
            try:
                # Delete will be handled by FileService
                from .file_service import FileService
                # Note: This creates a circular dependency issue - should be injected
                # For now, just delete metadata and blob directly
                metadata = self.metadata_repo.get_by_hash(file_hash)
                if metadata:
                    # Delete from blob storage
                    self.blob_repo.delete(metadata['blob_name'])
                    # Delete metadata
                    self.metadata_repo.delete(file_hash)
            except Exception as e:
                self.logger.warning(f"Error during delete before re-index: {e}")

            # Re-index the file (process as new)
            result = self.ingest_and_index([file], new_tags)
            if result['processed'] > 0:
                return {'status': 'reindexed', 'message': f"Re-indexed: {file.name}"}
            else:
                return {'status': 'error', 'message': f"Failed to re-index: {file.name}"}

        return {'status': 'error', 'message': 'Invalid action'}
