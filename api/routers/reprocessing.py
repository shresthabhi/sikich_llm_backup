"""API endpoint for submitting reprocessing jobs."""

from typing import List, Optional

from fastapi import APIRouter
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from api.dependencies import get_orchestrator
from api.schemas.responses import APIResponse

router = APIRouter(prefix="/reprocess", tags=["reprocessing"])


class ReprocessingRequest(BaseModel):
    process_name: str = Field(..., description="The name of the process to run, e.g., 'summarization'.")
    target_version: str = Field(..., description="The new version to apply, e.g., 'v1'.")
    file_hashes: Optional[List[str]] = Field(None, description="Optional list of file hashes to target. If omitted, all applicable files will be processed.")


@router.post("", response_model=APIResponse)
def submit_reprocessing_job(body: ReprocessingRequest):
    """
    Submit a job to reprocess documents with new or updated logic.

    This endpoint queues documents for background processing.
    """
    orch = get_orchestrator()
    if not hasattr(orch, "reprocessing_service"):
        return JSONResponse(
            status_code=501,
            content=APIResponse.fail("Reprocessing service not available.").model_dump(),
        )

    result = orch.reprocessing_service.submit_reprocessing_job(
        process_name=body.process_name,
        target_version=body.target_version,
        file_hashes=body.file_hashes,
    )
    return APIResponse.ok(result)
