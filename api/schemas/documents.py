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

    # New extensible fields
    short_summary: Optional[str] = None
    long_summary: Optional[str] = None
    extracted_entities: Optional[Dict[str, Any]] = None
    custom_fields: Optional[Dict[str, Any]] = None

    model_config = {"populate_by_name": True}


class UploadResult(BaseModel):
    """Result returned after an upload batch."""

    processed: int
    skipped: int
    failed: int
    details: List[str] = []
    duplicates: List[Dict[str, Any]] = []
    name_conflicts: List[Dict[str, Any]] = []


class BulkOperationResult(BaseModel):
    """Result of a bulk operation (delete or tag)."""

    deleted: List[str] = Field(default_factory=list)
    failed: List[Dict[str, Any]] = Field(default_factory=list)
    updated: List[str] = Field(default_factory=list)


class PaginatedDocuments(BaseModel):
    """Paginated list of document metadata."""

    items: List[Dict[str, Any]] = []
    total: int = 0
    page: int = 1
    page_size: int = 20
    total_pages: int = 0


# --------------- Requests ---------------

class TagsUpdate(BaseModel):
    """Body for PATCH tags endpoint.  Replaces the full tag list."""

    tags: List[str] = Field(..., min_length=0, description="New tag list (replaces existing tags)")


class BulkDeleteRequest(BaseModel):
    """Body for POST /api/documents/bulk-delete."""

    file_hashes: List[str] = Field(..., min_length=1, description="List of file hashes to delete")


class BulkTagRequest(BaseModel):
    """Body for POST /api/documents/bulk-tag."""

    file_hashes: List[str] = Field(..., min_length=1, description="List of file hashes to tag")
    tags: List[str] = Field(..., min_length=1, description="Tags to merge into each file")


class RenameRequest(BaseModel):
    """Body for PATCH /api/documents/{file_hash}/rename."""

    new_filename: str = Field(..., min_length=1, description="New filename to display for this document")


class CustomFieldsUpdate(BaseModel):
    """Body for PATCH /api/documents/{file_hash}/custom-fields."""

    custom_fields: Dict[str, Any] = Field(..., description="Key-value pairs to merge into custom_fields")


class GenerateDocumentRequest(BaseModel):
    """Body for POST /api/documents/generate."""

    template_id: str
    variables: Dict[str, Any]
    output_format: str = "docx"
