"""Presentations API — template management and deck generation."""

import json
import os
import tempfile
import threading
from pathlib import Path
from queue import Queue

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
    suffix = Path(file.filename or "template.pptx").suffix
    with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
        content = await file.read()
        tmp.write(content)
        tmp_path = tmp.name

    q: Queue = Queue()

    def _run():
        try:
            def progress_cb(message, progress):
                q.put({"type": "progress", "message": message, "progress": progress})

            result_data = service.register_template(tmp_path, name, progress_callback=progress_cb)
            q.put({"type": "done", "data": result_data})
        except Exception as e:
            q.put({"type": "error", "message": str(e)})
        finally:
            try:
                os.unlink(tmp_path)
            except OSError:
                pass
            q.put(None)  # sentinel

    threading.Thread(target=_run, daemon=True).start()

    def event_generator():
        while True:
            item = q.get()
            if item is None:
                break
            yield f"data: {json.dumps(item)}\n\n"

    return StreamingResponse(event_generator(), media_type="text/event-stream")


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
        return RedirectResponse(url)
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
        return RedirectResponse(url)
    raise HTTPException(status_code=404, detail="Slide preview not found")


@router.get("/deck/{deck_id}/download")
async def download_deck(deck_id: str):
    """Redirect to SAS URL for PPTX download."""
    url = _get_service().get_deck_download_url(deck_id)
    if url:
        return RedirectResponse(url)
    raise HTTPException(status_code=404, detail="PPTX file not found")
