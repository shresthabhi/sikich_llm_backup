"""Anonymization V2 endpoints: name list management, extraction, redaction, cleanup."""

import json
import os
import tempfile
import uuid
from datetime import datetime
from typing import List, Optional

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
    svc = orch.name_list_service
    if not svc:
        return APIResponse.fail("NameListService not configured")
    try:
        result = svc.extract_candidates_from_files(req.file_hashes, force=req.force)
        if "error" in result:
            return APIResponse.fail(result["error"])
        return APIResponse.ok(result)
    except Exception as e:
        return APIResponse.fail(f"Extraction failed: {str(e)}")


# ── Run Anonymization (create anonymized versions) ───────


@router.post("/run")
def run_anonymization(req: RunAnonymizationRequest, orch=Depends(get_orchestrator)):
    from core.processing.anonymizer_v2 import EntityMapper

    svc = orch.name_list_service
    if not svc:
        return APIResponse.fail("NameListService not configured")
    if not orch.anonymizer_v2:
        return APIResponse.fail("AnonymizationServiceV2 not configured")

    approved_names = svc.get_approved_names_with_labels()
    if not approved_names:
        return APIResponse.fail("No approved names in redact list. Approve names first.")

    # Get files to process
    all_files = orch.metadata_repo.list_all()
    target_hashes = req.file_hashes

    version = req.version.strip() if req.version and req.version.strip() else f"anon_v{datetime.utcnow().strftime('%Y%m%d%H%M%S')}"

    # Single EntityMapper for the entire batch — consistent IDs across all files
    mapper = EntityMapper()

    processed = 0
    skipped = 0
    failed = 0
    details = []
    file_seq = 0
    filename_mapping = {}  # anon_filename -> original_filename

    for meta in all_files:
        file_hash = meta.get("file_hash", meta.get("PartitionKey", ""))
        if not file_hash:
            continue
        if target_hashes and file_hash not in target_hashes:
            continue

        try:
            blob_name = meta.get("blob_name", "")
            filename = meta.get("original_filename", "")
            file_type = meta.get("file_type", "")

            if not blob_name:
                skipped += 1
                continue

            # Generate anonymized filename
            file_seq += 1
            ext = os.path.splitext(filename)[1] or f".{file_type}"
            anon_filename = f"anon_doc_{file_seq:03d}{ext}"
            filename_mapping[anon_filename] = filename

            # Download blob and extract text
            blob_data = orch.blob_repo.download(blob_name)
            if not blob_data:
                failed += 1
                details.append({"file_hash": file_hash, "error": "Blob download failed"})
                continue

            # Extract text
            tmp_path = None
            try:
                suffix = ext
                with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
                    tmp.write(blob_data)
                    tmp_path = tmp.name

                documents = orch.file_processor.load_document(tmp_path, file_type)
            finally:
                if tmp_path and os.path.exists(tmp_path):
                    os.remove(tmp_path)

            # Run redaction with shared mapper (consistent IDs across batch)
            redacted_docs, stats, mapper = orch.anonymizer_v2.redact_documents(
                documents, approved_names, mapper,
            )

            # Upload anonymized blob with anon filename
            anon_blob_name = f"{file_hash}_anon_{anon_filename}"
            anon_text = "\n\n".join([d.page_content for d in redacted_docs])
            orch.blob_repo.upload(anon_text.encode("utf-8"), anon_blob_name, "text/plain")

            # Chunk and index — use ANONYMIZED filename on chunks
            anon_chunk_ids = []
            for doc in redacted_docs:
                doc_id = str(uuid.uuid4())
                doc.metadata.update({
                    "document_id": doc_id,
                    "file_hash": file_hash,
                    "original_filename": anon_filename,  # anonymized filename
                    "is_anonymized": "true",
                })
                anon_chunk_ids.append(doc_id)

            anon_chunks = orch.text_splitter.split_documents(redacted_docs)
            for chunk in anon_chunks:
                chunk.metadata["is_anonymized"] = "true"
                chunk.metadata["original_filename"] = anon_filename  # ensure anon filename on chunks
            anon_indexed_ids = orch.vector_store.add_documents(anon_chunks)
            orch.ingest_service._patch_anonymization_field(anon_indexed_ids, "true")

            # Update metadata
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
            details.append({
                "file_hash": file_hash,
                "anon_filename": anon_filename,
                "redactions": stats.get("total_redactions", 0),
                "anon_chunks": len(anon_chunks),
            })

        except Exception as e:
            failed += 1
            details.append({"file_hash": file_hash, "error": str(e)})

    # Store entity + filename mappings to Azure Table
    try:
        entity_mapping = mapper.get_mapping()
        svc.store_mapping(version, entity_mapping, filename_mapping)
    except Exception as e:
        # Non-fatal — mappings are convenience, not critical
        pass

    return APIResponse.ok({
        "version": version,
        "files_processed": processed,
        "files_skipped": skipped,
        "files_failed": failed,
        "details": details,
        "entity_mappings_count": len(mapper.get_mapping()),
        "filename_mappings_count": len(filename_mapping),
    })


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
