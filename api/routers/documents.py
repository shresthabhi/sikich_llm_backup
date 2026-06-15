"""Document management endpoints (upload, list, get, delete, tags, generate, bulk ops, search)."""

import json
import threading
import uuid as _uuid
from queue import Empty, Queue
from typing import Dict, List, Optional

from fastapi import APIRouter, File, Form, HTTPException, Query, UploadFile
from fastapi.responses import StreamingResponse

from api.dependencies import UploadFileAdapter, get_orchestrator
from api.schemas.documents import (
    BulkDeleteRequest,
    BulkTagRequest,
    CustomFieldsUpdate,
    GenerateDocumentRequest,
    TagsUpdate,
    UploadResult,
)
from api.schemas.responses import APIResponse
from core.models.upload_result import (
    FileUploadOutcome,
    ReasonCode,
    Status as OutcomeStatus,
    classify_exception,
)

router = APIRouter(prefix="/documents", tags=["documents"])

_SSE_HEADERS = {
    "Cache-Control": "no-cache",
    "X-Accel-Buffering": "no",
    "Connection": "keep-alive",
}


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


# ---- POST /api/documents/upload/stream ---------------------------------

@router.post("/upload/stream")
async def upload_documents_stream(
    files: List[UploadFile] = File(...),
    tags: Optional[str] = Form(None),
    file_ids: Optional[str] = Form(None),
):
    """Streaming upload endpoint - returns SSE events (text/event-stream).

    Emits per-file, per-step progress events as each file is processed.
    The stream terminates with ``data: [DONE]``.

    file_ids: optional comma-separated list of client-generated UUIDs
    aligned 1:1 with ``files``. Lets the frontend keep distinct rows for
    two uploads sharing the same filename. Missing entries get
    server-generated UUIDs.
    """
    orch = get_orchestrator()
    tags_list: List[str] = [t.strip() for t in tags.split(",") if t.strip()] if tags else []

    id_list: List[str] = []
    if file_ids:
        id_list = [fid.strip() for fid in file_ids.split(",")]

    file_adapters: List[UploadFileAdapter] = []
    resolved_ids: List[str] = []
    for idx, f in enumerate(files):
        content = await f.read()
        file_adapters.append(UploadFileAdapter(f.filename or "unnamed", content))
        client_id = id_list[idx] if idx < len(id_list) and id_list[idx] else None
        resolved_ids.append(client_id or str(_uuid.uuid4()))

    job_svc = getattr(orch, "job_history_service", None)
    ingest_jobs = getattr(orch, "ingest_jobs", None)

    def event_generator():
        q: Queue = Queue()
        SENTINEL = object()

        name_to_id: Dict[str, str] = {}

        def step_callback(name: str, step: str, state: str, message: str) -> None:
            event_type = "step_start" if state == "start" else "step_done"
            q.put({
                "type": event_type,
                "name": name,
                "file_id": name_to_id.get(name, ""),
                "step": step,
                "label": message,
                "output": message,
            })

        def processing_thread() -> None:
            total = len(file_adapters)
            counts = {"processed": 0, "skipped": 0, "failed": 0}

            job_id = None
            if job_svc:
                try:
                    filenames = ", ".join(a.name for a in file_adapters[:3])
                    desc = f"Upload {total} file(s): {filenames}" + ("..." if total > 3 else "")
                    job_id = job_svc.create_job("upload", desc, total)
                except Exception:
                    pass

            ingest_job_id = None
            if ingest_jobs:
                try:
                    ingest_job_id = ingest_jobs.create_job(
                        files=[
                            {
                                "file_id": resolved_ids[i],
                                "filename": a.name,
                                "size": len(a.getvalue()),
                            }
                            for i, a in enumerate(file_adapters)
                        ],
                        tags=tags_list,
                    )
                except Exception:
                    pass

            q.put({
                "type": "start",
                "total": total,
                "job_id": job_id,
                "ingest_job_id": ingest_job_id,
                "files": [
                    {"file_id": resolved_ids[i], "name": a.name}
                    for i, a in enumerate(file_adapters)
                ],
            })

            for i, adapter in enumerate(file_adapters, 1):
                fid = resolved_ids[i - 1]
                name_to_id[adapter.name] = fid
                q.put({
                    "type": "file_start",
                    "index": i, "total": total,
                    "name": adapter.name, "file_id": fid,
                })

                if job_svc and job_id:
                    try:
                        job_svc.update_progress(
                            "upload", job_id, current=i, current_item=adapter.name,
                        )
                    except Exception:
                        pass

                try:
                    outcome = orch.ingest_service._process_single_file(
                        adapter, tags_list, i, total,
                        progress_callback=None,
                        step_callback=step_callback,
                        file_id=fid,
                    )
                except Exception as exc:
                    outcome = FileUploadOutcome(
                        filename=adapter.name,
                        file_id=fid,
                        status=OutcomeStatus.FAILED,
                        reason_code=classify_exception(exc),
                        reason_detail=str(exc),
                        error_class=type(exc).__name__,
                    )

                if outcome.status == OutcomeStatus.PROCESSED:
                    counts["processed"] += 1
                elif outcome.status == OutcomeStatus.SKIPPED:
                    counts["skipped"] += 1
                else:
                    counts["failed"] += 1

                q.put(outcome.as_event_payload())

                if ingest_jobs and ingest_job_id:
                    try:
                        ingest_jobs.record_file_outcome(ingest_job_id, outcome.as_dict())
                    except Exception:
                        pass

                if job_svc and job_id:
                    try:
                        job_svc.update_progress(
                            "upload", job_id,
                            items_processed=counts["processed"],
                            items_failed=counts["failed"],
                            items_skipped=counts["skipped"],
                        )
                    except Exception:
                        pass

            if job_svc and job_id:
                try:
                    job_svc.complete_job("upload", job_id, result_summary=counts)
                except Exception:
                    pass

            if ingest_jobs and ingest_job_id:
                try:
                    ingest_jobs.complete_job(ingest_job_id, counts)
                except Exception:
                    pass

            q.put({
                "type": "summary",
                "job_id": job_id,
                "ingest_job_id": ingest_job_id,
                **counts,
            })
            q.put(SENTINEL)

        thread = threading.Thread(target=processing_thread, daemon=True)
        thread.start()

        while True:
            try:
                item = q.get(timeout=120)
                if item is SENTINEL:
                    break
                yield f"data: {json.dumps(item)}\n\n"
            except Empty:
                yield 'data: {"type":"heartbeat"}\n\n'

        thread.join(timeout=5)
        yield "data: [DONE]\n\n"

    return StreamingResponse(event_generator(), media_type="text/event-stream", headers=_SSE_HEADERS)


