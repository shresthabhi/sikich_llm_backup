"""Health-check endpoint."""

from fastapi import APIRouter

from api.config import API_VERSION
from api.schemas.responses import APIResponse

router = APIRouter(tags=["health"])


@router.get("/api/health", response_model=APIResponse)
def health():
    return APIResponse.ok({"status": "ok", "version": API_VERSION})
