"""Document management endpoints (upload, list, get, delete, tags, generate, bulk ops, search)."""

import json
import threading
from queue import Empty, Queue
from typing import List, Optional

from fastapi import APIRouter, File, Form, HTTPException, Query, UploadFile
from fastapi.responses import StreamingResponse

from api.dependencies import UploadFileAdapter, get_orchestrator
from api.schemas.documents import (
    BulkDeleteRequest,
    BulkTagRequest,
    CustomFieldsUpdate,
    GenerateDocumentRequest,
    RenameRequest,
    TagsUpdate,
    UploadResult,
)
from api.schemas.responses import APIResponse

router = APIRouter(prefix="/documents", tags=["documents"])

_SSE_HEADERS = {
    "Cache-Control": "no-cache",
    "X-Accel-Buffering": "no",
    "Connection": "keep-alive",
}

# Human-readable fallback messages keyed by machine reason code. The frontend
# may override these, but every skip/fail carries a clear default reason.
_FAIL_MESSAGES = {
    "empty_file": "File is empty.",
    "dedup_lookup_failed": "Couldn't check if this was already uploaded. Try again.",
    "name_lookup_failed": "Couldn't check for existing versions. Try again.",
    "unsupported_format": "File type not supported.",
    "extraction_failed": "Couldn't read this file — it may be corrupt or password-protected.",
}


def _build_skip_payload(name: str, existing: dict, in_batch: bool) -> dict:
    """Build a 'skipped duplicate' SSE event with a friendly reason + context."""
    original = (existing or {}).get("original_filename")
    uploaded_at = (existing or {}).get("upload_timestamp")

    if in_batch:
        reason = "duplicate_in_batch"
        message = "Same file selected twice in this batch."
    elif original and original != name:
        reason = "duplicate"
        message = f"Already uploaded as “{original}” — identical content."
    else:
        reason = "duplicate"
        message = "Already uploaded — identical content."

    return {
        "type": "file_done",
        "name": name,
        "status": "skipped",
        "reason": reason,
        "message": message,
        "existing": {
            "file_hash": (existing or {}).get("file_hash"),
            "original_filename": original,
            "upload_timestamp": uploaded_at,
            "file_size": (existing or {}).get("file_size"),
        },
    }


def _build_conflict_payload(name: str, candidates: list) -> dict:
    """Build a 'name_conflict' SSE event — same filename, different content.

    Offers the user a Replace choice. ``candidates`` lists the existing
    stored version(s) sharing this filename (1 = direct replace, 2+ = picker).
    """
    n = len(candidates or [])
    if n > 1:
        message = f"{n} documents named “{name}” already exist — choose which to replace."
    else:
        message = "A different version of this document already exists."
    return {
        "type": "file_done",
        "name": name,
        "status": "name_conflict",
        "reason": "name_conflict",
        "message": message,
        "candidates": candidates or [],
    }


def _build_fail_payload(name: str, reason: Optional[str], message: Optional[str]) -> dict:
    """Build a 'failed' SSE event, preferring the real error over a generic one."""
    reason = reason or "unknown"
    # Prefer the concrete message from the pipeline; fall back to the
    # reason-keyed default; only then to a last-resort generic line.
    human = (message or "").strip() or _FAIL_MESSAGES.get(reason) or "Upload failed — please retry."
    return {
        "type": "file_done",
        "name": name,
        "status": "failed",
        "reason": reason,
        "message": human,
        # Keep legacy 'error' field for any existing consumers.
        "error": human,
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
):
    """Streaming upload endpoint — returns SSE events (text/event-stream).

    Emits per-file, per-step progress events as each file is processed.
    The stream terminates with ``data: [DONE]``.
    """
    orch = get_orchestrator()
    tags_list: List[str] = [t.strip() for t in tags.split(",") if t.strip()] if tags else []

    # Read all file bytes upfront (async, fast) before entering the sync generator
    file_adapters: List[UploadFileAdapter] = []
    for f in files:
        content = await f.read()
        file_adapters.append(UploadFileAdapter(f.filename or "unnamed", content))

    job_svc = getattr(orch, "job_history_service", None)

    def event_generator():
        q: Queue = Queue()
        SENTINEL = object()

        def step_callback(name: str, step: str, state: str, message: str) -> None:
            event_type = "step_start" if state == "start" else "step_done"
            q.put({"type": event_type, "name": name, "step": step,
                   "label": message, "output": message})

        def processing_thread() -> None:
            total = len(file_adapters)
            counts = {"processed": 0, "skipped": 0, "failed": 0}
            # Hashes seen earlier in THIS batch — lets us tell "already in the
            # library" apart from "you dragged two copies into one upload".
            seen_hashes: set = set()

            # Create persistent job record
            job_id = None
            if job_svc:
                try:
                    filenames = ", ".join(a.name for a in file_adapters[:3])
                    desc = f"Upload {total} file(s): {filenames}" + ("..." if total > 3 else "")
                    job_id = job_svc.create_job("upload", desc, total)
                except Exception:
                    pass

            q.put({"type": "start", "total": total, "job_id": job_id})

            for i, adapter in enumerate(file_adapters, 1):
                q.put({"type": "file_start", "index": i, "total": total, "name": adapter.name})

                if job_svc and job_id:
                    try:
                        job_svc.update_progress(
                            "upload", job_id, current=i, current_item=adapter.name,
                        )
                    except Exception:
                        pass

                try:
                    result = orch.ingest_service._process_single_file(
                        adapter, tags_list, i, total,
                        progress_callback=None,
                        step_callback=step_callback,
                    )
                except Exception as exc:
                    result = {"status": "failed", "message": str(exc)}

                status = result.get("status", "failed")
                file_hash = result.get("file_hash")
                if status == "processed":
                    counts["processed"] += 1
                    if file_hash:
                        seen_hashes.add(file_hash)
                    q.put({"type": "file_done", "name": adapter.name,
                           "status": "processed", "chunks": result.get("chunks", 0)})
                elif status == "duplicate":
                    counts["skipped"] += 1
                    existing = (result.get("data") or {}).get("existing_metadata") or {}
                    in_batch = bool(file_hash and file_hash in seen_hashes)
                    if file_hash:
                        seen_hashes.add(file_hash)
                    payload = _build_skip_payload(adapter.name, existing, in_batch)
                    q.put(payload)
                elif status == "name_conflict":
                    counts["skipped"] += 1
                    candidates = (result.get("data") or {}).get("candidates") or []
                    q.put(_build_conflict_payload(adapter.name, candidates))
                else:
                    counts["failed"] += 1
                    payload = _build_fail_payload(
                        adapter.name,
                        result.get("reason"),
                        result.get("message"),
                    )
                    q.put(payload)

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

            # Complete the job record
            if job_svc and job_id:
                try:
                    job_svc.complete_job("upload", job_id, result_summary=counts)
                except Exception:
                    pass

            q.put({"type": "summary", "job_id": job_id, **counts})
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


