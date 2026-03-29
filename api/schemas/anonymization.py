"""Pydantic schemas for anonymization endpoints."""

from typing import Any, Dict, List, Optional
from pydantic import BaseModel


# ── Redact Names ──────────────────────────────────────────

class AddRedactNameRequest(BaseModel):
    name: str
    status: str = "pending"  # "pending" or "approved"
    source_type: str = "manual"
    entity_label: str = "ORG"


class ApproveNamesRequest(BaseModel):
    names: List[str]


class RedactNameResponse(BaseModel):
    name: str
    status: str
    source_type: str
    entity_label: str = "ORG"
    source_file_hashes: List[str] = []
    added_timestamp: str = ""
    approved_timestamp: str = ""


# ── Do Not Redact Names ──────────────────────────────────

class AddDnrNameRequest(BaseModel):
    name: str
    reason: str = ""


class DnrNameResponse(BaseModel):
    name: str
    reason: str = ""
    added_timestamp: str = ""


# ── Extraction ────────────────────────────────────────────

class ExtractCandidatesRequest(BaseModel):
    file_hashes: List[str]
    force: bool = False  # When True, include names already in approved list


class CandidateInfo(BaseModel):
    name: str
    source_type: str
    entity_label: str = "ORG"
    confidence: float = 1.0
    source_file_hashes: List[str] = []


class ExtractCandidatesResponse(BaseModel):
    candidates: List[CandidateInfo] = []
    total_candidates: int = 0
    per_file: List[Dict[str, Any]] = []


# ── Run Anonymization ────────────────────────────────────

class RunAnonymizationRequest(BaseModel):
    file_hashes: Optional[List[str]] = None  # None = all un-anonymized
    version: Optional[str] = None  # User-specified version label; auto-generated if empty


class RunAnonymizationResponse(BaseModel):
    version: str
    files_processed: int
    files_skipped: int
    files_failed: int
    details: List[Dict[str, Any]] = []


# ── Status ────────────────────────────────────────────────

class AnonymizationStatusResponse(BaseModel):
    pending_count: int = 0
    approved_count: int = 0
    dnr_count: int = 0
    current_version: str = ""


# ── Cleanup ───────────────────────────────────────────────

class CleanupResponse(BaseModel):
    chunks_deleted: int = 0
    blobs_deleted: int = 0
    files_cleaned: int = 0
    old_table_cleared: bool = False
    redact_table_cleared: bool = False
    dnr_table_cleared: bool = False
