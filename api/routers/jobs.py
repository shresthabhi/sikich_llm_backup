"""Job history endpoints — view past and current background operations."""

from typing import Optional

from fastapi import APIRouter, Depends, Query

from api.dependencies import get_orchestrator
from api.schemas.responses import APIResponse

router = APIRouter(prefix="/jobs", tags=["jobs"])


@router.get("")
def list_jobs(
    job_type: Optional[str] = Query(None, description="Filter by type: extraction, anonymization, upload"),
    status: Optional[str] = Query(None, description="Filter by status: running, completed, failed"),
    limit: int = Query(50, ge=1, le=200),
    orch=Depends(get_orchestrator),
):
    """List all jobs, optionally filtered by type and status."""
    svc = getattr(orch, "job_history_service", None)
    if not svc:
        return APIResponse.fail("Job history service not configured")
    jobs = svc.list_jobs(job_type=job_type, status=status, limit=limit)
    return APIResponse.ok({"jobs": jobs, "count": len(jobs)})


@router.get("/running")
def get_running_jobs(orch=Depends(get_orchestrator)):
    """Get all currently running jobs (for header badge)."""
    svc = getattr(orch, "job_history_service", None)
    if not svc:
        return APIResponse.ok({"jobs": [], "count": 0})
    jobs = svc.get_running_jobs()
    return APIResponse.ok({"jobs": jobs, "count": len(jobs)})


@router.get("/{job_type}/{job_id}")
def get_job(job_type: str, job_id: str, orch=Depends(get_orchestrator)):
    """Get a single job's details."""
    svc = getattr(orch, "job_history_service", None)
    if not svc:
        return APIResponse.fail("Job history service not configured")
    job = svc.get_job(job_type, job_id)
    if not job:
        return APIResponse.fail(f"Job not found: {job_type}/{job_id}")
    return APIResponse.ok(job)
