"""Ingestion history + retry endpoints.

Powers the /ingestion page in the SPA. Read-side queries the
IngestJobsRepository (Azure Table). Write-side is restricted to retry
operations that re-enter the standard ingest pipeline from blob storage.

All endpoints under /api/ingestion. APIResponse-wrapped.
"""

from __future__ import annotations

import csv
import io
from typing import List, Optional

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import StreamingResponse

from api.dependencies import get_orchestrator
from api.schemas.responses import APIResponse

router = APIRouter(prefix="/ingestion", tags=["ingestion"])


def _jobs_repo():
    orch = get_orchestrator()
    repo = getattr(orch, "ingest_jobs", None)
    if repo is None:
        raise HTTPException(
            status_code=503,
            detail="Ingestion history is not configured (missing storage connection)",
        )
    return repo, orch


@router.get("/summary", response_model=APIResponse)
def ingestion_summary():
    repo, _ = _jobs_repo()
    return APIResponse.ok(repo.aggregate_counts())


@router.get("/jobs", response_model=APIResponse)
def list_jobs(
    status: Optional[str] = Query(
        None, description="running | completed | cancelled"
    ),
    limit: int = Query(50, ge=1, le=200),
):
    repo, _ = _jobs_repo()
    jobs = repo.list_jobs(status=status, limit=limit)
    return APIResponse.ok(jobs)


@router.get("/jobs/{job_id}", response_model=APIResponse)
def get_job(job_id: str):
    repo, _ = _jobs_repo()
    job = repo.get_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    return APIResponse.ok(job)


@router.get("/jobs/{job_id}/files", response_model=APIResponse)
def list_job_files(
    job_id: str,
    status: Optional[str] = Query(
        None, description="processed | skipped | failed"
    ),
):
    repo, _ = _jobs_repo()
    return APIResponse.ok(repo.get_job_files(job_id, status_filter=status))


@router.get("/jobs/{job_id}/csv")
def export_job_csv(job_id: str):
    repo, _ = _jobs_repo()
    files = repo.get_job_files(job_id)

    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow([
        "filename", "file_id", "file_hash", "status", "reason_code",
        "reason_label", "chunks", "reason_detail", "error_class", "recorded_at",
    ])
    for f in files:
        writer.writerow([
            f.get("filename", ""),
            f.get("file_id", ""),
            f.get("file_hash") or "",
            f.get("status", ""),
            f.get("reason_code", ""),
            f.get("reason_label", ""),
            f.get("chunks", 0),
            (f.get("reason_detail") or "").replace("\n", " ").replace("\r", " "),
            f.get("error_class") or "",
            f.get("recorded_at", ""),
        ])

    buf.seek(0)
    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="text/csv",
        headers={
            "Content-Disposition": f'attachment; filename="ingestion_{job_id}.csv"'
        },
    )


@router.post("/jobs/{job_id}/files/{file_id}/retry", response_model=APIResponse)
def retry_file(job_id: str, file_id: str):
    """Re-run ingestion for one file using its existing blob.

    Only meaningful when the file failed AFTER the blob was uploaded
    (chunking / indexing / metadata-save). For earlier failures the user
    must re-upload from the client.
    """
    repo, orch = _jobs_repo()
    record = repo.get_file_record(job_id, file_id)
    if not record:
        raise HTTPException(status_code=404, detail="File record not found")
    if record["status"] == "processed":
        raise HTTPException(status_code=400, detail="File is already processed")
    if not record.get("file_hash"):
        raise HTTPException(
            status_code=400,
            detail=(
                "Cannot retry: no file_hash recorded. Re-upload the file "
                "from the dropzone."
            ),
        )
    if not record.get("is_retryable", False):
        raise HTTPException(
            status_code=400,
            detail=(
                "This file can't be retried — it failed before it was saved "
                "(empty, unsupported type, or upload error). Re-upload it "
                "from the dropzone instead."
            ),
        )

    outcome = orch.ingest_service.retry_from_blob(
        file_hash=record["file_hash"],
        filename=record["filename"],
        tags=[],
        file_id=file_id,
    )
    try:
        repo.record_file_outcome(job_id, outcome.as_dict())
    except Exception:
        pass
    return APIResponse.ok(outcome.as_dict())


@router.post("/jobs/{job_id}/retry", response_model=APIResponse)
def retry_job_failed(job_id: str):
    """Retry every failed file in a job sequentially.

    Skips files with no recorded file_hash (those need a fresh upload).
    """
    repo, orch = _jobs_repo()
    files = repo.get_job_files(job_id, status_filter="failed")
    results: List[dict] = []
    for record in files:
        if not record.get("file_hash"):
            results.append({
                "file_id": record["file_id"],
                "filename": record["filename"],
                "skipped": True,
                "reason": "no_file_hash",
            })
            continue
        if not record.get("is_retryable", False):
            results.append({
                "file_id": record["file_id"],
                "filename": record["filename"],
                "skipped": True,
                "reason": "not_retryable",
            })
            continue
        outcome = orch.ingest_service.retry_from_blob(
            file_hash=record["file_hash"],
            filename=record["filename"],
            tags=[],
            file_id=record["file_id"],
        )
        try:
            repo.record_file_outcome(job_id, outcome.as_dict())
        except Exception:
            pass
        results.append(outcome.as_dict())
    return APIResponse.ok({"retried": len(results), "results": results})
