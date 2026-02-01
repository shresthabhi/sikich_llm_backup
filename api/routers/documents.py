"""Document management endpoints (upload, list, get, delete, tags, generate)."""

from typing import List, Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile

from api.dependencies import UploadFileAdapter, get_orchestrator
from api.schemas.documents import (
    DocumentMeta,
    GenerateDocumentRequest,
    TagsUpdate,
    UploadResult,
)
from api.schemas.responses import APIResponse

router = APIRouter(prefix="/api/documents", tags=["documents"])


# ---- POST /api/documents/upload ----------------------------------------

@router.post("/upload", response_model=APIResponse)
async def upload_documents(
    files: List[UploadFile] = File(...),
    tags: Optional[str] = Form(None),
):
    """Upload one or more documents with optional comma-separated tags.

    Accepts multipart/form-data with field ``files`` (one or more) and an
    optional ``tags`` field (comma-separated string, e.g. ``"finance,Q4"``).
    """
    orch = get_orchestrator()

    tag_list: List[str] = []
    if tags:
        tag_list = [t.strip() for t in tags.split(",") if t.strip()]

    adapted: list[UploadFileAdapter] = []
    for f in files:
        content = await f.read()
        adapted.append(UploadFileAdapter(f.filename or "unnamed", content))

    result: dict = orch.ingest_and_index(adapted, tags=tag_list or None)

    # Strip non-serialisable file objects from duplicate entries before returning
    clean_dupes = []
    for d in result.get("duplicates", []):
        clean_dupes.append({
            "filename": d.get("filename"),
            "existing_metadata": d.get("existing_metadata"),
        })
    result["duplicates"] = clean_dupes

    return APIResponse.ok(UploadResult(**result).model_dump())


# ---- GET /api/documents ------------------------------------------------

@router.get("", response_model=APIResponse)
def list_documents(tags: Optional[str] = None):
    """List all documents.  Optional ``tags`` query param (comma-separated)."""
    orch = get_orchestrator()
    tag_list = [t.strip() for t in tags.split(",") if t.strip()] if tags else None
    files = orch.list_files(tags=tag_list)
    return APIResponse.ok(files)


# ---- GET /api/documents/{file_hash} ------------------------------------

@router.get("/{file_hash}", response_model=APIResponse)
def get_document(file_hash: str):
    """Return metadata for a single document by its SHA-256 hash."""
    orch = get_orchestrator()
    meta = orch.metadata_repo.get_by_hash(file_hash)
    if meta is None:
        raise HTTPException(status_code=404, detail="Document not found")
    return APIResponse.ok(meta)


# ---- DELETE /api/documents/{file_hash} ---------------------------------

@router.delete("/{file_hash}", response_model=APIResponse)
def delete_document(file_hash: str):
    """Delete a document by hash (removes blob, vector chunks, metadata)."""
    orch = get_orchestrator()
    try:
        orch.delete_file(file_hash)
    except ValueError:
        raise HTTPException(status_code=404, detail="Document not found")
    return APIResponse.ok({"deleted": True})


# ---- PATCH /api/documents/{file_hash}/tags -----------------------------

@router.patch("/{file_hash}/tags", response_model=APIResponse)
def update_tags(file_hash: str, body: TagsUpdate):
    """Replace the tag list for a document.

    Semantics: **full replacement** -- the provided list becomes the new tag
    set.  To add/remove individual tags, read first, modify, then send the
    full list back.
    """
    orch = get_orchestrator()
    # Verify the document exists first
    meta = orch.metadata_repo.get_by_hash(file_hash)
    if meta is None:
        raise HTTPException(status_code=404, detail="Document not found")
    orch.update_file_tags(file_hash, body.tags)
    # Return updated metadata
    updated = orch.metadata_repo.get_by_hash(file_hash)
    return APIResponse.ok(updated)


# ---- POST /api/documents/generate --------------------------------------

@router.post("/generate", response_model=APIResponse)
def generate_document(body: GenerateDocumentRequest):
    """Generate a document from a template + variables.

    Returns 501 if the document generation subsystem is not initialised
    (missing template files).
    """
    orch = get_orchestrator()
    if orch.document_service is None or orch.document_generator is None:
        raise HTTPException(
            status_code=501,
            detail="Document generation is not available (template system not initialised)",
        )
    result = orch.document_service.generate_document(
        template_id=body.template_id,
        variables=body.variables,
        output_format=body.output_format,
    )
    if result.get("error"):
        raise HTTPException(status_code=400, detail=result["error"])
    return APIResponse.ok(result)
