"""FileMetadata Pydantic model -- single source of truth for file metadata schema."""

import json
from typing import Any, Dict, List

from pydantic import BaseModel, Field


class FileMetadata(BaseModel):
    """Canonical metadata schema for every file tracked by the system.

    Covers uploaded documents, generated documents, and any future file types.
    Use ``to_table_entity()`` when persisting to Azure Table Storage and
    ``from_table_entity()`` when reading back.
    """

    # --- Core (required for uploaded files) --------------------------------
    file_hash: str
    original_filename: str = ""
    file_size: int = 0
    file_type: str = ""
    upload_timestamp: str = ""
    blob_name: str = ""
    status: str = "pending"

    # --- Standard optional --------------------------------------------------
    tags: List[str] = Field(default_factory=list)
    chunk_ids: List[str] = Field(default_factory=list)
    uploader: str = ""
    error_message: str = ""

    # --- Extensible (summaries, entities, custom) --------------------------
    short_summary: str = ""
    long_summary: str = ""
    extracted_entities: Dict[str, Any] = Field(default_factory=dict)
    custom_fields: Dict[str, Any] = Field(default_factory=dict)
    processing_versions: Dict[str, str] = Field(default_factory=dict)

    # --- Anonymization fields ------------------------------------------------
    anonymized_blob_name: str = ""
    anonymized_chunk_ids: List[str] = Field(default_factory=list)
    anonymization_stats: Dict[str, Any] = Field(default_factory=dict)

    # --- Parse-once cache ----------------------------------------------------
    parsed_blob_name: str = ""  # {file_hash}_parsed.md — cached DI markdown, reused by all pipelines

    # --- Document classification ---------------------------------------------
    document_category: str = ""  # SOW CR, MSA, Meeting Notes, Proposal and Estimates,
    # Industry Insight, Solution Knowledge, Process Workflow, Project Management, Data Asset, Other

    # --- Generated-document fields -----------------------------------------
    document_id: str = ""
    template_id: str = ""
    generation_date: str = ""
    client_name: str = ""
    document_type: str = ""
    variables_used: str = ""

    model_config = {"extra": "allow"}

    # ------------------------------------------------------------------
    # Serialisation helpers
    # ------------------------------------------------------------------

    def to_table_entity(self) -> Dict[str, Any]:
        """Convert to an Azure Table Storage entity dict.

        * ``PartitionKey`` = file_hash, ``RowKey`` = upload_timestamp
        * Lists / dicts are JSON-encoded strings (Table Storage limitation).
        """
        entity: Dict[str, Any] = {
            "PartitionKey": self.file_hash,
            "RowKey": self.upload_timestamp,
            "original_filename": self.original_filename,
            "file_size": self.file_size,
            "file_type": self.file_type,
            "blob_name": self.blob_name,
            "status": self.status,
            "chunk_ids": json.dumps(self.chunk_ids),
            "tags": json.dumps(self.tags),
            "uploader": self.uploader,
            "error_message": self.error_message,
            # Extensible fields
            "short_summary": self.short_summary,
            "long_summary": self.long_summary,
            "extracted_entities": json.dumps(self.extracted_entities),
            "custom_fields": json.dumps(self.custom_fields),
            "processing_versions": json.dumps(self.processing_versions),
            # Anonymization fields
            "anonymized_blob_name": self.anonymized_blob_name,
            "anonymized_chunk_ids": json.dumps(self.anonymized_chunk_ids),
            "anonymization_stats": json.dumps(self.anonymization_stats),
            # Parse-once cache
            "parsed_blob_name": self.parsed_blob_name,
            # Document classification
            "document_category": self.document_category,
            # Generated-document fields
            "document_id": self.document_id,
            "template_id": self.template_id,
            "generation_date": self.generation_date,
            "client_name": self.client_name,
            "document_type": self.document_type,
            "variables_used": self.variables_used,
        }
        return entity

    @classmethod
    def from_table_entity(cls, entity: Dict[str, Any]) -> "FileMetadata":
        """Construct a ``FileMetadata`` from an Azure Table Storage entity.

        Gracefully handles missing columns (old rows written before schema
        extensions) by falling back to field defaults.
        """

        def _safe_json_loads(value: Any, default: Any) -> Any:
            if value is None or value == "":
                return default
            if isinstance(value, (list, dict)):
                return value
            try:
                return json.loads(value)
            except (json.JSONDecodeError, TypeError):
                return default

        return cls(
            file_hash=entity.get("PartitionKey", ""),
            upload_timestamp=entity.get("RowKey", ""),
            original_filename=entity.get("original_filename", ""),
            file_size=entity.get("file_size", 0),
            file_type=entity.get("file_type", ""),
            blob_name=entity.get("blob_name", ""),
            status=entity.get("status", "pending"),
            chunk_ids=_safe_json_loads(entity.get("chunk_ids"), []),
            tags=_safe_json_loads(entity.get("tags"), []),
            uploader=entity.get("uploader", ""),
            error_message=entity.get("error_message", ""),
            short_summary=entity.get("short_summary", ""),
            long_summary=entity.get("long_summary", ""),
            extracted_entities=_safe_json_loads(entity.get("extracted_entities"), {}),
            custom_fields=_safe_json_loads(entity.get("custom_fields"), {}),
            processing_versions=_safe_json_loads(entity.get("processing_versions"), {}),
            anonymized_blob_name=entity.get("anonymized_blob_name", ""),
            anonymized_chunk_ids=_safe_json_loads(entity.get("anonymized_chunk_ids"), []),
            anonymization_stats=_safe_json_loads(entity.get("anonymization_stats"), {}),
            parsed_blob_name=entity.get("parsed_blob_name", ""),
            document_category=entity.get("document_category", ""),
            document_id=entity.get("document_id", ""),
            template_id=entity.get("template_id", ""),
            generation_date=entity.get("generation_date", ""),
            client_name=entity.get("client_name", ""),
            document_type=entity.get("document_type", ""),
            variables_used=entity.get("variables_used", ""),
        )

    def to_dict(self) -> Dict[str, Any]:
        """Return a plain dict suitable for existing callers that use ``dict[key]`` access.

        Lists and dicts stay as native Python objects (not JSON strings).
        """
        return self.model_dump()
