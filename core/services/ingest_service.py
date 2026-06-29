"""Service for file ingestion and indexing operations"""

import os
import re
import uuid
import json
import tempfile
import threading
from collections import OrderedDict
from datetime import datetime, timezone
from typing import List, Dict, Optional, Callable, Any, Tuple
from langchain_community.vectorstores import AzureSearch
from langchain_text_splitters import RecursiveCharacterTextSplitter

from .base_service import BaseService
from ..llm import LLMProvider
from ..models.metadata import FileMetadata
from ..models.upload_result import (
    FileUploadOutcome,
    ReasonCode,
    Status as OutcomeStatus,
    DuplicateRef,
    classify_exception,
)
from ..repositories import MetadataRepository, BlobRepository
from ..repositories.graph_repository import GraphRepository


def _utc_now_iso() -> str:
    """tz-aware UTC now as naive ISO 8601 string.

    Drop-in replacement for the deprecated `datetime.utcnow().isoformat()`.
    Produces the same wire format (no `+00:00` suffix) so downstream
    parsers and table-storage rows stay byte-identical.
    """
    return datetime.now(timezone.utc).replace(tzinfo=None).isoformat()
from ..processing.file_processor import MultiFormatProcessor
from ..processing.deduplication import DeduplicationService


# ---------------------------------------------------------------------------
# Per-hash in-process lock registry
# ---------------------------------------------------------------------------
# Bounded LRU. threading.Lock is not weak-referenceable, so we hand-manage
# eviction with a refcount, falling back to FIFO eviction if the dict ever
# exceeds _HASH_LOCKS_LIMIT (DOS guard).
# Acquisition is non-blocking; a collision returns DUPLICATE_IN_BATCH.

_HASH_LOCKS: "OrderedDict[str, threading.Lock]" = OrderedDict()
_HASH_LOCKS_REFCOUNT: Dict[str, int] = {}
_HASH_LOCKS_GUARD = threading.Lock()
_HASH_LOCKS_LIMIT = 10_000


def _acquire_hash_lock(file_hash: str) -> Optional[threading.Lock]:
    """Non-blocking acquire of the per-hash lock.

    Returns the acquired lock on success, None if already held by another
    ingest worker in this process.
    """
    with _HASH_LOCKS_GUARD:
        lock = _HASH_LOCKS.get(file_hash)
        if lock is None:
            if len(_HASH_LOCKS) >= _HASH_LOCKS_LIMIT:
                _HASH_LOCKS.popitem(last=False)
            lock = threading.Lock()
            _HASH_LOCKS[file_hash] = lock
            _HASH_LOCKS_REFCOUNT[file_hash] = 0
        _HASH_LOCKS_REFCOUNT[file_hash] = _HASH_LOCKS_REFCOUNT.get(file_hash, 0) + 1

    if lock.acquire(blocking=False):
        return lock

    with _HASH_LOCKS_GUARD:
        _HASH_LOCKS_REFCOUNT[file_hash] = _HASH_LOCKS_REFCOUNT.get(file_hash, 1) - 1
        if _HASH_LOCKS_REFCOUNT[file_hash] <= 0:
            _HASH_LOCKS_REFCOUNT.pop(file_hash, None)
            _HASH_LOCKS.pop(file_hash, None)
    return None


