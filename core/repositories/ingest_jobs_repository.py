"""Persistent log of upload jobs + per-file outcomes.

Backs the /ingestion page (queryable history, retry, CSV export). All
writes are best-effort: a failure here never breaks the live upload.

Tables (auto-created on first use):

  ingest_jobs
    PartitionKey = "job"
    RowKey       = "<isots>_<short-uuid>"
    columns: job_id, created_at, completed_at, status,
             total, processed, skipped, failed,
             tags (JSON list), files (JSON list of {file_id,filename,size})

  ingest_files
    PartitionKey = <job_id>
    RowKey       = <file_id>
    columns: filename, file_hash, status, reason_code, reason_label,
             reason_detail, chunks, error_class, duplicate_of (JSON),
             recorded_at

ISO 8601 micros throughout: e.g. "2026-06-08T11:31:08.123456".
"""

from __future__ import annotations

import json
import os
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from azure.data.tables import TableServiceClient
from azure.core.exceptions import ResourceNotFoundError


JOBS_TABLE_DEFAULT = "ingestjobs"
FILES_TABLE_DEFAULT = "ingestfiles"
JOB_PARTITION = "job"


def _now_iso() -> str:
    return datetime.now(timezone.utc).replace(tzinfo=None).isoformat()


def _short_uuid() -> str:
    return uuid.uuid4().hex[:8]


def _safe_json(value: Any) -> str:
    try:
        return json.dumps(value, default=str)
    except Exception:
        return "null"


def _safe_load(value: Any, default):
    if value is None:
        return default
    if isinstance(value, (list, dict)):
        return value
    if isinstance(value, str):
        try:
            return json.loads(value)
        except Exception:
            return default
    return default


