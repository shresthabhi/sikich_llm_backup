"""Anonymization V2 endpoints: name list management, extraction, redaction, cleanup."""

import json
import os
import tempfile
import threading
import uuid
from datetime import datetime
from typing import Dict, List, Optional

from fastapi import APIRouter, Depends, Query

from api.dependencies import get_orchestrator
from api.schemas.anonymization import (
    AddDnrNameRequest,
    AddRedactNameRequest,
    AnonymizationStatusResponse,
    ApproveNamesRequest,
    CleanupResponse,
    ExtractCandidatesRequest,
    ExtractCandidatesResponse,
    RunAnonymizationRequest,
    RunAnonymizationResponse,
)
from api.schemas.responses import APIResponse

router = APIRouter(prefix="/anonymization", tags=["anonymization"])

# Module-level progress trackers for background jobs
_extraction_progress: Dict[str, dict] = {}
_extraction_lock = threading.Lock()

_anonymization_progress: Dict[str, dict] = {}
_anonymization_lock = threading.Lock()


def _get_name_list_service(orch=Depends(get_orchestrator)):
    if not orch.name_list_service:
        raise RuntimeError("NameListService not initialized")
    return orch.name_list_service


# ── Redact Names ──────────────────────────────────────────


@router.get("/redact-names")
def list_redact_names(
    status: Optional[str] = Query(None, description="Filter by 'pending' or 'approved'"),
    orch=Depends(get_orchestrator),
):
    svc = orch.name_list_service
    if not svc:
        return APIResponse.fail("NameListService not configured")
    names = svc.list_redact_names(status=status)
    return APIResponse.ok(names)


@router.post("/redact-names")
def add_redact_name(req: AddRedactNameRequest, orch=Depends(get_orchestrator)):
    svc = orch.name_list_service
    if not svc:
        return APIResponse.fail("NameListService not configured")
    result = svc.add_redact_name(
        name=req.name, status=req.status, source_type=req.source_type,
        entity_label=req.entity_label,
    )
    if "error" in result:
        return APIResponse.fail(result["error"])
    return APIResponse.ok(result)


@router.post("/redact-names/approve")
def approve_redact_names(req: ApproveNamesRequest, orch=Depends(get_orchestrator)):
    svc = orch.name_list_service
    if not svc:
        return APIResponse.fail("NameListService not configured")
    result = svc.approve_redact_names(req.names)
    return APIResponse.ok(result)


@router.delete("/redact-names/{name}")
def delete_redact_name(name: str, orch=Depends(get_orchestrator)):
    svc = orch.name_list_service
    if not svc:
        return APIResponse.fail("NameListService not configured")
    ok = svc.delete_redact_name(name)
    if ok:
        return APIResponse.ok({"deleted": name})
    return APIResponse.fail(f"Failed to delete '{name}'")


@router.post("/redact-names/bulk-delete")
def bulk_delete_redact_names(req: ApproveNamesRequest, orch=Depends(get_orchestrator)):
    """Bulk delete names from redact list. Uses same schema as approve (list of names)."""
    svc = orch.name_list_service
    if not svc:
        return APIResponse.fail("NameListService not configured")
    result = svc.bulk_delete_redact_names(req.names)
    return APIResponse.ok(result)


@router.post("/redact-names/bulk-dnr")
def bulk_move_to_dnr(req: ApproveNamesRequest, orch=Depends(get_orchestrator)):
    """Bulk move names from redact list to DNR."""
    svc = orch.name_list_service
    if not svc:
        return APIResponse.fail("NameListService not configured")
    result = svc.bulk_move_to_dnr(req.names)
    return APIResponse.ok(result)


@router.patch("/redact-names/{name}")
def update_redact_name_label(name: str, req: AddRedactNameRequest, orch=Depends(get_orchestrator)):
    """Update entity_label on a redact name."""
    svc = orch.name_list_service
    if not svc:
        return APIResponse.fail("NameListService not configured")
    result = svc.update_redact_name_label(name, req.entity_label)
    if "error" in result:
        return APIResponse.fail(result["error"])
    return APIResponse.ok(result)


# ── Do Not Redact Names ──────────────────────────────────


