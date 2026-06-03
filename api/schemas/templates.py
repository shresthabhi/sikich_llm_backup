"""Request/response schemas for the templates endpoints."""

from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


# --------------- Variable schema ---------------

class TemplateVariableSchema(BaseModel):
    """Describes a single detected template variable."""

    variable_id: str
    display_name: str
    type: str  # string | number | date | currency | choice | text | conditional | table
    description: str
    prompt: str
    required: bool = True
    options: Optional[List[str]] = None
    default_value: Optional[str] = None
    format_hint: Optional[str] = None
    raw_placeholders: List[str] = []
    context_snippet: Optional[str] = None
    contained_variables: Optional[List[str]] = None
    table_columns: Optional[List[str]] = None


# --------------- Responses ---------------

class TemplateListItem(BaseModel):
    template_id: str
    name: str
    description: str = ""
    version: int = 1
    variable_count: int = 0
    original_filename: str = ""
    upload_timestamp: str = ""


class TemplateDetail(BaseModel):
    template_id: str
    name: str
    description: str = ""
    version: int = 1
    variables_schema: List[TemplateVariableSchema] = []
    placeholder_map: Dict[str, List[str]] = {}
    original_filename: str = ""
    upload_timestamp: str = ""
    status: str = "active"
    blob_name: str = ""


class UploadTemplateResponse(BaseModel):
    template_id: str
    name: str
    description: str = ""
    variables: List[TemplateVariableSchema] = []
    variable_count: int = 0


# --------------- Requests ---------------

class InterpretRequest(BaseModel):
    """Chat-based variable interpretation request."""
    message: str
    current_variables: Dict[str, Any] = {}
    chat_history: Optional[List[Dict[str, str]]] = None


class InterpretResponse(BaseModel):
    response: str
    updated_variables: Dict[str, Any] = {}
    newly_filled: List[str] = []
    conflicts: List[Dict[str, Any]] = []


class PreviewRequest(BaseModel):
    """Render a WYSIWYG preview with the current variable values filled in."""
    variables: Dict[str, Any] = {}


class GenerateFromTemplateRequest(BaseModel):
    variables: Dict[str, Any] = {}
    allow_partial: bool = False


class GenerateFromTemplateResponse(BaseModel):
    success: bool
    filename: Optional[str] = None
    blob_url: Optional[str] = None
    template_id: Optional[str] = None
    generation_date: Optional[str] = None
    variables_used: Optional[Dict[str, Any]] = None
    unfilled_variables: List[str] = []
    error: Optional[str] = None


class UpdateVariablesRequest(BaseModel):
    """User overrides for auto-detected variable labels/types."""
    overrides: List[Dict[str, Any]]
