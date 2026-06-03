"""Template management endpoints — upload, list, detail, interpret, generate."""

from fastapi import APIRouter, File, Form, UploadFile

from api.dependencies import get_orchestrator
from api.schemas.responses import APIResponse
from api.schemas.templates import (
    InterpretRequest,
    PreviewRequest,
    GenerateFromTemplateRequest,
    UpdateVariablesRequest,
)

router = APIRouter(prefix="/templates", tags=["templates"])


# ------------------------------------------------------------------ #
#  LIST
# ------------------------------------------------------------------ #
@router.get("", response_model=APIResponse)
def list_templates():
    """Return available document-generation templates."""
    orch = get_orchestrator()
    if not orch.template_service:
        return APIResponse.ok({"templates": [], "count": 0})
    templates = orch.template_service.list_templates()
    return APIResponse.ok({"templates": templates, "count": len(templates)})


# ------------------------------------------------------------------ #
#  UPLOAD
# ------------------------------------------------------------------ #
@router.post("/upload", response_model=APIResponse)
async def upload_template(
    file: UploadFile = File(...),
    name: str = Form(...),
    description: str = Form(""),
):
    """Upload a DOCX template, analyse it for {{...}} placeholders, and store."""
    orch = get_orchestrator()
    if not orch.template_service:
        return APIResponse.fail("Template service not initialized")

    if not file.filename or not file.filename.lower().endswith(".docx"):
        return APIResponse.fail("Only .docx files are supported")

    file_bytes = await file.read()
    result = orch.template_service.upload_template(
        file_bytes=file_bytes,
        filename=file.filename,
        name=name,
        description=description,
    )
    return APIResponse.ok(result)


# ------------------------------------------------------------------ #
#  DETAIL
# ------------------------------------------------------------------ #
@router.get("/{template_id}", response_model=APIResponse)
def get_template(template_id: str):
    """Return full template detail including variable schema."""
    orch = get_orchestrator()
    if not orch.template_service:
        return APIResponse.fail("Template service not initialized")

    tpl = orch.template_service.get_template(template_id)
    if not tpl:
        return APIResponse.fail(f"Template not found: {template_id}")
    return APIResponse.ok(tpl)


# ------------------------------------------------------------------ #
#  PREVIEW
# ------------------------------------------------------------------ #
@router.post("/{template_id}/preview", response_model=APIResponse)
def get_template_preview(template_id: str, body: PreviewRequest):
    """Return a WYSIWYG HTML preview with the current values filled in.

    POST (not GET) so the live variable values travel in the body; the
    backend fills the doc with the SAME pipeline used for download.
    """
    orch = get_orchestrator()
    if not orch.template_service:
        return APIResponse.fail("Template service not initialized")

    result = orch.template_service.get_template_preview(
        template_id, variables=body.variables
    )
    if not result:
        return APIResponse.fail(f"Template not found: {template_id}")
    return APIResponse.ok(result)


# ------------------------------------------------------------------ #
#  DELETE
# ------------------------------------------------------------------ #
@router.delete("/{template_id}", response_model=APIResponse)
def delete_template(template_id: str):
    """Delete a template and its blob."""
    orch = get_orchestrator()
    if not orch.template_service:
        return APIResponse.fail("Template service not initialized")

    ok = orch.template_service.delete_template(template_id)
    if not ok:
        return APIResponse.fail(f"Template not found: {template_id}")
    return APIResponse.ok({"deleted": True})


# ------------------------------------------------------------------ #
#  UPDATE VARIABLES
# ------------------------------------------------------------------ #
@router.patch("/{template_id}/variables", response_model=APIResponse)
def update_template_variables(template_id: str, body: UpdateVariablesRequest):
    """Update auto-detected variable labels, types, and required flags."""
    orch = get_orchestrator()
    if not orch.template_service:
        return APIResponse.fail("Template service not initialized")

    result = orch.template_service.update_variable_schema(template_id, body.overrides)
    if not result:
        return APIResponse.fail(f"Template not found: {template_id}")
    return APIResponse.ok(result)


# ------------------------------------------------------------------ #
#  INTERPRET (chat-based variable fill)
# ------------------------------------------------------------------ #
@router.post("/{template_id}/interpret", response_model=APIResponse)
def interpret_message(template_id: str, body: InterpretRequest):
    """Chat-based variable filling. Send a user message, get back updated
    variables and an assistant response."""
    orch = get_orchestrator()
    if not orch.template_service:
        return APIResponse.fail("Template service not initialized")

    result = orch.template_service.interpret_message(
        template_id=template_id,
        message=body.message,
        current_variables=body.current_variables,
        chat_history=body.chat_history,
    )
    return APIResponse.ok(result)


# ------------------------------------------------------------------ #
#  GENERATE
# ------------------------------------------------------------------ #
@router.post("/{template_id}/generate", response_model=APIResponse)
def generate_from_template(template_id: str, body: GenerateFromTemplateRequest):
    """Generate a document from a template with the provided variables."""
    orch = get_orchestrator()
    if not orch.template_service:
        return APIResponse.fail("Template service not initialized")

    result = orch.template_service.generate_from_template(
        template_id=template_id,
        variables=body.variables,
        allow_partial=body.allow_partial,
    )

    if result.get("success"):
        return APIResponse.ok(result)
    return APIResponse.fail(result.get("error", "Generation failed"))
