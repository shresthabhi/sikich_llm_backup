"""Request/response schemas for the documents endpoints."""

from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


# --------------- Responses ---------------

class DocumentMeta(BaseModel):
    """Metadata for a single stored document."""

    file_hash: str
    filename: str = Field(alias="original_filename", default="")
    file_type: Optional[str] = None
    file_size: Optional[int] = None
    tags: List[str] = []
    status: Optional[str] = None
    created_at: Optional[str] = Field(None, alias="upload_timestamp")

    model_config = {"populate_by_name": True}


class UploadResult(BaseModel):
    """Result returned after an upload batch."""

    processed: int
    skipped: int
    failed: int
    details: List[str] = []
    duplicates: List[Dict[str, Any]] = []


# --------------- Requests ---------------

class TagsUpdate(BaseModel):
    """Body for PATCH tags endpoint.  Replaces the full tag list."""

    tags: List[str] = Field(..., min_length=0, description="New tag list (replaces existing tags)")


class GenerateDocumentRequest(BaseModel):
    """Body for POST /api/documents/generate."""

    template_id: str
    variables: Dict[str, Any]
    output_format: str = "docx"
