"""Presentations API — template management and deck generation."""

import json
import os
import tempfile
import threading
from pathlib import Path

from fastapi import APIRouter, File, Form, UploadFile, HTTPException
from fastapi.responses import RedirectResponse, StreamingResponse
from pydantic import BaseModel

from api.schemas.responses import APIResponse
from api.dependencies import get_orchestrator

router = APIRouter(prefix="/presentations", tags=["presentations"])


def _get_service():
    orch = get_orchestrator()
    if not hasattr(orch, 'presentation_service') or orch.presentation_service is None:
        raise HTTPException(status_code=503, detail="Presentation service not available")
    return orch.presentation_service


# ── Template Endpoints ──────────────────────────────────────────────

@router.get("/templates")
async def list_templates():
    return APIResponse.ok(_get_service().list_templates())


@router.get("/templates/{template_id}")
async def get_template(template_id: str):
    try:
        return APIResponse.ok(_get_service().get_template(template_id))
    except FileNotFoundError:
        return APIResponse.fail(f"Template '{template_id}' not found")


@router.post("/templates")
async def register_template(
    file: UploadFile = File(...),
    name: str = Form(...),
):
    service = _get_service()
    orch = get_orchestrator()
    job_svc = getattr(orch, "job_history_service", None)

    suffix = Path(file.filename or "template.pptx").suffix
    with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
        content = await file.read()
        tmp.write(content)
        tmp_path = tmp.name

    # Create a job record for tracking
    job_id = None
    if job_svc:
        job_id = job_svc.create_job("template_analysis", f"Analyzing template: {name}", total_items=1)

    def _run():
        try:
            def progress_cb(message, progress):
                if job_svc and job_id:
                    job_svc.update_progress(
                        "template_analysis", job_id,
                        current=int(progress * 100),
                        current_item=message,
                    )

            result_data = service.register_template(tmp_path, name, progress_callback=progress_cb)

            if job_svc and job_id:
                job_svc.complete_job(
                    "template_analysis", job_id,
                    result_summary={"template_id": name.replace(" ", "_").replace("/", "_")[:60]},
                )
        except Exception as e:
            if job_svc and job_id:
                job_svc.fail_job("template_analysis", job_id, error_message=str(e))
        finally:
            try:
                os.unlink(tmp_path)
            except OSError:
                pass

    threading.Thread(target=_run, daemon=True).start()

    # Return immediately — frontend polls for status
    return APIResponse.ok({
        "job_id": job_id,
        "status": "processing",
        "message": f"Analyzing template '{name}'...",
    })