# ---- GET /api/documents ------------------------------------------------

@router.get("", response_model=APIResponse)
def list_documents(tags: Optional[str] = None):
    """List all documents.  Optional ``tags`` query param (comma-separated)."""
    orch = get_orchestrator()
    tag_list = [t.strip() for t in tags.split(",") if t.strip()] if tags else None
    files = orch.list_files(tags=tag_list)
    return APIResponse.ok(files)


# =========================================================================
# Fixed-path routes (MUST come before /{file_hash} to avoid conflicts)
# =========================================================================


# ---- POST /api/documents/bulk-delete -----------------------------------

@router.post("/bulk-delete", response_model=APIResponse)
def bulk_delete_documents(body: BulkDeleteRequest):
    """Delete multiple documents by hash (full 3-step cleanup each)."""
    orch = get_orchestrator()
    result = orch.bulk_delete_files(body.file_hashes)
    return APIResponse.ok(result)


# ---- POST /api/documents/bulk-tag --------------------------------------

@router.post("/bulk-tag", response_model=APIResponse)
def bulk_tag_documents(body: BulkTagRequest):
    """Merge tags into multiple documents (additive / merge semantics)."""
    orch = get_orchestrator()
    result = orch.bulk_tag_files(body.file_hashes, body.tags)
    return APIResponse.ok(result)


# ---- GET /api/documents/search -----------------------------------------

@router.get("/search", response_model=APIResponse)
def search_documents(
    q: Optional[str] = Query(None, description="Filename substring search"),
    tags: Optional[str] = Query(None, description="Comma-separated tags (any match)"),
    file_type: Optional[str] = Query(None, description="Filter by file type (e.g. pdf, docx)"),
    status: Optional[str] = Query(None, description="Filter by status (e.g. indexed, generated)"),
    date_from: Optional[str] = Query(None, description="ISO date lower bound (inclusive)"),
    date_to: Optional[str] = Query(None, description="ISO date upper bound (inclusive)"),
    sort_by: str = Query("upload_timestamp", description="Field to sort by"),
    sort_order: str = Query("desc", description="asc or desc"),
    page: int = Query(1, ge=1, description="Page number"),
    page_size: int = Query(20, ge=1, le=100, description="Items per page"),
):
    """Advanced search with filtering, sorting, and pagination."""
    orch = get_orchestrator()
    tag_list = [t.strip() for t in tags.split(",") if t.strip()] if tags else None
    result = orch.search_files(
        q=q, tags=tag_list, file_type=file_type, status=status,
        date_from=date_from, date_to=date_to,
        sort_by=sort_by, sort_order=sort_order,
        page=page, page_size=page_size,
    )
    return APIResponse.ok(result)