@router.get("/dnr-names")
def list_dnr_names(orch=Depends(get_orchestrator)):
    svc = orch.name_list_service
    if not svc:
        return APIResponse.fail("NameListService not configured")
    names = svc.list_dnr_names()
    return APIResponse.ok(names)


@router.post("/dnr-names")
def add_dnr_name(req: AddDnrNameRequest, orch=Depends(get_orchestrator)):
    svc = orch.name_list_service
    if not svc:
        return APIResponse.fail("NameListService not configured")
    result = svc.add_dnr_name(name=req.name, reason=req.reason)
    return APIResponse.ok(result)


@router.delete("/dnr-names/{name}")
def delete_dnr_name(name: str, orch=Depends(get_orchestrator)):
    svc = orch.name_list_service
    if not svc:
        return APIResponse.fail("NameListService not configured")
    ok = svc.delete_dnr_name(name)
    if ok:
        return APIResponse.ok({"deleted": name})
    return APIResponse.fail(f"Failed to delete '{name}'")


# ── Extract Candidates ───────────────────────────────────


@router.post("/extract-candidates")
def extract_candidates(req: ExtractCandidatesRequest, orch=Depends(get_orchestrator)):
    """Start entity extraction in background. Returns immediately.
    Poll GET /extraction-progress for status."""
    svc = orch.name_list_service
    if not svc:
        return APIResponse.fail("NameListService not configured")

    # Check if extraction is already running
    with _extraction_lock:
        if _extraction_progress.get("status") == "running":
            return APIResponse.fail("Extraction already in progress. Check /extraction-progress.")

    total = len(req.file_hashes)
    job_svc = getattr(orch, "job_history_service", None)

    # Create persistent job record
    job_id = job_svc.create_job("extraction", f"Extract entities from {total} file(s)", total) if job_svc else str(uuid.uuid4())[:8]

    # Initialize in-memory progress (fast cache)
    with _extraction_lock:
        _extraction_progress.clear()
        _extraction_progress.update({
            "status": "running",
            "job_id": job_id,
            "current": 0,
            "total": total,
            "current_file": "",
            "current_filename": "",
            "completed_files": [],
            "total_candidates": 0,
        })

    def progress_callback(current, total_count, file_hash, filename, file_status, candidates_found):
        # Update in-memory cache
        with _extraction_lock:
            _extraction_progress["current"] = current
            _extraction_progress["current_file"] = file_hash
            _extraction_progress["current_filename"] = filename
            if file_status == "done":
                _extraction_progress["completed_files"].append({
                    "file_hash": file_hash, "filename": filename,
                    "candidates_found": candidates_found,
                })
                _extraction_progress["total_candidates"] += candidates_found
            elif file_status in ("skipped", "failed"):
                _extraction_progress["completed_files"].append({
                    "file_hash": file_hash, "filename": filename, "status": file_status,
                })

        # Persist to Azure Table
        if job_svc:
            processed = sum(1 for f in _extraction_progress.get("completed_files", []) if f.get("candidates_found", 0) >= 0 and f.get("status", "done") == "done")
            failed = sum(1 for f in _extraction_progress.get("completed_files", []) if f.get("status") == "failed")
            skipped = sum(1 for f in _extraction_progress.get("completed_files", []) if f.get("status") == "skipped")
            try:
                job_svc.update_progress(
                    "extraction", job_id, current=current, current_item=filename,
                    items_processed=processed, items_failed=failed, items_skipped=skipped,
                )
            except Exception:
                pass

    def run_extraction():
        try:
            result = svc.extract_candidates_from_files(
                req.file_hashes, force=req.force,
                progress_callback=progress_callback,
            )
            with _extraction_lock:
                _extraction_progress["status"] = "completed"
                _extraction_progress["total_candidates"] = result.get("total_candidates", 0)
                _extraction_progress["candidates"] = result.get("candidates", [])
            if job_svc:
                job_svc.complete_job("extraction", job_id, {
                    "total_candidates": result.get("total_candidates", 0),
                    "per_file": len(result.get("per_file", [])),
                })
        except Exception as e:
            with _extraction_lock:
                _extraction_progress["status"] = "failed"
                _extraction_progress["error"] = str(e)
            if job_svc:
                job_svc.fail_job("extraction", job_id, str(e))

    thread = threading.Thread(target=run_extraction, daemon=True)
    thread.start()

    return APIResponse.ok({
        "status": "processing",
        "job_id": job_id,
        "total_files": total,
        "message": f"Extraction started for {total} file(s). Poll /extraction-progress for status.",
    })