# ---- POST /api/documents/replace ---------------------------------------

@router.post("/replace/stream")
async def replace_document_stream(
    old_file_hash: str = Form(...),
    file: UploadFile = File(...),
):
    """Replace an existing document with a new version (SSE progress).

    Ingests the new file first, then deletes the old document (chunks, blob,
    graph, metadata). Tags carry over. If the new ingest fails, the old
    document is left intact. Emits the same per-step events as the upload
    stream, terminating with a ``file_done`` of status ``replaced`` (or
    ``failed``) and ``data: [DONE]``.
    """
    orch = get_orchestrator()
    content = await file.read()
    adapter = UploadFileAdapter(file.filename or "unnamed", content)

    def event_generator():
        q: Queue = Queue()
        SENTINEL = object()

        def step_callback(name: str, step: str, state: str, message: str) -> None:
            event_type = "step_start" if state == "start" else "step_done"
            q.put({"type": event_type, "name": name, "step": step,
                   "label": message, "output": message})

        def worker() -> None:
            q.put({"type": "start", "total": 1})
            q.put({"type": "file_start", "index": 1, "total": 1, "name": adapter.name})
            try:
                result = orch.replace_file(old_file_hash, adapter, step_callback=step_callback)
            except ValueError as exc:
                q.put(_build_fail_payload(adapter.name, "old_not_found", str(exc)))
                q.put({"type": "summary", "processed": 0, "skipped": 0, "failed": 1})
                q.put(SENTINEL)
                return
            except Exception as exc:
                q.put(_build_fail_payload(adapter.name, "replace_failed", str(exc)))
                q.put({"type": "summary", "processed": 0, "skipped": 0, "failed": 1})
                q.put(SENTINEL)
                return

            if result.get("replaced"):
                q.put({"type": "file_done", "name": adapter.name, "status": "replaced",
                       "chunks": result.get("chunks", 0),
                       "new_file_hash": result.get("new_file_hash"),
                       "old_file_hash": result.get("old_file_hash"),
                       "message": "Replaced successfully."})
                q.put({"type": "summary", "processed": 1, "skipped": 0, "failed": 0})
            else:
                q.put(_build_fail_payload(
                    adapter.name, result.get("reason"), result.get("message")))
                q.put({"type": "summary", "processed": 0, "skipped": 0, "failed": 1})
            q.put(SENTINEL)

        thread = threading.Thread(target=worker, daemon=True)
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
    meta = orch.metadata_repo.get_by_hash(file_hash)
    if meta is None:
        raise HTTPException(status_code=404, detail="Document not found")
    orch.update_file_tags(file_hash, body.tags)
    updated = orch.metadata_repo.get_by_hash(file_hash)
    return APIResponse.ok(updated)


# ---- PATCH /api/documents/{file_hash}/rename ---------------------------

@router.patch("/{file_hash}/rename", response_model=APIResponse)
def rename_document(file_hash: str, body: RenameRequest):
    """Relabel a stored document. Updates ``original_filename`` only —
    chunks, embeddings, and blob storage are untouched. This is the right
    primitive when a user re-uploads identical content under a new name."""
    orch = get_orchestrator()
    try:
        result = orch.rename_file(file_hash, body.new_filename)
    except ValueError as e:
        # Either the doc doesn't exist or the new name is empty — both 4xx.
        msg = str(e)
        status = 404 if "not found" in msg.lower() else 400
        raise HTTPException(status_code=status, detail=msg)
    return APIResponse.ok(result)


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