class IngestJobsRepository:
    """Azure Table-backed repository for upload jobs + per-file outcomes."""

    def __init__(
        self,
        connection_string: Optional[str] = None,
        jobs_table_name: Optional[str] = None,
        files_table_name: Optional[str] = None,
    ):
        self.connection_string = (
            connection_string or os.getenv("AZURE_STORAGE_CONNECTION_STRING")
        )
        if not self.connection_string:
            raise ValueError("Azure Storage connection string not provided")
        self.jobs_table_name = jobs_table_name or os.getenv(
            "AZURE_INGEST_JOBS_TABLE", JOBS_TABLE_DEFAULT
        )
        self.files_table_name = files_table_name or os.getenv(
            "AZURE_INGEST_FILES_TABLE", FILES_TABLE_DEFAULT
        )

        self._svc = TableServiceClient.from_connection_string(self.connection_string)
        self._ensure_tables()
        self.jobs_client = self._svc.get_table_client(self.jobs_table_name)
        self.files_client = self._svc.get_table_client(self.files_table_name)

    def _ensure_tables(self) -> None:
        for name in (self.jobs_table_name, self.files_table_name):
            try:
                self._svc.create_table(name)
            except Exception:
                pass

    # ------------------------------------------------------------------
    # Write path
    # ------------------------------------------------------------------

    def create_job(
        self,
        files: List[Dict[str, Any]],
        tags: Optional[List[str]] = None,
    ) -> str:
        created_at = _now_iso()
        job_id = f"{created_at}_{_short_uuid()}"
        entity = {
            "PartitionKey": JOB_PARTITION,
            "RowKey": job_id,
            "job_id": job_id,
            "created_at": created_at,
            "completed_at": "",
            "status": "running",
            "total": len(files),
            "processed": 0,
            "skipped": 0,
            "failed": 0,
            "tags": _safe_json(tags or []),
            "files": _safe_json(files),
        }
        self.jobs_client.create_entity(entity)
        return job_id

    def record_file_outcome(self, job_id: str, outcome: Dict[str, Any]) -> None:
        file_id = outcome.get("file_id") or uuid.uuid4().hex
        entity = {
            "PartitionKey": job_id,
            "RowKey": file_id,
            "file_id": file_id,
            "filename": outcome.get("filename", ""),
            "file_hash": outcome.get("file_hash") or "",
            "status": outcome.get("status", ""),
            "reason_code": outcome.get("reason_code", ""),
            "reason_label": outcome.get("reason_label", ""),
            "reason_detail": (outcome.get("reason_detail") or "")[:30000],
            "is_retryable": bool(outcome.get("is_retryable", False)),
            "chunks": int(outcome.get("chunks") or 0),
            "error_class": outcome.get("error_class") or "",
            "duplicate_of": _safe_json(outcome.get("duplicate_of")),
            "recorded_at": _now_iso(),
        }
        self.files_client.upsert_entity(entity)

    def complete_job(self, job_id: str, counts: Dict[str, int]) -> None:
        entity = {
            "PartitionKey": JOB_PARTITION,
            "RowKey": job_id,
            "status": "completed",
            "completed_at": _now_iso(),
            "processed": int(counts.get("processed", 0)),
            "skipped": int(counts.get("skipped", 0)),
            "failed": int(counts.get("failed", 0)),
        }
        self.jobs_client.update_entity(entity, mode="merge")

    def cancel_job(self, job_id: str) -> None:
        entity = {
            "PartitionKey": JOB_PARTITION,
            "RowKey": job_id,
            "status": "cancelled",
            "completed_at": _now_iso(),
        }
        try:
            self.jobs_client.update_entity(entity, mode="merge")
        except Exception:
            pass

    # ------------------------------------------------------------------
    # Read path
    # ------------------------------------------------------------------

    def list_jobs(
        self,
        status: Optional[str] = None,
        limit: int = 50,
    ) -> List[Dict[str, Any]]:
        try:
            entities = list(self.jobs_client.query_entities(
                f"PartitionKey eq '{JOB_PARTITION}'"
            ))
        except Exception:
            return []

        jobs = [self._inflate_job(e) for e in entities]
        jobs.sort(key=lambda j: j.get("created_at", ""), reverse=True)
        if status:
            jobs = [j for j in jobs if j.get("status") == status]
        return jobs[:limit]

    def get_job(self, job_id: str) -> Optional[Dict[str, Any]]:
        try:
            entity = self.jobs_client.get_entity(
                partition_key=JOB_PARTITION, row_key=job_id
            )
        except ResourceNotFoundError:
            return None
        except Exception:
            return None
        return self._inflate_job(entity)

    def get_job_files(
        self,
        job_id: str,
        status_filter: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        try:
            entities = list(self.files_client.query_entities(
                f"PartitionKey eq '{job_id}'"
            ))
        except Exception:
            return []
        files = [self._inflate_file(e) for e in entities]
        if status_filter:
            files = [f for f in files if f.get("status") == status_filter]
        files.sort(key=lambda f: f.get("recorded_at", ""))
        return files

    def get_file_record(
        self,
        job_id: str,
        file_id: str,
    ) -> Optional[Dict[str, Any]]:
        try:
            entity = self.files_client.get_entity(
                partition_key=job_id, row_key=file_id
            )
        except ResourceNotFoundError:
            return None
        return self._inflate_file(entity)

    # ------------------------------------------------------------------
    # Summaries
    # ------------------------------------------------------------------

    def aggregate_counts(self) -> Dict[str, int]:
        jobs = self.list_jobs(limit=50)
        return {
            "active": sum(1 for j in jobs if j.get("status") == "running"),
            "recent": sum(1 for j in jobs if j.get("status") == "completed"),
            "failed_files": sum(int(j.get("failed", 0)) for j in jobs),
            "skipped_files": sum(int(j.get("skipped", 0)) for j in jobs),
        }

    # ------------------------------------------------------------------
    # Internal serialisation
    # ------------------------------------------------------------------

    def _inflate_job(self, entity: Dict[str, Any]) -> Dict[str, Any]:
        return {
            "job_id": entity.get("job_id") or entity.get("RowKey", ""),
            "created_at": entity.get("created_at", ""),
            "completed_at": entity.get("completed_at", "") or None,
            "status": entity.get("status", "running"),
            "total": int(entity.get("total", 0) or 0),
            "processed": int(entity.get("processed", 0) or 0),
            "skipped": int(entity.get("skipped", 0) or 0),
            "failed": int(entity.get("failed", 0) or 0),
            "tags": _safe_load(entity.get("tags"), []),
            "files": _safe_load(entity.get("files"), []),
        }

    def _inflate_file(self, entity: Dict[str, Any]) -> Dict[str, Any]:
        return {
            "file_id": entity.get("file_id") or entity.get("RowKey", ""),
            "filename": entity.get("filename", ""),
            "file_hash": entity.get("file_hash") or None,
            "status": entity.get("status", ""),
            "reason_code": entity.get("reason_code", ""),
            "reason_label": entity.get("reason_label", ""),
            "reason_detail": entity.get("reason_detail", "") or "",
            "is_retryable": bool(entity.get("is_retryable", False)),
            "chunks": int(entity.get("chunks", 0) or 0),
            "error_class": entity.get("error_class") or None,
            "duplicate_of": _safe_load(entity.get("duplicate_of"), None),
            "recorded_at": entity.get("recorded_at", ""),
        }


__all__ = ["IngestJobsRepository"]