@router.get("/templates/job/{job_id}")
async def get_template_job_status(job_id: str):
    """Poll for template analysis job status."""
    orch = get_orchestrator()
    job_svc = getattr(orch, "job_history_service", None)
    if not job_svc:
        raise HTTPException(status_code=503, detail="Job tracking not available")
    job = job_svc.get_job("template_analysis", job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    return APIResponse.ok(job)


class UpdateTemplateRequest(BaseModel):
    user_instructions: str


@router.patch("/templates/{template_id}")
async def update_template_instructions(template_id: str, req: UpdateTemplateRequest):
    """Save user-provided instructions for how this template should be used."""
    try:
        _get_service().update_template_instructions(template_id, req.user_instructions)
        return APIResponse.ok({"updated": template_id})
    except FileNotFoundError:
        return APIResponse.fail(f"Template '{template_id}' not found")


@router.delete("/templates/{template_id}")
async def delete_template(template_id: str):
    if _get_service().delete_template(template_id):
        return APIResponse.ok({"deleted": template_id})
    return APIResponse.fail(f"Template '{template_id}' not found")


@router.get("/templates/{template_id}/thumbnail/{slide_index}")
async def get_thumbnail(template_id: str, slide_index: int):
    """Redirect to SAS URL for the thumbnail image."""
    url = _get_service().get_template_thumbnail_url(template_id, slide_index)
    if url:
        return RedirectResponse(url, headers={"Cache-Control": "no-cache, no-store, must-revalidate"})
    raise HTTPException(status_code=404, detail="Thumbnail not found")


# ── Generation ──────────────────────────────────────────────────────

class GenerateRequest(BaseModel):
    template_id: str
    topic: str
    additional_context: str = ""


@router.post("/generate")
async def generate_presentation(req: GenerateRequest):
    """Generate a presentation with real-time SSE progress."""
    service = _get_service()

    def event_generator():
        try:
            for step in service.generate_presentation_steps(req.template_id, req.topic):
                step_name = step.get("step", "")
                message = step.get("message", "")
                progress = step.get("progress", 0)

                if step_name == "done":
                    result = step["result"]
                    for i, slide in enumerate(result.get("slides", [])):
                        yield f"data: {json.dumps({'event': 'slide', 'index': i, 'slide_type': slide.get('slide_type', ''), 'display_name': slide.get('display_name', '')})}\n\n"
                    yield f"data: {json.dumps({'event': 'done', 'deck_id': result['deck_id']})}\n\n"
                elif step_name == "error":
                    yield f"data: {json.dumps({'event': 'error', 'message': message})}\n\n"
                else:
                    yield f"data: {json.dumps({'event': 'step', 'step': step_name, 'message': message, 'progress': progress})}\n\n"

        except Exception as e:
            yield f"data: {json.dumps({'event': 'error', 'message': f'Generation failed: {e}'})}\n\n"

    return StreamingResponse(event_generator(), media_type="text/event-stream")


# ── Modification ───────────────────────────────────────────────────

class ModifyRequest(BaseModel):
    deck_id: str
    message: str
    active_slide_index: int | None = None
    chat_history: list[dict] | None = None


@router.post("/modify")
async def modify_presentation(req: ModifyRequest):
    """Modify an existing presentation with SSE progress."""
    service = _get_service()

    def event_generator():
        try:
            for step in service.modify_presentation_steps(
                req.deck_id, req.message, req.active_slide_index, req.chat_history
            ):
                step_name = step.get("step", "")
                message = step.get("message", "")
                progress = step.get("progress", 0)

                if step_name == "done":
                    result = step["result"]
                    event_data = {'event': 'done', 'deck_id': result['deck_id'], 'description': step.get('description', ''), 'affected_slides': step.get('affected_slides', [])}
                    if step.get("is_preview"):
                        event_data["is_preview"] = True
                        event_data["steps"] = step.get("steps", [])
                    yield f"data: {json.dumps(event_data)}\n\n"
                elif step_name == "error":
                    yield f"data: {json.dumps({'event': 'error', 'message': message})}\n\n"
                else:
                    yield f"data: {json.dumps({'event': 'step', 'step': step_name, 'message': message, 'progress': progress})}\n\n"

        except Exception as e:
            yield f"data: {json.dumps({'event': 'error', 'message': f'Modification failed: {e}'})}\n\n"

    return StreamingResponse(event_generator(), media_type="text/event-stream")


class ApplyRequest(BaseModel):
    deck_id: str
    step_indices: list[int] | None = None


@router.post("/modify/apply")
async def apply_modifications(req: ApplyRequest):
    """Apply previously previewed modifications."""
    service = _get_service()

    def event_generator():
        try:
            for step in service.apply_pending_modifications_steps(req.deck_id, req.step_indices):
                step_name = step.get("step", "")
                message = step.get("message", "")
                progress = step.get("progress", 0)

                if step_name == "done":
                    result = step["result"]
                    yield f"data: {json.dumps({'event': 'done', 'deck_id': result['deck_id'], 'description': step.get('description', ''), 'affected_slides': step.get('affected_slides', [])})}\n\n"
                elif step_name == "error":
                    yield f"data: {json.dumps({'event': 'error', 'message': message})}\n\n"
                else:
                    yield f"data: {json.dumps({'event': 'step', 'step': step_name, 'message': message, 'progress': progress})}\n\n"

        except Exception as e:
            yield f"data: {json.dumps({'event': 'error', 'message': f'Apply failed: {e}'})}\n\n"

    return StreamingResponse(event_generator(), media_type="text/event-stream")


# ── Deck ────────────────────────────────────────────────────────────

@router.get("/deck/{deck_id}")
async def get_deck(deck_id: str):
    service = _get_service()
    try:
        return APIResponse.ok(service.get_deck_metadata(deck_id))
    except FileNotFoundError:
        return APIResponse.fail(f"Deck '{deck_id}' not found")


@router.get("/deck/{deck_id}/slide/{slide_index}")
async def get_slide_preview(deck_id: str, slide_index: int):
    """Redirect to SAS URL for preview image."""
    url = _get_service().get_deck_slide_preview_url(deck_id, slide_index)
    if url:
        return RedirectResponse(url, headers={"Cache-Control": "no-cache, no-store, must-revalidate"})
    raise HTTPException(status_code=404, detail="Slide preview not found")


@router.get("/deck/{deck_id}/download")
async def download_deck(deck_id: str):
    """Redirect to SAS URL for PPTX download."""
    url = _get_service().get_deck_download_url(deck_id)
    if url:
        return RedirectResponse(url)
    raise HTTPException(status_code=404, detail="PPTX file not found")