# ---- GET /api/documents/tags -------------------------------------------

@router.get("/tags", response_model=APIResponse)
def list_all_tags():
    """Return a sorted list of all unique tags across the entire document collection."""
    orch = get_orchestrator()
    files = orch.list_files()
    tag_set: set[str] = set()
    for f in files:
        for t in (f.get("tags") or []):
            if t:
                tag_set.add(t)
    return APIResponse.ok(sorted(tag_set))


# ---- GET /api/documents/insights ---------------------------------------

@router.get("/insights", response_model=APIResponse)
def get_document_insights():
    """Return collection-level analytics for the files page."""
    orch = get_orchestrator()
    all_files = orch.list_files()

    insights = {
        "total_documents": len(all_files),
        "unclassified": [],
        "technology_counts": {},
        "client_doc_counts": {},
        "recent_uploads": [],
        "missing_summaries": [],
    }

    for f in all_files:
        client = f.get("client_name", "")
        if not client:
            insights["unclassified"].append(f.get("original_filename", "Unknown"))
        else:
            insights["client_doc_counts"][client] = insights["client_doc_counts"].get(client, 0) + 1

        entities = f.get("extracted_entities", {}) or {}
        techs = entities.get("technologies", []) if isinstance(entities, dict) else []
        if isinstance(techs, list):
            for tech in techs:
                insights["technology_counts"][tech] = insights["technology_counts"].get(tech, 0) + 1

        if not f.get("short_summary"):
            insights["missing_summaries"].append(f.get("original_filename", "Unknown"))

    sorted_files = sorted(all_files, key=lambda x: x.get("upload_timestamp", "") or "", reverse=True)
    insights["recent_uploads"] = [
        {"filename": f.get("original_filename", "Unknown"), "date": (f.get("upload_timestamp", "") or "")[:10]}
        for f in sorted_files[:5]
    ]

    return APIResponse.ok(insights)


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


# =========================================================================
# Parameterised routes (/{file_hash} — AFTER fixed paths)
# =========================================================================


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
    """Delete a document by hash (removes blob, vector chunks, metadata).

    Returns the full scrub-info dict so the UI can surface scrubbed orphan
    counts and any per-step warnings to the user.
    """
    orch = get_orchestrator()
    try:
        result = orch.delete_file(file_hash)
    except ValueError:
        raise HTTPException(status_code=404, detail="Document not found")
    return APIResponse.ok(result)


# ---- PATCH /api/documents/{file_hash}/tags -----------------------------

@router.patch("/{file_hash}/tags", response_model=APIResponse)
def update_tags(file_hash: str, body: TagsUpdate):
    """Replace the tag list for a document.

    Semantics: **full replacement** -- the provided list becomes the new tag
    set.  To add/remove individual tags, read first, modify, then send the
    full list back.
    """
    orch = get_orchestrator()
    meta = orch.metadata_repo.get_by_hash(file_hash)
    if meta is None:
        raise HTTPException(status_code=404, detail="Document not found")
    orch.update_file_tags(file_hash, body.tags)
    updated = orch.metadata_repo.get_by_hash(file_hash)
    return APIResponse.ok(updated)


# ---- PATCH /api/documents/{file_hash}/custom-fields --------------------

@router.patch("/{file_hash}/custom-fields", response_model=APIResponse)
def update_custom_fields(file_hash: str, body: CustomFieldsUpdate):
    """Merge key-value pairs into a document's custom_fields."""
    orch = get_orchestrator()
    meta = orch.metadata_repo.get_by_hash(file_hash)
    if meta is None:
        raise HTTPException(status_code=404, detail="Document not found")
    merged = orch.metadata_repo.update_custom_fields(file_hash, body.custom_fields)
    return APIResponse.ok({"file_hash": file_hash, "custom_fields": merged})