def _release_hash_lock(file_hash: str, lock: threading.Lock) -> None:
    """Release and best-effort evict from the registry."""
    try:
        lock.release()
    except RuntimeError:
        pass
    with _HASH_LOCKS_GUARD:
        count = _HASH_LOCKS_REFCOUNT.get(file_hash, 1) - 1
        if count <= 0:
            _HASH_LOCKS_REFCOUNT.pop(file_hash, None)
            _HASH_LOCKS.pop(file_hash, None)
        else:
            _HASH_LOCKS_REFCOUNT[file_hash] = count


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
        text_splitter,  # RecursiveCharacterTextSplitter or SmartChunker
        file_processor: MultiFormatProcessor,
        dedup_service: DeduplicationService,
        llm_provider: LLMProvider,
        graph_repo: Optional[GraphRepository] = None,
        search_client: Optional[Any] = None,
        name_list_service=None,
    ):
        super().__init__("ingest_service")

        self.metadata_repo = metadata_repo
        self.blob_repo = blob_repo
        self.vector_store = vector_store
        self.text_splitter = text_splitter
        self.file_processor = file_processor
        self.dedup_service = dedup_service
        self.llm_provider = llm_provider
        self.graph_repo = graph_repo
        self.search_client = search_client
        self.name_list_service = name_list_service

    def _patch_chunk_field(self, chunk_ids: list, field_name: str, value: str) -> None:
        """Patch a top-level field on indexed chunks in Azure AI Search."""
        if not self.search_client or not chunk_ids:
            return
        try:
            batch = [{"id": cid, field_name: value, "@search.action": "merge"} for cid in chunk_ids]
            for i in range(0, len(batch), 500):
                self.search_client.upload_documents(documents=batch[i:i+500])
            self.logger.debug(f"Patched {field_name}={value} on {len(chunk_ids)} chunks")
        except Exception as e:
            self.logger.warning(f"Failed to patch {field_name} field: {e}")

    def _patch_anonymization_field(self, chunk_ids: list, is_anonymized: str) -> None:
        """Patch the top-level 'is_anonymized' field on indexed chunks."""
        if not self.search_client or not chunk_ids:
            return
        try:
            batch = [{"id": cid, "is_anonymized": is_anonymized, "@search.action": "merge"} for cid in chunk_ids]
            for i in range(0, len(batch), 500):
                self.search_client.upload_documents(documents=batch[i:i+500])
            self.logger.debug(f"Patched is_anonymized={is_anonymized} on {len(chunk_ids)} chunks")
        except Exception as e:
            self.logger.warning(f"Failed to patch is_anonymized field: {e}")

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
                outcome = self._process_single_file(
                    file, tags, idx, total_files, progress_callback
                )

                detail = {
                    "filename": outcome.filename,
                    "file_id": outcome.file_id,
                    "status": outcome.status.value,
                    "reason_code": outcome.reason_code.value,
                    "reason_label": outcome.reason_label,
                    "reason_detail": outcome.reason_detail,
                }
                if outcome.status == OutcomeStatus.PROCESSED:
                    results['processed'] += 1
                    results['details'].append(detail)
                elif outcome.status == OutcomeStatus.SKIPPED:
                    results['skipped'] += 1
                    results['details'].append(detail)
                    if outcome.reason_code == ReasonCode.DUPLICATE_EXISTING:
                        dup_payload = {
                            "filename": outcome.filename,
                            "existing_metadata": (
                                outcome.duplicate_of.as_dict() if outcome.duplicate_of else None
                            ),
                        }
                        results['duplicates'].append(dup_payload)
                else:  # FAILED
                    results['failed'] += 1
                    results['details'].append(detail)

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
        progress_callback: Optional[Callable],
        step_callback: Optional[Callable] = None,
        file_id: Optional[str] = None,
    ) -> FileUploadOutcome:
        """
        Process a single file through the ingestion pipeline.

        Returns a FileUploadOutcome (structured result). Caller is
        responsible for serializing to the SSE event payload (see
        outcome.as_event_payload()) or to the legacy /upload dict (see
        ingest_and_index).

        Args:
            file: file-like object with .name and .getvalue()
            file_id: client-correlation id. Defaults to a server-generated
                     uuid4 when omitted.
            step_callback: optional callable(filename, step_id, state, message)

        Concurrency: serialized per file_hash by both an in-process lock
        (_HASH_LOCKS) and an Azure Table claim row (claim_hash). Both
        layers must agree before any blob/chunk/index work begins.
        """
        if file_id is None:
            file_id = str(uuid.uuid4())

        tmp_path = None
        blob_name = None
        file_hash: Optional[str] = None
        lock: Optional[threading.Lock] = None
        claimed = False
        blob_uploaded = False           # True once original bytes are in blob storage
        indexed_ids: Optional[List[str]] = None
        outcome: Optional[FileUploadOutcome] = None  # inspected by finally for cleanup

        def _cb(step: str, state: str, message: str) -> None:
            if step_callback:
                try:
                    step_callback(file.name, step, state, message)
                except Exception:
                    pass

        try:
            # 0. Empty-file guard (cheap). No hash/claim/blob yet → no cleanup.
            file_bytes = file.getvalue()
            if not file_bytes:
                outcome = FileUploadOutcome(
                    filename=file.name,
                    file_id=file_id,
                    status=OutcomeStatus.FAILED,
                    reason_code=ReasonCode.EMPTY_FILE,
                    reason_detail="File contains zero bytes.",
                )
                return outcome

            # 1. Hash + duplicate check.
            _cb("hash", "start", "Computing file hash")
            file_hash = self.dedup_service.calculate_hash(file_bytes)
            _cb("hash", "done", f"{file_hash[:12]}...")

            is_dup, existing = self.dedup_service.check_duplicate(file_hash)
            if is_dup:
                self.logger.info(
                    f"Skip {file.name}: already in library (hash {file_hash[:16]}...)"
                )
                dup_ref = None
                if isinstance(existing, dict):
                    dup_ref = DuplicateRef(
                        file_hash=existing.get("file_hash", file_hash),
                        filename=existing.get("original_filename", ""),
                    )
                outcome = FileUploadOutcome(
                    filename=file.name,
                    file_id=file_id,
                    status=OutcomeStatus.SKIPPED,
                    reason_code=ReasonCode.DUPLICATE_EXISTING,
                    reason_detail=(
                        f"This file matches an existing document"
                        + (f' "{dup_ref.filename}"' if dup_ref and dup_ref.filename else "")
                        + "."
                    ),
                    file_hash=file_hash,
                    duplicate_of=dup_ref,
                )
                return outcome

            # 2. In-process per-hash lock (non-blocking).
            lock = _acquire_hash_lock(file_hash)
            if lock is None:
                self.logger.info(
                    f"Skip {file.name}: same hash being processed in this batch "
                    f"({file_hash[:16]}...)"
                )
                outcome = FileUploadOutcome(
                    filename=file.name,
                    file_id=file_id,
                    status=OutcomeStatus.SKIPPED,
                    reason_code=ReasonCode.DUPLICATE_IN_BATCH,
                    reason_detail=(
                        "Another file with the same content was already being "
                        "processed in this batch."
                    ),
                    file_hash=file_hash,
                )
                return outcome

            # 3. Cross-process atomic claim via Azure Table.
            claimed = self.metadata_repo.claim_hash(file_hash, file.name)
            if not claimed:
                self.logger.info(
                    f"Skip {file.name}: claim held by another worker "
                    f"({file_hash[:16]}...)"
                )
                outcome = FileUploadOutcome(
                    filename=file.name,
                    file_id=file_id,
                    status=OutcomeStatus.SKIPPED,
                    reason_code=ReasonCode.DUPLICATE_IN_BATCH,
                    reason_detail=(
                        "Another upload worker is already ingesting this file."
                    ),
                    file_hash=file_hash,
                )
                return outcome

            # 4. Upload original bytes to blob storage FIRST — before extract.
            #    Rationale: if any downstream step (extract/chunk/index/metadata)
            #    fails, the original file is already safely stored, so a
            #    server-side retry-from-blob can re-run the pipeline without a
            #    client re-upload. Non-retryable failures (unsupported type)
            #    delete this blob again in the finally cleanup, so storage is
            #    not polluted by junk files.
            blob_name = f"{file_hash}_{file.name}"
            try:
                file.seek(0)
                _cb("upload", "start", "Uploading to storage")
                self.blob_repo.upload(file_bytes, blob_name)
                blob_uploaded = True
                _cb("upload", "done", f"{len(file_bytes) // 1024} KB uploaded")
            except Exception as e:
                self.logger.error(f"Blob upload failed for {file.name}: {e}", exc_info=True)
                outcome = FileUploadOutcome(
                    filename=file.name, file_id=file_id, status=OutcomeStatus.FAILED,
                    reason_code=ReasonCode.BLOB_UPLOAD_FAILED,
                    reason_detail=str(e), file_hash=file_hash,
                    error_class=type(e).__name__,
                )
                return outcome

            with tempfile.NamedTemporaryFile(delete=False, suffix=f"_{file.name}") as tmp:
                tmp.write(file_bytes)
                tmp_path = tmp.name

            # 5. Detect type, convert if needed, load (extract).
            try:
                file_type = self.file_processor.detect_file_type(file.name, file_bytes)
                if not self.file_processor.is_supported(file_type):
                    tmp_path = self.file_processor.convert_to_pdf(tmp_path, file_type)
                    file_type = 'pdf'
            except Exception as e:
                self.logger.error(f"Unsupported / conversion failed for {file.name}: {e}")
                outcome = FileUploadOutcome(
                    filename=file.name,
                    file_id=file_id,
                    status=OutcomeStatus.FAILED,
                    reason_code=ReasonCode.UNSUPPORTED_TYPE,
                    reason_detail=f"Could not load this file type: {e}",
                    file_hash=file_hash,
                    error_class=type(e).__name__,
                )
                return outcome

            _cb("extract", "start", "Extracting text")
            documents = self.file_processor.load_document(tmp_path, file_type)
            _cb("extract", "done", f"{len(documents)} page(s) extracted")

            # Parse-once cache: store the full parsed markdown to a blob so
            # classification, entity extraction, and anonymization reuse this
            # single parse instead of re-invoking Document Intelligence (D5).
            parsed_blob = self._write_parsed_cache(file_hash, documents)

            # 6. Add per-chunk metadata.
            chunk_ids: List[str] = []
            for doc in documents:
                doc_id = str(uuid.uuid4())
                doc.metadata.update({
                    'document_id': doc_id, 'file_hash': file_hash,
                    'original_filename': file.name,
                    'upload_timestamp': _utc_now_iso(),
                    'is_anonymized': 'false',
                })
                chunk_ids.append(doc_id)

            # 7. Chunk + index.
            _cb("chunk", "start", "Chunking & indexing")
            try:
                chunks = self.text_splitter.split_documents(documents)
            except Exception as e:
                self.logger.error(f"Chunking failed for {file.name}: {e}", exc_info=True)
                outcome = FileUploadOutcome(
                    filename=file.name, file_id=file_id, status=OutcomeStatus.FAILED,
                    reason_code=ReasonCode.CHUNKING_FAILED,
                    reason_detail=str(e), file_hash=file_hash,
                    error_class=type(e).__name__,
                )
                return outcome
            for chunk in chunks:
                chunk.metadata['is_anonymized'] = 'false'
            try:
                indexed_ids = self.vector_store.add_documents(chunks)
                self._patch_anonymization_field(indexed_ids, 'false')
            except Exception as e:
                self.logger.error(f"Indexing failed for {file.name}: {e}", exc_info=True)
                outcome = FileUploadOutcome(
                    filename=file.name, file_id=file_id, status=OutcomeStatus.FAILED,
                    reason_code=ReasonCode.INDEXING_FAILED,
                    reason_detail=str(e), file_hash=file_hash,
                    error_class=type(e).__name__,
                )
                return outcome
            _cb("chunk", "done", f"{len(chunks)} chunks indexed")

            # 8. Prepare metadata object.
            file_metadata = FileMetadata(
                file_hash=file_hash,
                original_filename=file.name,
                file_size=len(file_bytes),
                file_type=file_type,
                tags=tags or [],
                blob_name=blob_name,
                chunk_ids=chunk_ids,
                status='indexed',
                upload_timestamp=_utc_now_iso(),
                parsed_blob_name=parsed_blob,
                processing_versions={"chunking": "v2_smart_headers", "embedding": "v1_text-embedding-3-large"},
            )

            # 9. Enrichment (best-effort; each step swallows its own errors
            # so a failure in summary/entities/graph never blocks final save).
            _cb("summary", "start", "Generating summary")
            self._generate_and_save_summary(file_hash, "v1_gpt35_fast", file_metadata)
            summary_text = file_metadata.short_summary or ""
            _cb("summary", "done", summary_text[:100] + ("..." if len(summary_text) > 100 else ""))

            _cb("classify", "start", "Classifying document type")
            self._classify_document_type(file_hash, "v3_contrastive_signals", file_metadata)
            doc_cat = file_metadata.document_category or "Unknown"
            _cb("classify", "done", f"Category: {doc_cat}")

            _cb("entities", "start", "Extracting entities")
            self._extract_and_save_entities(file_hash, "v4_null_sanitized", file_metadata)
            entities = file_metadata.extracted_entities or {}
            client = entities.get("client_name") or entities.get("client") if isinstance(entities, dict) else ""
            entities_preview = f"Client: {client}" if client else "Entities extracted"
            _cb("entities", "done", entities_preview)

            if file_metadata.document_category and self.search_client:
                try:
                    self._patch_chunk_field(indexed_ids, "document_category", file_metadata.document_category)
                except Exception as e:
                    self.logger.warning(f"Failed to patch document_category on chunks: {e}")

            if self.graph_repo:
                try:
                    _cb("graph", "start", "Populating knowledge graph")
                    self._populate_graph(file_hash, "v1_initial", file_metadata)
                    _cb("graph", "done", "Graph updated")
                except Exception as e:
                    self.logger.warning(f"Graph population failed for {file_hash}, continuing: {e}")

            if self.graph_repo:
                try:
                    self._extract_dynamic_graph(file_hash, "v1", file_metadata)
                except Exception as e:
                    self.logger.warning(f"Dynamic graph extraction failed for {file_hash}, continuing: {e}")

            # 10. Finalize: write real row, delete claim. After this the
            # claim is owned by the real row's lifecycle.
            try:
                self.metadata_repo.finalize_hash(file_hash, file_metadata.to_dict())
                claimed = False  # ownership transferred; do not release in finally.
            except Exception as e:
                self.logger.error(f"Metadata save failed for {file.name}: {e}", exc_info=True)
                # Index succeeded but metadata didn't land. This is RETRYABLE:
                # the finally block keeps the blob and rolls back the chunks so
                # a retry re-indexes cleanly.
                outcome = FileUploadOutcome(
                    filename=file.name, file_id=file_id, status=OutcomeStatus.FAILED,
                    reason_code=ReasonCode.METADATA_SAVE_FAILED,
                    reason_detail=str(e), file_hash=file_hash,
                    error_class=type(e).__name__,
                )
                return outcome

            self.logger.info(f"[{idx}/{total_files}] Successfully processed and enriched {file.name}")
            outcome = FileUploadOutcome(
                filename=file.name,
                file_id=file_id,
                status=OutcomeStatus.PROCESSED,
                reason_code=ReasonCode.INDEXED,
                reason_detail=f"Indexed {len(chunks)} chunks.",
                file_hash=file_hash,
                chunks=len(chunks),
            )
            return outcome

        except Exception as e:
            self.logger.error(f"Error processing {file.name}: {e}", exc_info=True)
            code = classify_exception(e)
            outcome = FileUploadOutcome(
                filename=file.name,
                file_id=file_id,
                status=OutcomeStatus.FAILED,
                reason_code=code,
                reason_detail=str(e),
                file_hash=file_hash,
                error_class=type(e).__name__,
            )
            return outcome

        finally:
            # 1. Temp file always cleaned.
            if tmp_path and os.path.exists(tmp_path):
                try:
                    os.remove(tmp_path)
                except OSError:
                    pass

            # 2. Failure cleanup, centralized + keyed on retryability. Only
            #    runs once we hold a hash and the outcome is a real FAILED
            #    (skips/success do their own bookkeeping). The single rule:
            #      retryable + blob stored  → KEEP blob (retry needs it),
            #                                  delete chunks, release claim.
            #      otherwise                → delete blob + chunks, release claim.
            if (outcome is not None
                    and outcome.status == OutcomeStatus.FAILED
                    and file_hash):
                keep_blob = outcome.is_retryable and blob_uploaded
                try:
                    self._cleanup_failed_ingest(
                        file_hash,
                        blob_name if blob_uploaded else None,
                        indexed_ids,
                        delete_blob=not keep_blob,
                    )
                    claimed = False  # _cleanup_failed_ingest released the claim.
                except Exception as e:
                    self.logger.warning(
                        f"cleanup after failure errored for {file_hash[:16]}: {e}"
                    )

            # 3. Backstop claim release (idempotent) for any path that still
            #    owns the claim (e.g. an unexpected error before cleanup).
            if claimed and file_hash:
                try:
                    self.metadata_repo.release_hash(file_hash)
                except Exception as e:
                    self.logger.warning(f"release_hash failed for {file_hash[:16]}: {e}")

            # 4. In-process lock always released.
            if lock is not None and file_hash:
                _release_hash_lock(file_hash, lock)

    def retry_from_blob(
        self,
        file_hash: str,
        filename: str,
        tags: Optional[List[str]] = None,
        file_id: Optional[str] = None,
    ) -> FileUploadOutcome:
        """Retry ingestion using an existing blob (no client re-upload).

        Used by /api/ingestion/files/{file_id}/retry. Looks up the blob by
        either explicit name or "<hash>_<filename>", downloads, wraps in an
        UploadFileAdapter-compatible shim, and re-runs the normal pipeline.

        Returns a FileUploadOutcome the caller can record / serialize.
        """
        from io import BytesIO

        class _BlobShim:
            __slots__ = ("name", "_data")

            def __init__(self, name: str, data: bytes):
                self.name = name
                self._data = data

            def getvalue(self) -> bytes:
                return self._data

            def seek(self, _pos: int) -> None:
                return None

        blob_name = f"{file_hash}_{filename}"
        try:
            data = self.blob_repo.download(blob_name)
        except Exception as e:
            return FileUploadOutcome(
                filename=filename,
                file_id=file_id or str(uuid.uuid4()),
                status=OutcomeStatus.FAILED,
                reason_code=ReasonCode.BLOB_UPLOAD_FAILED,
                reason_detail=f"Could not fetch original blob for retry: {e}",
                file_hash=file_hash,
                error_class=type(e).__name__,
            )
        if not data:
            return FileUploadOutcome(
                filename=filename,
                file_id=file_id or str(uuid.uuid4()),
                status=OutcomeStatus.FAILED,
                reason_code=ReasonCode.BLOB_UPLOAD_FAILED,
                reason_detail="Original blob is missing or empty; cannot retry.",
                file_hash=file_hash,
            )
        shim = _BlobShim(filename, data)
        return self._process_single_file(
            shim, tags or [], 1, 1,
            progress_callback=None, step_callback=None, file_id=file_id,
        )

    def _cleanup_failed_ingest(
        self,
        file_hash: str,
        blob_name: Optional[str],
        indexed_ids: Optional[List[str]],
        delete_blob: bool = True,
    ) -> None:
        """Best-effort rollback of side-effects when ingestion fails.

        Order: chunks (most expensive to leave) -> blob -> claim row.
        Each step is independently wrapped so one failure does not block
        the others. Never raises.

        Args:
            delete_blob: when False, the stored blob is PRESERVED so a
                server-side retry-from-blob can re-run the pipeline without a
                client re-upload. Chunks are still deleted (retry re-indexes
                fresh, avoiding duplicate chunks) and the claim is still
                released (so retry can re-claim the hash). Set False only for
                retryable failures whose blob already landed.
        """
        # 1. Delete chunks from the search index (always — retry re-indexes
        #    from scratch, so leftover chunks would duplicate).
        if self.search_client:
            try:
                self._delete_chunks_from_index(file_hash)
            except Exception as e:
                self.logger.warning(
                    f"cleanup: chunk deletion failed for {file_hash[:16]}: {e}"
                )
        elif indexed_ids:
            for cid in indexed_ids:
                try:
                    self.vector_store.delete([cid])
                except Exception:
                    pass

        # 2. Delete blob — unless we are intentionally keeping it for retry.
        if delete_blob and blob_name:
            try:
                self.blob_repo.delete(blob_name)
            except Exception as e:
                self.logger.warning(
                    f"cleanup: blob deletion failed for {blob_name}: {e}"
                )

        # 3. Release claim row (always — retry must be able to re-claim).
        try:
            self.metadata_repo.release_hash(file_hash)
        except Exception as e:
            self.logger.warning(
                f"cleanup: release_hash failed for {file_hash[:16]}: {e}"
            )

    def _quick_extract_client_name(self, documents: list) -> Optional[str]:
        """Single fast LLM call on first 2000 chars to get client name for anonymization."""
        try:
            text = " ".join([d.page_content for d in documents])[:2000]
            fast_llm = self.llm_provider.get_llm("fast")
            prompt = (
                "Extract ONLY the client/company name (not the service provider). "
                "Return just the name, nothing else. If none found, return 'UNKNOWN'.\n\n" + text
            )
            result = fast_llm.invoke(prompt).content.strip().strip('"\'')
            return result if result and result != "UNKNOWN" else None
        except Exception as e:
            self.logger.warning(f"Quick client name extraction failed: {e}")
            return None

    def _retrieve_chunks_for_file(self, file_hash: str, filename: str, min_chunks: int = 3) -> list:
        """Retrieve chunks for a specific file using multiple search strategies.

        Tries progressively broader searches to find chunks belonging to the file.
        Falls back to reading from blob storage if the vector store yields nothing.
        Always filters to original (non-anonymized) chunks to prevent placeholder leakage.
        """
        seen_ids = set()
        retrieved = []

        queries = [
            filename,
            f"scope deliverables services overview {filename}",
            "document content overview summary scope deliverables services client",
        ]

        for query in queries:
            try:
                all_chunks = self.vector_store.similarity_search(
                    query=query, k=50, filters="is_anonymized eq 'false'",
                )
                for c in all_chunks:
                    if c.metadata.get('file_hash') == file_hash:
                        doc_id = c.metadata.get('document_id', id(c))
                        if doc_id not in seen_ids:
                            seen_ids.add(doc_id)
                            retrieved.append(c)
            except Exception as e:
                self.logger.warning(f"Search query failed for '{query[:40]}': {e}")

            if len(retrieved) >= min_chunks:
                break

        # Fallback: read directly from blob storage
        if not retrieved:
            self.logger.info(f"No chunks found via search for {file_hash[:16]}, reading from blob storage.")
            try:
                meta_dict = self.metadata_repo.get_by_hash(file_hash)
                blob_name = meta_dict.get('blob_name', '') if meta_dict else ''
                if blob_name:
                    blob_data = self.blob_repo.download(blob_name)
                    if blob_data:
                        import tempfile, os
                        suffix = os.path.splitext(filename)[1] or '.pdf'
                        with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
                            tmp.write(blob_data)
                            tmp_path = tmp.name
                        try:
                            docs = self.file_processor.load_file(tmp_path)
                            chunks = self.text_splitter.split_documents(docs)
                            retrieved = chunks
                            self.logger.info(f"Read {len(retrieved)} chunks from blob for {file_hash[:16]}")
                        finally:
                            os.remove(tmp_path)
            except Exception as e:
                self.logger.warning(f"Blob fallback failed for {file_hash[:16]}: {e}")

        self.logger.debug(f"Retrieved {len(retrieved)} chunks for {file_hash[:16]}")
        return retrieved

    def _get_text_limit(self, setting_name: str, default: int) -> int:
        """Get configurable text limit from orchestrator settings, with fallback."""
        try:
            orch = self.metadata_repo  # access settings via any service with orchestrator ref
            settings = getattr(self, '_settings', None)
            if settings:
                return getattr(settings, setting_name, default)
        except Exception:
            pass
        return default

    def _generate_and_save_summary(self, file_hash: str, version: str, metadata_obj: FileMetadata):
        self.logger.debug(f"Starting summary generation for {file_hash}")
        try:
            retrieved_chunks = self._retrieve_chunks_for_file(file_hash, metadata_obj.original_filename)
            if not retrieved_chunks:
                self.logger.warning(f"Cannot generate summary: no chunks for {file_hash}.")
                return

            text_for_summary = " ".join([chunk.page_content for chunk in retrieved_chunks])
            fast_llm = self.llm_provider.get_llm("fast")

            short_limit = self._get_text_limit("summary_short_chars", 8000)
            long_limit = self._get_text_limit("summary_long_chars", 16000)

            # Short summary (3 sentences)
            short_prompt = f"Provide a brief, 3-sentence summary of the following document content:\n\n{text_for_summary[:short_limit]}"
            metadata_obj.short_summary = fast_llm.invoke(short_prompt).content

            # Long summary (detailed paragraph)
            long_prompt = (
                "Provide a comprehensive, detailed summary of the following document. "
                "Cover the document type, parties involved, scope of work, key deliverables, "
                "timelines, financial terms, and any notable conditions. "
                "Write 2-3 paragraphs.\n\n"
                f"{text_for_summary[:long_limit]}"
            )
            metadata_obj.long_summary = fast_llm.invoke(long_prompt).content

            metadata_obj.processing_versions["summarization"] = version
            self.logger.info(f"Successfully generated short + long summaries for {file_hash}")
        except Exception as e:
            self.logger.error(f"Failed to generate summary for {file_hash}: {e}", exc_info=True)

    def _parsed_blob_name(self, file_hash: str) -> str:
        """Deterministic blob name for a document's cached parsed markdown."""
        return f"{file_hash}_parsed.md"

    def _write_parsed_cache(self, file_hash: str, documents) -> str:
        """Upload the full parsed markdown to a blob so every downstream pipeline
        reuses one parse (D5). Best-effort: returns "" on failure (callers fall
        back to a live re-parse).
        """
        try:
            markdown = "\n\n".join(d.page_content for d in documents)
            if not markdown.strip():
                return ""
            blob_name = self._parsed_blob_name(file_hash)
            self.blob_repo.upload(markdown.encode("utf-8"), blob_name, "text/markdown")
            self.logger.debug(f"Cached parsed markdown for {file_hash[:8]} ({len(markdown)} chars)")
            return blob_name
        except Exception as e:
            self.logger.warning(f"Failed to cache parsed markdown for {file_hash[:8]}: {e}")
            return ""

    def _load_full_document_text(self, file_hash: str, metadata_obj: FileMetadata) -> str:
        """Return full document markdown, preferring the parse-once cache (D5).

        Order:
          1. Cached parsed-markdown blob ({file_hash}_parsed.md) — no re-parse.
          2. Download original blob + re-parse via the unified loader, then
             populate the cache for next time.
        """
        # 1. Parse-once cache.
        try:
            cache_blob = metadata_obj.parsed_blob_name or self._parsed_blob_name(file_hash)
            cached = self.blob_repo.download(cache_blob)
            if cached:
                return cached.decode("utf-8", errors="replace")
        except Exception as e:
            self.logger.debug(f"Parsed-cache miss for {file_hash[:8]}: {e}")

        # 2. Live re-parse from the original blob, then cache.
        try:
            blob_name = metadata_obj.blob_name
            if not blob_name:
                meta_dict = self.metadata_repo.get_by_hash(file_hash)
                blob_name = (meta_dict or {}).get('blob_name', '')
            if not blob_name:
                return ""
            blob_data = self.blob_repo.download(blob_name)
            if not blob_data:
                return ""
            suffix = os.path.splitext(metadata_obj.original_filename)[1] or f".{metadata_obj.file_type}"
            with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
                tmp.write(blob_data)
                tmp_path = tmp.name
            try:
                docs = self.file_processor.load_document(tmp_path, metadata_obj.file_type)
                # Backfill the cache so future enrichment steps skip the re-parse.
                cached_name = self._write_parsed_cache(file_hash, docs)
                if cached_name and not metadata_obj.parsed_blob_name:
                    metadata_obj.parsed_blob_name = cached_name
                return " ".join([d.page_content for d in docs])
            finally:
                if os.path.exists(tmp_path):
                    os.remove(tmp_path)
        except Exception as e:
            self.logger.warning(f"Blob download for entity extraction failed for {file_hash[:8]}: {e}")
            return ""

    # Markdown pipe table: header row, separator row, 1+ data rows (mirrors chunker._TABLE_RE).
    _MD_TABLE_RE = re.compile(
        r'(\|[^\n]+\|\n\|[-:| ]+\|\n(?:\|[^\n]+\|\n?)+)', re.MULTILINE,
    )

    def _table_aware_window(self, text: str, limit: int) -> str:
        """Build an extraction window that never splits a markdown table.

        Whole tables are kept intact (rate tables, data maps); the remaining
        budget is filled with head + tail prose. If the text fits the limit,
        it is returned unchanged.
        """
        if len(text) <= limit:
            return text

        # Pull tables out, remember their order.
        tables = [m.group(0) for m in self._MD_TABLE_RE.finditer(text)]
        prose = self._MD_TABLE_RE.sub("\n", text)

        # Reserve budget for whole tables first (largest-relevant first, capped).
        kept_tables: list[str] = []
        used = 0
        for tbl in tables:
            if used + len(tbl) > limit:
                # Truncate an over-budget single table by rows, marking the cut.
                if not kept_tables:
                    head_rows = tbl[: max(0, limit - used - 40)]
                    kept_tables.append(head_rows + "\n| ... [rows truncated] |")
                break
            kept_tables.append(tbl)
            used += len(tbl)

        # Fill the rest with head + tail prose.
        prose_budget = max(0, limit - used)
        if len(prose) > prose_budget:
            half = prose_budget // 2
            prose = prose[:half] + "\n\n[...]\n\n" + prose[-half:] if half > 0 else ""

        tables_block = "\n\n".join(kept_tables)
        return (prose + "\n\n" + tables_block).strip() if tables_block else prose

    def _extract_and_save_entities(self, file_hash: str, version: str, metadata_obj: FileMetadata):
        """Extract category-specific entities using a Pydantic schema + structured output.

        Classification must run BEFORE this (sets ``document_category``). The
        category selects the schema; ``with_structured_output`` forces every
        field to be present (missing values become null).
        """
        from ..processing.entity_schemas import CATEGORY_SCHEMAS, OtherEntities, build_extraction_prompt, sanitize_entities

        self.logger.debug(f"Starting entity extraction for {file_hash}")
        try:
            entity_limit = self._get_text_limit("entity_extraction_chars", 20000)

            # Download full document from blob for deterministic coverage.
            # Semantic search misses financial sections in large documents — they use
            # different vocabulary and lose out to other documents at k=50.
            full_text = self._load_full_document_text(file_hash, metadata_obj)

            if full_text:
                # Table-aware windowing: keep whole markdown tables intact (rate
                # tables, data maps) and truncate only prose, so category fields
                # sourced from tables survive (D3).
                text_for_extraction = self._table_aware_window(full_text, entity_limit)
            else:
                # Blob download failed — fall back to semantic search.
                retrieved_chunks = self._retrieve_chunks_for_file(file_hash, metadata_obj.original_filename)
                if not retrieved_chunks:
                    self.logger.warning(f"Cannot extract entities: no text available for {file_hash}.")
                    return
                text_for_extraction = " ".join([c.page_content for c in retrieved_chunks])[:entity_limit]

            # Select the schema for this document's category (set by classification).
            category = metadata_obj.document_category or "Other"
            schema_cls = CATEGORY_SCHEMAS.get(category, OtherEntities)

            prompt = build_extraction_prompt(
                category, metadata_obj.original_filename, text_for_extraction, char_limit=entity_limit,
            )

            smart_llm = self.llm_provider.get_llm("smart")
            structured_llm = smart_llm.with_structured_output(schema_cls)
            result = structured_llm.invoke(prompt)

            # model_dump() yields native lists/dicts; nested models (ActionItem) flatten too.
            entities = result.model_dump()
            entities = sanitize_entities(entities)

            metadata_obj.extracted_entities = entities

            # Promote client to top-level metadata field (key varies by schema).
            extracted_client = entities.get("client_name") or entities.get("client")
            if extracted_client:
                metadata_obj.client_name = extracted_client

            metadata_obj.processing_versions["entity_extraction"] = version
            self.logger.info(f"Successfully extracted entities for {file_hash} (category={category})")
        except Exception as e:
            self.logger.error(f"Failed to extract entities for {file_hash}: {e}", exc_info=True)

    def _classify_document_type(self, file_hash: str, version: str, metadata_obj: FileMetadata):
        """Classify the document into a semantic category using full document text and gpt-4."""
        from ..processing.entity_schemas import build_classification_prompt, CATEGORY_BLURBS

        self.logger.debug(f"Starting document classification for {file_hash}")
        try:
            full_text = self._load_full_document_text(file_hash, metadata_obj)
            if not full_text:
                retrieved_chunks = self._retrieve_chunks_for_file(file_hash, metadata_obj.original_filename)
                if not retrieved_chunks:
                    self.logger.warning(f"Cannot classify document: no text for {file_hash}.")
                    return
                full_text = " ".join([chunk.page_content for chunk in retrieved_chunks])

            classify_prompt = build_classification_prompt(
                full_text, char_limit=8000,
                file_type=metadata_obj.file_type,
                filename=metadata_obj.original_filename,
            )

            smart_llm = self.llm_provider.get_llm("smart")
            response = smart_llm.invoke(classify_prompt).content.strip()

            valid_categories = set(CATEGORY_BLURBS.keys())
            category = response.split("(")[0].strip().strip('"').strip("'")
            if category not in valid_categories:
                for vc in valid_categories:
                    if category.upper().startswith(vc.upper()):
                        category = vc
                        break
                else:
                    category = "Other"

            metadata_obj.document_category = category
            metadata_obj.processing_versions["classification"] = version
            self.logger.info(f"Classified {file_hash} as '{category}'")
        except Exception as e:
            self.logger.error(f"Failed to classify document {file_hash}: {e}", exc_info=True)

    def _populate_graph(self, file_hash: str, version: str, metadata_obj: FileMetadata):
        """Create graph vertices and edges from extracted entities.

        Raises on failure so callers can decide how to handle it.
        During normal ingest the caller wraps this in try/except to
        keep graph population best-effort.
        """
        if not self.graph_repo:
            return

        self.logger.debug(f"Starting graph population for {file_hash}")
        entities = metadata_obj.extracted_entities or {}

        # Document vertex (pk = "Document")
        self.graph_repo.upsert_node("Document", file_hash, {
            "filename": metadata_obj.original_filename,
            "file_type": metadata_obj.file_type,
            "short_summary": (metadata_obj.short_summary or "")[:500],
        })

        # Client vertex + edge
        client_name = entities.get("client_name")
        if client_name:
            client_id = f"client_{client_name.lower().replace(' ', '_')}"
            self.graph_repo.upsert_node("Client", client_id, {"name": client_name})
            self.graph_repo.upsert_edge(client_id, file_hash, "HAS_DOCUMENT",
                                        from_pk="Client", to_pk="Document")

        # Project vertex + edges
        project_name = entities.get("project_name")
        if project_name:
            project_id = f"project_{project_name.lower().replace(' ', '_')}"
            self.graph_repo.upsert_node("Project", project_id, {"name": project_name})
            self.graph_repo.upsert_edge(file_hash, project_id, "DESCRIBES_PROJECT",
                                        from_pk="Document", to_pk="Project")
            if client_name:
                client_id = f"client_{client_name.lower().replace(' ', '_')}"
                self.graph_repo.upsert_edge(client_id, project_id, "HAS_PROJECT",
                                            from_pk="Client", to_pk="Project")

        # Technology vertices + edges
        technologies = entities.get("technologies") or []
        if isinstance(technologies, str):
            technologies = [t.strip() for t in technologies.split(",") if t.strip()]
        for tech in technologies:
            tech_id = f"tech_{tech.lower().replace(' ', '_')}"
            self.graph_repo.upsert_node("Technology", tech_id, {"name": tech})
            self.graph_repo.upsert_edge(file_hash, tech_id, "USES_TECHNOLOGY",
                                        from_pk="Document", to_pk="Technology")

        metadata_obj.processing_versions["graph_population"] = version
        self.logger.info(f"Successfully populated graph for {file_hash}")

    def _extract_dynamic_graph(self, file_hash: str, version: str, metadata_obj: FileMetadata):
        """
        Run LLM-based dynamic entity/relationship extraction on document chunks
        and push results into the Gremlin graph.

        Designed to run AFTER _populate_graph() so the Document vertex already exists.
        Gated by self.graph_repo — skips silently if graph is not configured.

        Args:
            file_hash: Document hash (used as Document vertex ID).
            version: Version string to stamp in processing_versions (e.g., "v1").
            metadata_obj: FileMetadata instance (version stamp is written here).
        """
        if not self.graph_repo:
            self.logger.warning("Graph repo not configured; skipping dynamic graph extraction")
            return

        try:
            from ..processing.graph_extractor import DynamicGraphExtractor

            chunks = self._retrieve_chunks_for_file(file_hash, metadata_obj.original_filename)
            if not chunks:
                self.logger.warning(f"No chunks found for {file_hash[:8]}, skipping dynamic graph")
                return

            extractor = DynamicGraphExtractor(
                llm=self.llm_provider.get_llm("fast"),
                graph_repo=self.graph_repo,
            )
            stats = extractor.extract_and_upsert(chunks, file_hash)

            metadata_obj.processing_versions["dynamic_graph_extraction"] = version
            self.logger.info(f"Dynamic graph extraction complete: {stats}")

        except Exception as e:
            self.logger.error(f"Dynamic graph extraction failed for {file_hash[:8]}: {e}")
            # Do not raise — enrichment methods must not break the ingestion pipeline

    def _delete_chunks_from_index(self, file_hash: str) -> int:
        """
        Delete all Azure AI Search documents belonging to a file_hash.

        Scans the index (auto-paginated), parses the JSON metadata field of each
        document, collects IDs where file_hash matches, then deletes in batches.

        Args:
            file_hash: The document hash to purge from the index.

        Returns:
            Number of chunks deleted.

        Raises:
            RuntimeError if search_client is not configured.
        """
        if not self.search_client:
            raise RuntimeError(
                "search_client not configured — cannot delete chunks from index. "
                "Pass search_client= when constructing IngestService."
            )

        try:
            ids_to_delete = []
            # Iterate all documents; SearchItemPaged auto-paginates
            for result in self.search_client.search(
                search_text="*",
                select=["id", "metadata"],
            ):
                raw_meta = result.get("metadata") or "{}"
                try:
                    meta = json.loads(raw_meta) if isinstance(raw_meta, str) else raw_meta
                except Exception:
                    meta = {}
                if meta.get("file_hash") == file_hash:
                    ids_to_delete.append(result["id"])

            if not ids_to_delete:
                self.logger.info(f"No index chunks found for {file_hash[:8]}")
                return 0

            # Delete in batches of 1000 (Azure Search limit per request)
            batch_size = 1000
            deleted = 0
            for i in range(0, len(ids_to_delete), batch_size):
                batch = [{"id": id_} for id_ in ids_to_delete[i : i + batch_size]]
                self.search_client.delete_documents(documents=batch)
                deleted += len(batch)

            self.logger.info(f"Deleted {deleted} index chunks for {file_hash[:8]}")
            return deleted

        except Exception as e:
            self.logger.error(f"Failed to delete index chunks for {file_hash[:8]}: {e}")
            raise

    def _rechunk_and_reindex(self, file_hash: str, version: str, metadata_obj: FileMetadata):
        """
        Re-chunk a document with the SmartChunker and re-index it in Azure AI Search.

        Pipeline:
          1. Download original file from blob storage
          2. Delete existing chunks from the vector index
          3. Load and re-chunk with SmartChunker
          4. Index new chunks
          5. Stamp processing_versions["chunking"] = version

        Args:
            file_hash: Document hash.
            version: Version string to stamp (e.g., "v2_smart_headers").
            metadata_obj: FileMetadata instance — chunk_ids and processing_versions are updated in place.
        """
        from ..processing.chunker import SmartChunker

        tmp_path = None
        try:
            # 1. Fetch blob
            meta_dict = self.metadata_repo.get_by_hash(file_hash)
            blob_name = (meta_dict or {}).get("blob_name", "")
            if not blob_name:
                raise ValueError(f"No blob_name in metadata for {file_hash[:8]}")

            blob_data = self.blob_repo.download(blob_name)
            if not blob_data:
                raise ValueError(f"Could not download blob '{blob_name}' for {file_hash[:8]}")

            # 2. Delete old chunks from the vector index (best-effort)
            try:
                deleted = self._delete_chunks_from_index(file_hash)
                self.logger.info(f"Removed {deleted} old chunks for {file_hash[:8]}")
            except Exception as e:
                self.logger.warning(f"Could not delete old chunks (continuing anyway): {e}")

            # 3. Write blob to temp file and load
            filename = metadata_obj.original_filename
            file_type = metadata_obj.file_type
            suffix = os.path.splitext(filename)[1] or f".{file_type}"
            with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
                tmp.write(blob_data)
                tmp_path = tmp.name

            documents = self.file_processor.load_document(tmp_path, file_type)

            # Refresh the parse-once cache with the latest parse so downstream
            # enrichment (classify/extract/anon) reuses the new markdown.
            cached_name = self._write_parsed_cache(file_hash, documents)
            if cached_name:
                metadata_obj.parsed_blob_name = cached_name

            # 4. Annotate each loaded document with file-level metadata
            new_chunk_ids = []
            for doc in documents:
                doc_id = str(uuid.uuid4())
                doc.metadata.update({
                    "document_id": doc_id,
                    "file_hash": file_hash,
                    "original_filename": filename,
                    "upload_timestamp": metadata_obj.upload_timestamp,
                    "is_anonymized": "false",
                })
                new_chunk_ids.append(doc_id)

            # 5. Chunk with SmartChunker (or fall back to text_splitter)
            chunk_size = getattr(self.text_splitter, "chunk_size", 1000)
            chunk_overlap = getattr(self.text_splitter, "chunk_overlap", 150)
            chunker = SmartChunker(chunk_size=chunk_size, chunk_overlap=chunk_overlap)
            chunks = chunker.split_documents(documents)
            for chunk in chunks:
                chunk.metadata["is_anonymized"] = "false"

            # 6. Re-index and patch top-level is_anonymized field
            indexed_ids = self.vector_store.add_documents(chunks)
            self._patch_anonymization_field(indexed_ids, "false")

            # 7. Update metadata in place
            metadata_obj.chunk_ids = new_chunk_ids
            metadata_obj.processing_versions["chunking"] = version

            self.logger.info(
                f"Re-chunked {file_hash[:8]}: {len(chunks)} chunks with SmartChunker ({version})"
            )

        except Exception as e:
            self.logger.error(f"Re-chunking failed for {file_hash[:8]}: {e}", exc_info=True)
            raise  # caller decides how to handle

        finally:
            if tmp_path and os.path.exists(tmp_path):
                os.remove(tmp_path)

    def process_single_duplicate(
        self,
        file,
        file_hash: str,
        action: str,
        new_tags: List[str] = None
    ) -> Dict:
        # ... (method logic)
        return {'status': 'error', 'message': 'Invalid action'}
