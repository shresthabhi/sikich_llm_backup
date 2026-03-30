"""Persistent job history — tracks long-running operations in Azure Table Storage."""

import json
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from azure.data.tables import TableServiceClient

from .base_service import BaseService


class JobHistoryService(BaseService):
    """CRUD for the jobhistory Azure Table.

    Each job has:
        PartitionKey = job_type (extraction, anonymization, upload)
        RowKey       = job_id   (UUID)
    """

    def __init__(self, table_service_client: TableServiceClient, table_name: str = "jobhistory"):
        super().__init__("job_history")
        self._table_service = table_service_client
        self._table_name = table_name
        self._client = None

    def _get_client(self):
        if self._client is None:
            self._client = self._table_service.create_table_if_not_exists(self._table_name)
        return self._client

    # ------------------------------------------------------------------
    # CREATE
    # ------------------------------------------------------------------

    def create_job(
        self,
        job_type: str,
        description: str,
        total_items: int = 0,
    ) -> str:
        """Create a new job record. Returns job_id."""
        job_id = str(uuid.uuid4())[:8]
        now = datetime.now(timezone.utc).isoformat()

        entity = {
            "PartitionKey": job_type,
            "RowKey": job_id,
            "job_id": job_id,
            "job_type": job_type,
            "status": "running",
            "description": description,
            "started_at": now,
            "updated_at": now,
            "completed_at": "",
            "progress_current": 0,
            "progress_total": total_items,
            "current_item": "",
            "items_processed": 0,
            "items_failed": 0,
            "items_skipped": 0,
            "error_message": "",
            "result_summary": "{}",
        }

        self._get_client().upsert_entity(entity)
        self.logger.info(f"Job created: {job_type}/{job_id} — {description}")
        return job_id

    # ------------------------------------------------------------------
    # UPDATE
    # ------------------------------------------------------------------

    def update_progress(
        self,
        job_type: str,
        job_id: str,
        current: Optional[int] = None,
        current_item: Optional[str] = None,
        items_processed: Optional[int] = None,
        items_failed: Optional[int] = None,
        items_skipped: Optional[int] = None,
    ) -> None:
        """Update progress fields on a running job."""
        table = self._get_client()
        try:
            entity = table.get_entity(job_type, job_id)
        except Exception:
            return

        now = datetime.now(timezone.utc).isoformat()
        entity["updated_at"] = now
        if current is not None:
            entity["progress_current"] = current
        if current_item is not None:
            entity["current_item"] = current_item
        if items_processed is not None:
            entity["items_processed"] = items_processed
        if items_failed is not None:
            entity["items_failed"] = items_failed
        if items_skipped is not None:
            entity["items_skipped"] = items_skipped

        table.upsert_entity(entity)

    def complete_job(
        self,
        job_type: str,
        job_id: str,
        result_summary: Optional[Dict[str, Any]] = None,
    ) -> None:
        """Mark a job as completed."""
        table = self._get_client()
        try:
            entity = table.get_entity(job_type, job_id)
        except Exception:
            return

        now = datetime.now(timezone.utc).isoformat()
        entity["status"] = "completed"
        entity["updated_at"] = now
        entity["completed_at"] = now
        if result_summary:
            entity["result_summary"] = json.dumps(result_summary)

        table.upsert_entity(entity)
        self.logger.info(f"Job completed: {job_type}/{job_id}")

    def fail_job(
        self,
        job_type: str,
        job_id: str,
        error_message: str = "",
    ) -> None:
        """Mark a job as failed."""
        table = self._get_client()
        try:
            entity = table.get_entity(job_type, job_id)
        except Exception:
            return

        now = datetime.now(timezone.utc).isoformat()
        entity["status"] = "failed"
        entity["updated_at"] = now
        entity["completed_at"] = now
        entity["error_message"] = error_message

        table.upsert_entity(entity)
        self.logger.warning(f"Job failed: {job_type}/{job_id} — {error_message}")

    # ------------------------------------------------------------------
    # READ
    # ------------------------------------------------------------------

    def list_jobs(
        self,
        job_type: Optional[str] = None,
        status: Optional[str] = None,
        limit: int = 50,
    ) -> List[Dict[str, Any]]:
        """List jobs, optionally filtered by type and/or status."""
        table = self._get_client()

        filters = []
        if job_type:
            filters.append(f"PartitionKey eq '{job_type}'")
        if status:
            filters.append(f"status eq '{status}'")

        query_filter = " and ".join(filters) if filters else None

        entities = table.query_entities(query_filter) if query_filter else table.list_entities()

        jobs = []
        for e in entities:
            jobs.append(self._entity_to_dict(e))
            if len(jobs) >= limit:
                break

        # Sort by started_at descending (most recent first)
        jobs.sort(key=lambda j: j.get("started_at", ""), reverse=True)
        return jobs

    def get_job(self, job_type: str, job_id: str) -> Optional[Dict[str, Any]]:
        """Get a single job by type + id."""
        table = self._get_client()
        try:
            entity = table.get_entity(job_type, job_id)
            return self._entity_to_dict(entity)
        except Exception:
            return None

    def get_running_jobs(self) -> List[Dict[str, Any]]:
        """Get all currently running jobs."""
        return self.list_jobs(status="running")

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _entity_to_dict(entity: dict) -> Dict[str, Any]:
        """Convert Azure Table entity to a clean dict."""
        result_summary = entity.get("result_summary", "{}")
        if isinstance(result_summary, str):
            try:
                result_summary = json.loads(result_summary)
            except (json.JSONDecodeError, TypeError):
                result_summary = {}

        return {
            "job_id": entity.get("RowKey", ""),
            "job_type": entity.get("PartitionKey", ""),
            "status": entity.get("status", "unknown"),
            "description": entity.get("description", ""),
            "started_at": entity.get("started_at", ""),
            "updated_at": entity.get("updated_at", ""),
            "completed_at": entity.get("completed_at", ""),
            "progress_current": entity.get("progress_current", 0),
            "progress_total": entity.get("progress_total", 0),
            "current_item": entity.get("current_item", ""),
            "items_processed": entity.get("items_processed", 0),
            "items_failed": entity.get("items_failed", 0),
            "items_skipped": entity.get("items_skipped", 0),
            "error_message": entity.get("error_message", ""),
            "result_summary": result_summary,
        }
