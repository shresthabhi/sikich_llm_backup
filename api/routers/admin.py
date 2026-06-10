"""Admin endpoints - orphan inspection + scrub.

NOTE: Auth is intentionally NOT enforced in this router. Mount it behind
your reverse-proxy auth (e.g. Azure App Service Easy Auth) or wrap
get_orchestrator() with an admin-only dependency before exposing publicly.
"""

from __future__ import annotations

from fastapi import APIRouter, Query

from api.dependencies import get_orchestrator
from api.schemas.responses import APIResponse

router = APIRouter(prefix="/admin", tags=["admin"])


@router.get("/orphans", response_model=APIResponse)
def list_orphans(
    claim_ttl_seconds: int = Query(
        1800, ge=60, le=86400,
        description="Claim rows older than this count as stale.",
    ),
):
    """List stale claim rows + duplicate metadata rows. Read-only."""
    orch = get_orchestrator()
    return APIResponse.ok(orch.file_service.scan_orphans(claim_ttl_seconds=claim_ttl_seconds))


@router.post("/orphans/scrub", response_model=APIResponse)
def scrub_orphans(
    claim_ttl_seconds: int = Query(
        1800, ge=60, le=86400,
        description="Claim rows older than this are removed.",
    ),
):
    """Delete stale claim rows + orphan duplicate metadata rows."""
    orch = get_orchestrator()
    return APIResponse.ok(orch.file_service.scrub_orphans(claim_ttl_seconds=claim_ttl_seconds))


# ----------------------------------------------------------------------
# Orphan blobs (storage-only leftovers from retryable-failure uploads
# that were never retried). Pair to the Table-row orphan endpoints above.
# ----------------------------------------------------------------------

# 24h default: long enough that an in-flight upload (seconds) never
# false-positives, short enough that a user can clean up same-day.
_ORPHAN_BLOB_DEFAULT = 86400   # 24h
_ORPHAN_BLOB_MIN = 3600        # 1h floor — protects live uploads
_ORPHAN_BLOB_MAX = 2592000     # 30d ceiling


@router.get("/orphan-blobs", response_model=APIResponse)
def list_orphan_blobs(
    min_age_seconds: int = Query(
        _ORPHAN_BLOB_DEFAULT, ge=_ORPHAN_BLOB_MIN, le=_ORPHAN_BLOB_MAX,
        description=(
            "Only blobs older than this with NO metadata row are reported."
        ),
    ),
):
    """List orphan blobs (no metadata row, older than cutoff). Read-only."""
    orch = get_orchestrator()
    return APIResponse.ok(
        orch.file_service.scan_orphan_blobs(min_age_seconds=min_age_seconds)
    )


@router.post("/orphan-blobs/scrub", response_model=APIResponse)
def scrub_orphan_blobs(
    min_age_seconds: int = Query(
        _ORPHAN_BLOB_DEFAULT, ge=_ORPHAN_BLOB_MIN, le=_ORPHAN_BLOB_MAX,
        description=(
            "Only blobs older than this with NO metadata row are deleted."
        ),
    ),
):
    """Delete orphan blobs left behind by retryable failures."""
    orch = get_orchestrator()
    return APIResponse.ok(
        orch.file_service.scrub_orphan_blobs(min_age_seconds=min_age_seconds)
    )