@router.get("/extraction-progress")
def get_extraction_progress():
    """Get current extraction progress."""
    with _extraction_lock:
        return APIResponse.ok(dict(_extraction_progress) if _extraction_progress else {"status": "idle"})


# ── Run Anonymization (create anonymized versions) ───────


@router.post("/run")
def run_anonymization(req: RunAnonymizationRequest, orch=Depends(get_orchestrator)):
    """Start anonymization in background. Returns immediately.
    Poll GET /anonymization-progress for status."""
    from core.processing.anonymizer_v2 import EntityMapper

    svc = orch.name_list_service
    if not svc:
        return APIResponse.fail("NameListService not configured")
    if not orch.anonymizer_v2:
        return APIResponse.fail("AnonymizationServiceV2 not configured")

    with _anonymization_lock:
        if _anonymization_progress.get("status") == "running":
            return APIResponse.fail("Anonymization already in progress. Check /anonymization-progress.")

    approved_names = svc.get_approved_names_with_labels()
    if not approved_names:
        return APIResponse.fail("No approved names in redact list. Approve names first.")

    # Collect target files
    all_files = orch.metadata_repo.list_all()
    target_hashes = req.file_hashes
    target_files = []
    for meta in all_files:
        fh = meta.get("file_hash", meta.get("PartitionKey", ""))
        if not fh:
            continue
        if target_hashes and fh not in target_hashes:
            continue
        target_files.append(meta)

    version = req.version.strip() if req.version and req.version.strip() else f"anon_v{datetime.utcnow().strftime('%Y%m%d%H%M%S')}"
    total = len(target_files)
    job_svc = getattr(orch, "job_history_service", None)

    # Create persistent job record
    anon_job_id = job_svc.create_job("anonymization", f"Anonymize {total} file(s) (version: {version})", total) if job_svc else ""

    with _anonymization_lock:
        _anonymization_progress.clear()
        _anonymization_progress.update({
            "status": "running",
            "version": version,
            "job_id": anon_job_id,
            "current": 0,
            "total": total,
            "current_filename": "",
            "processed": 0,
            "skipped": 0,
            "failed": 0,
        })

    def do_anonymization():
        mapper = EntityMapper()
        processed = 0
        skipped = 0
        failed = 0
        file_seq = 0
        filename_mapping = {}

        for idx, meta in enumerate(target_files):
            file_hash = meta.get("file_hash", meta.get("PartitionKey", ""))
            filename = meta.get("original_filename", "")

            with _anonymization_lock:
                _anonymization_progress["current"] = idx + 1
                _anonymization_progress["current_filename"] = filename

            try:
                blob_name = meta.get("blob_name", "")
                file_type = meta.get("file_type", "")

                if not blob_name:
                    skipped += 1
                    continue

                file_seq += 1
                ext = os.path.splitext(filename)[1] or f".{file_type}"
                anon_filename = f"anon_doc_{file_seq:03d}{ext}"
                filename_mapping[anon_filename] = filename

                blob_data = orch.blob_repo.download(blob_name)
                if not blob_data:
                    failed += 1
                    continue

                tmp_path = None
                try:
                    with tempfile.NamedTemporaryFile(delete=False, suffix=ext) as tmp:
                        tmp.write(blob_data)
                        tmp_path = tmp.name
                    documents = orch.file_processor.load_document(tmp_path, file_type)
                finally:
                    if tmp_path and os.path.exists(tmp_path):
                        os.remove(tmp_path)

                redacted_docs, stats, mapper = orch.anonymizer_v2.redact_documents(
                    documents, approved_names, mapper,
                )

                anon_blob_name = f"{file_hash}_anon_{anon_filename}"
                anon_text = "\n\n".join([d.page_content for d in redacted_docs])
                orch.blob_repo.upload(anon_text.encode("utf-8"), anon_blob_name, "text/plain")

                anon_chunk_ids = []
                for doc in redacted_docs:
                    doc_id = str(uuid.uuid4())
                    doc.metadata.update({
                        "document_id": doc_id,
                        "file_hash": file_hash,
                        "original_filename": anon_filename,
                        "is_anonymized": "true",
                    })
                    anon_chunk_ids.append(doc_id)

                anon_chunks = orch.text_splitter.split_documents(redacted_docs)
                for chunk in anon_chunks:
                    chunk.metadata["is_anonymized"] = "true"
                    chunk.metadata["original_filename"] = anon_filename
                anon_indexed_ids = orch.vector_store.add_documents(anon_chunks)
                orch.ingest_service._patch_anonymization_field(anon_indexed_ids, "true")

                pv = meta.get("processing_versions", {})
                if isinstance(pv, str):
                    try:
                        pv = json.loads(pv)
                    except Exception:
                        pv = {}
                pv["anonymization"] = version

                orch.metadata_repo.update_metadata(file_hash, {
                    "anonymized_blob_name": anon_blob_name,
                    "anonymized_chunk_ids": anon_chunk_ids,
                    "anonymization_stats": stats,
                    "processing_versions": pv,
                })

                processed += 1

                # Populate anonymized graph with entities from anonymized text
                if orch.anon_graph_repo and anon_chunks:
                    try:
                        from core.processing.graph_extractor import DynamicGraphExtractor
                        extractor = DynamicGraphExtractor(
                            llm=orch.llm_provider.get_llm("fast"),
                            graph_repo=orch.anon_graph_repo,
                        )
                        extractor.extract_and_upsert(anon_chunks, file_hash)
                    except Exception:
                        pass  # Non-fatal — graph is supplementary

            except Exception:
                failed += 1

            with _anonymization_lock:
                _anonymization_progress["processed"] = processed
                _anonymization_progress["skipped"] = skipped
                _anonymization_progress["failed"] = failed

            # Persist progress to Azure Table
            if job_svc and anon_job_id:
                try:
                    job_svc.update_progress(
                        "anonymization", anon_job_id,
                        current=idx + 1, current_item=filename,
                        items_processed=processed, items_failed=failed, items_skipped=skipped,
                    )
                except Exception:
                    pass

        # Store mappings
        try:
            svc.store_mapping(version, mapper.get_mapping(), filename_mapping)
        except Exception:
            pass

        with _anonymization_lock:
            _anonymization_progress["status"] = "completed"
            _anonymization_progress["processed"] = processed
            _anonymization_progress["skipped"] = skipped
            _anonymization_progress["failed"] = failed
            _anonymization_progress["entity_mappings_count"] = len(mapper.get_mapping())
            _anonymization_progress["filename_mappings_count"] = len(filename_mapping)

        if job_svc and anon_job_id:
            job_svc.complete_job("anonymization", anon_job_id, {
                "version": version, "processed": processed,
                "skipped": skipped, "failed": failed,
                "entity_mappings": len(mapper.get_mapping()),
                "filename_mappings": len(filename_mapping),
            })

    thread = threading.Thread(target=do_anonymization, daemon=True)
    thread.start()

    return APIResponse.ok({
        "status": "processing",
        "version": version,
        "total_files": total,
        "message": f"Anonymization started for {total} file(s). Poll /anonymization-progress for status.",
    })


@router.get("/anonymization-progress")
def get_anonymization_progress():
    """Get current anonymization run progress."""
    with _anonymization_lock:
        return APIResponse.ok(dict(_anonymization_progress) if _anonymization_progress else {"status": "idle"})


# ── Status ────────────────────────────────────────────────


@router.get("/status")
def get_anonymization_status(orch=Depends(get_orchestrator)):
    svc = orch.name_list_service
    if not svc:
        return APIResponse.fail("NameListService not configured")
    status = svc.get_anonymization_status()
    return APIResponse.ok(status)


# ── Cleanup ───────────────────────────────────────────────


@router.post("/cleanup")
def cleanup_anonymization(orch=Depends(get_orchestrator)):
    svc = orch.name_list_service
    if not svc:
        return APIResponse.fail("NameListService not configured")

    stats = svc.cleanup_anonymization_data(
        search_client=orch.search_client,
        metadata_repo=orch.metadata_repo,
        blob_repo=orch.blob_repo,
        old_table_name=orch.settings.known_names_table,
    )
    return APIResponse.ok(stats)
