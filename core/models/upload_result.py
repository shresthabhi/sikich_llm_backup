"""Reason-code taxonomy + structured upload outcome model.

Used by IngestService to return outcomes, by documents.py SSE handler to
serialize file_done events, and by the frontend (via duplicate types in
frontend/src/types/api.ts).

Naming: this module exposes FileUploadOutcome (internal service result).
The Pydantic response wrapper UploadResult in api/schemas/documents.py is
a DIFFERENT layer — do not conflate.

If you add a new ReasonCode, ALSO:
  1. add it to UploadReasonCode union in frontend/src/types/api.ts
  2. add a color/label entry in frontend/src/components/files/ReasonChip.tsx
"""

from __future__ import annotations

from dataclasses import dataclass, field, asdict
from enum import Enum
from typing import Optional, Dict, Any


class Severity(str, Enum):
    """UI severity tier for a reason. Drives chip colour + banner colour."""

    SUCCESS = "success"
    INFO = "info"          # benign skip (already in library)
    WARN = "warn"          # actionable skip (dup in batch, unsupported)
    ERROR = "error"        # hard failure


class Status(str, Enum):
    """Coarse outcome bucket. Maps 1:1 to UI rendering branch."""

    PROCESSED = "processed"
    SKIPPED = "skipped"
    FAILED = "failed"


class ReasonCode(str, Enum):
    """Stable string codes. Frontend + backend share this taxonomy.

    Codes are intentionally finite. Free-text detail goes in
    FileUploadOutcome.reason_detail; do NOT add a new code for every Azure
    error.
    """

    # Success
    INDEXED = "indexed"

    # Skips
    DUPLICATE_EXISTING = "duplicate_existing"
    DUPLICATE_IN_BATCH = "duplicate_in_batch"

    # Failures
    UNSUPPORTED_TYPE = "unsupported_type"
    EMPTY_FILE = "empty_file"
    BLOB_UPLOAD_FAILED = "blob_upload_failed"
    CHUNKING_FAILED = "chunking_failed"
    INDEXING_FAILED = "indexing_failed"
    METADATA_SAVE_FAILED = "metadata_save_failed"
    INGEST_FAILED_UNKNOWN = "ingest_failed_unknown"


@dataclass(frozen=True)
class ReasonInfo:
    """Static metadata for a ReasonCode. Pure data, no behaviour.

    ``retryable`` is the single source of truth for whether a server-side
    "Retry" (re-run from the stored blob) can possibly succeed:
      - True  → the original bytes reached blob storage AND the failure was
                transient/downstream (chunk/index/metadata/unknown). Retry
                re-runs extract→index→metadata from that blob.
      - False → either no blob was ever written (empty/unsupported/blob-upload
                failure) or the outcome is a success/intentional skip. The UI
                hides the Retry button; re-upload from disk is the only path.
    """

    code: ReasonCode
    status: Status
    severity: Severity
    ui_label: str
    hint: str = ""
    retryable: bool = False

    def as_dict(self) -> Dict[str, Any]:
        return {
            "code": self.code.value,
            "status": self.status.value,
            "severity": self.severity.value,
            "ui_label": self.ui_label,
            "hint": self.hint,
            "retryable": self.retryable,
        }


# Canonical registry. Frontend mirrors this in ReasonChip.tsx.
REASON_REGISTRY: Dict[ReasonCode, ReasonInfo] = {
    ReasonCode.INDEXED: ReasonInfo(
        ReasonCode.INDEXED, Status.PROCESSED, Severity.SUCCESS,
        "Indexed",
        "Document is searchable.",
    ),
    ReasonCode.DUPLICATE_EXISTING: ReasonInfo(
        ReasonCode.DUPLICATE_EXISTING, Status.SKIPPED, Severity.INFO,
        "Already in library",
        "An identical file (same hash) already exists.",
    ),
    ReasonCode.DUPLICATE_IN_BATCH: ReasonInfo(
        ReasonCode.DUPLICATE_IN_BATCH, Status.SKIPPED, Severity.WARN,
        "Duplicate in batch",
        "Same file was uploaded earlier in this batch.",
    ),
    # Not retryable from blob: the bytes themselves are the problem, so
    # re-running the same blob would fail identically. User must fix + re-upload.
    ReasonCode.UNSUPPORTED_TYPE: ReasonInfo(
        ReasonCode.UNSUPPORTED_TYPE, Status.FAILED, Severity.WARN,
        "Unsupported file type",
        "Convert to PDF and re-upload.",
        retryable=False,
    ),
    ReasonCode.EMPTY_FILE: ReasonInfo(
        ReasonCode.EMPTY_FILE, Status.FAILED, Severity.WARN,
        "Empty file",
        "File contains zero bytes. Re-upload a non-empty file.",
        retryable=False,
    ),
    # Blob write itself failed → there is no stored blob to retry from.
    ReasonCode.BLOB_UPLOAD_FAILED: ReasonInfo(
        ReasonCode.BLOB_UPLOAD_FAILED, Status.FAILED, Severity.ERROR,
        "Upload failed",
        "Could not write to storage. Re-upload from your device.",
        retryable=False,
    ),
    # Retryable: the original blob is stored; these failures are downstream
    # of the blob write and are often transient (throttling) or fixed by a
    # code change. Retry re-runs the pipeline from the existing blob.
    ReasonCode.CHUNKING_FAILED: ReasonInfo(
        ReasonCode.CHUNKING_FAILED, Status.FAILED, Severity.ERROR,
        "Chunking failed",
        "Could not split document into chunks. Retry is available.",
        retryable=True,
    ),
    ReasonCode.INDEXING_FAILED: ReasonInfo(
        ReasonCode.INDEXING_FAILED, Status.FAILED, Severity.ERROR,
        "Indexing failed",
        "Could not write chunks to the search index. Retry is available.",
        retryable=True,
    ),
    ReasonCode.METADATA_SAVE_FAILED: ReasonInfo(
        ReasonCode.METADATA_SAVE_FAILED, Status.FAILED, Severity.ERROR,
        "Metadata save failed",
        "Indexed, but the record failed to save. Retry is available.",
        retryable=True,
    ),
    ReasonCode.INGEST_FAILED_UNKNOWN: ReasonInfo(
        ReasonCode.INGEST_FAILED_UNKNOWN, Status.FAILED, Severity.ERROR,
        "Failed",
        "An unexpected error occurred. See details. Retry is available.",
        retryable=True,
    ),
}


