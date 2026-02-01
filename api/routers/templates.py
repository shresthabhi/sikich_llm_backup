"""Template listing endpoint."""

from fastapi import APIRouter

from api.dependencies import get_orchestrator
from api.schemas.responses import APIResponse

router = APIRouter(prefix="/api/templates", tags=["templates"])


@router.get("", response_model=APIResponse)
def list_templates():
    """Return available document generation templates.

    If the template subsystem was not initialised (no schema files found),
    returns an empty list rather than an error.
    """
    orch = get_orchestrator()
    result = orch.document_service.list_templates()
    if result is None:
        return APIResponse.ok({"templates": [], "count": 0})
    return APIResponse.ok(result)