def info_for(code: ReasonCode) -> ReasonInfo:
    """Lookup with safe fallback to INGEST_FAILED_UNKNOWN."""
    return REASON_REGISTRY.get(code, REASON_REGISTRY[ReasonCode.INGEST_FAILED_UNKNOWN])


@dataclass
class DuplicateRef:
    """Reference to an existing file that the current upload duplicates."""

    file_hash: str
    filename: str

    def as_dict(self) -> Dict[str, str]:
        return {"file_hash": self.file_hash, "filename": self.filename}


@dataclass
class FileUploadOutcome:
    """Structured result for a single file in an upload batch.

    Returned by IngestService._process_single_file and serialized into the
    SSE file_done event by api/routers/documents.py.
    """

    filename: str
    file_id: str  # client-provided UUID if present, else server-generated
    status: Status
    reason_code: ReasonCode
    reason_detail: str = ""
    file_hash: Optional[str] = None
    chunks: Optional[int] = None
    duplicate_of: Optional[DuplicateRef] = None
    error_class: Optional[str] = None  # exception class name for log correlation
    extras: Dict[str, Any] = field(default_factory=dict)

    @property
    def info(self) -> ReasonInfo:
        return info_for(self.reason_code)

    @property
    def reason_label(self) -> str:
        return self.info.ui_label

    @property
    def is_retryable(self) -> bool:
        """Whether a server-side retry-from-blob can succeed. Single source
        of truth for both blob retention (IngestService) and the Retry button
        (frontend)."""
        return self.info.retryable

    def as_event_payload(self) -> Dict[str, Any]:
        """Shape used by SSE file_done events."""
        info = self.info
        out: Dict[str, Any] = {
            "type": "file_done",
            "name": self.filename,
            "file_id": self.file_id,
            "status": self.status.value,
            "reason_code": self.reason_code.value,
            "reason_label": info.ui_label,
            "reason_detail": self.reason_detail,
            "severity": info.severity.value,
            "hint": info.hint,
            "is_retryable": info.retryable,
            # Legacy fields (backward compat for old SPA bundles during rollout)
            "reason": info.ui_label if self.status == Status.SKIPPED else None,
            "error": self.reason_detail if self.status == Status.FAILED else None,
        }
        if self.file_hash:
            out["file_hash"] = self.file_hash
        if self.chunks is not None:
            out["chunks"] = self.chunks
        if self.duplicate_of:
            out["duplicate_of"] = self.duplicate_of.as_dict()
        if self.error_class:
            out["error_class"] = self.error_class
        if self.extras:
            out.update(self.extras)
        return out

    def as_dict(self) -> Dict[str, Any]:
        """Plain dict for storage / non-SSE API responses."""
        d = asdict(self)
        d["status"] = self.status.value
        d["reason_code"] = self.reason_code.value
        d["reason_label"] = self.reason_label
        d["is_retryable"] = self.is_retryable
        if self.duplicate_of:
            d["duplicate_of"] = self.duplicate_of.as_dict()
        return d


def classify_exception(exc: BaseException) -> ReasonCode:
    """Best-effort mapping of an exception to a ReasonCode.

    Used in IngestService failure paths so we never lose context to a bare
    INGEST_FAILED_UNKNOWN.
    """
    name = type(exc).__name__.lower()
    msg = str(exc).lower()

    if "resourceexists" in name or "conflict" in msg or "409" in msg:
        return ReasonCode.DUPLICATE_IN_BATCH
    if "unsupported" in msg or "convert" in msg:
        return ReasonCode.UNSUPPORTED_TYPE
    if "empty" in msg and ("file" in msg or "bytes" in msg):
        return ReasonCode.EMPTY_FILE
    if "blob" in msg or "container" in msg or "storage" in msg:
        return ReasonCode.BLOB_UPLOAD_FAILED
    if "chunk" in msg or "split" in msg:
        return ReasonCode.CHUNKING_FAILED
    if "search" in msg or "index" in msg or "embedding" in msg:
        return ReasonCode.INDEXING_FAILED
    if "metadata" in msg or "table" in msg:
        return ReasonCode.METADATA_SAVE_FAILED
    return ReasonCode.INGEST_FAILED_UNKNOWN


__all__ = [
    "Severity",
    "Status",
    "ReasonCode",
    "ReasonInfo",
    "REASON_REGISTRY",
    "info_for",
    "DuplicateRef",
    "FileUploadOutcome",
    "classify_exception",
]
