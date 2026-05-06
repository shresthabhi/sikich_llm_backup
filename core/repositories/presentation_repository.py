"""Azure Table + Blob storage for presentation templates and generated decks."""

import json
import os
from datetime import datetime, timedelta
from typing import Optional

from azure.data.tables import TableServiceClient
from azure.storage.blob import BlobServiceClient, generate_blob_sas, BlobSasPermissions, ContentSettings

from ..utils.logger import setup_logger

logger = setup_logger(__name__)


class PresentationRepository:
    """
    Hybrid storage for presentation data:
    - Template metadata → Azure Table Storage (fast structured lookups)
    - Source PPTX, thumbnails, generated decks → Azure Blob Storage (binary files)
    """

    def __init__(self, connection_string: str, table_name: str, container_name: str):
        self._connection_string = connection_string
        self._table_name = table_name
        self._container_name = container_name

        # Table client
        table_service = TableServiceClient.from_connection_string(connection_string)
        table_service.create_table_if_not_exists(table_name)
        self._table = table_service.get_table_client(table_name)

        # Blob client
        blob_service = BlobServiceClient.from_connection_string(connection_string)
        self._blob_service = blob_service
        # Ensure container exists
        try:
            blob_service.create_container(container_name)
        except Exception:
            pass  # Container already exists

    # ── Blob helpers ────────────────────────────────────────────────

    def _upload_blob(self, blob_name: str, data: bytes, content_type: str = "application/octet-stream") -> str:
        client = self._blob_service.get_blob_client(self._container_name, blob_name)
        client.upload_blob(data, overwrite=True, content_settings=ContentSettings(content_type=content_type))
        return client.url

    def _download_blob(self, blob_name: str) -> Optional[bytes]:
        try:
            client = self._blob_service.get_blob_client(self._container_name, blob_name)
            return client.download_blob().readall()
        except Exception:
            return None

    def _delete_blob(self, blob_name: str):
        try:
            client = self._blob_service.get_blob_client(self._container_name, blob_name)
            client.delete_blob()
        except Exception:
            pass

    def _blob_sas_url(self, blob_name: str, expiry_hours: int = 4) -> Optional[str]:
        try:
            account_name = self._connection_string.split("AccountName=")[1].split(";")[0]
            account_key = self._connection_string.split("AccountKey=")[1].split(";")[0]
        except (IndexError, AttributeError):
            return None

        sas = generate_blob_sas(
            account_name=account_name,
            container_name=self._container_name,
            blob_name=blob_name,
            account_key=account_key,
            permission=BlobSasPermissions(read=True),
            expiry=datetime.utcnow() + timedelta(hours=expiry_hours),
        )
        return f"https://{account_name}.blob.core.windows.net/{self._container_name}/{blob_name}?{sas}"

    def _list_blobs(self, prefix: str) -> list[str]:
        container = self._blob_service.get_container_client(self._container_name)
        return [b.name for b in container.list_blobs(name_starts_with=prefix)]

    def _delete_blobs_prefix(self, prefix: str):
        for name in self._list_blobs(prefix):
            self._delete_blob(name)

    # ── Template Catalog (Table + Blob) ─────────────────────────────

    def save_template(self, template_id: str, catalog_data: dict,
                      source_pptx_bytes: bytes, thumbnails: dict[int, bytes]):
        """
        Save a template catalog.

        Args:
            template_id: unique ID (e.g. "data-quality-best-practices")
            catalog_data: full catalog dict (template_name, slide_types, etc.)
            source_pptx_bytes: the original template PPTX file content
            thumbnails: {slide_index: png_bytes} for each slide
        """
        # 1. Store catalog metadata in Table
        entity = {
            "PartitionKey": "template",
            "RowKey": template_id,
            "template_name": catalog_data.get("template_name", ""),
            "total_slides": catalog_data.get("total_slides", 0),
            "analyzed_at": catalog_data.get("analyzed_at", ""),
            "catalog_json": json.dumps(catalog_data),  # Full catalog as JSON string
        }
        self._table.upsert_entity(entity)

        # 2. Store source PPTX in Blob
        self._upload_blob(
            f"templates/{template_id}/source.pptx",
            source_pptx_bytes,
            "application/vnd.openxmlformats-officedocument.presentationml.presentation",
        )

        # 3. Store thumbnails in Blob
        for slide_idx, png_bytes in thumbnails.items():
            self._upload_blob(
                f"templates/{template_id}/thumbnails/slide_{slide_idx + 1:02d}.png",
                png_bytes,
                "image/png",
            )

    def list_templates(self) -> list[dict]:
        """List all registered templates."""
        templates = []
        entities = self._table.query_entities("PartitionKey eq 'template'")
        for entity in entities:
            templates.append({
                "name": entity.get("template_name", entity["RowKey"]),
                "template_id": entity["RowKey"],
                "slides": entity.get("total_slides", 0),
                "analyzed_at": entity.get("analyzed_at", ""),
            })
        return templates

    def get_template_catalog(self, template_id: str) -> Optional[dict]:
        """Get full catalog JSON for a template."""
        try:
            entity = self._table.get_entity("template", template_id)
            return json.loads(entity.get("catalog_json", "{}"))
        except Exception:
            return None

    def update_template_catalog(self, template_id: str, catalog_data: dict):
        """Update the catalog JSON for a template (e.g., to save user instructions)."""
        entity = {
            "PartitionKey": "template",
            "RowKey": template_id,
            "catalog_json": json.dumps(catalog_data),
        }
        self._table.update_entity(entity, mode="merge")

    def get_template_thumbnail_url(self, template_id: str, slide_index: int) -> Optional[str]:
        """Get SAS URL for a template slide thumbnail."""
        blob_name = f"templates/{template_id}/thumbnails/slide_{slide_index + 1:02d}.png"
        return self._blob_sas_url(blob_name)

    def get_source_pptx_path(self, template_id: str, local_cache_dir: str) -> Optional[str]:
        """Download source PPTX to local cache and return local path."""
        blob_name = f"templates/{template_id}/source.pptx"
        data = self._download_blob(blob_name)
        if data is None:
            return None
        local_path = os.path.join(local_cache_dir, f"{template_id}_source.pptx")
        os.makedirs(os.path.dirname(local_path), exist_ok=True)
        with open(local_path, "wb") as f:
            f.write(data)
        return local_path

    def delete_template(self, template_id: str) -> bool:
        """Delete a template (Table entry + all blobs)."""
        try:
            self._table.delete_entity("template", template_id)
        except Exception:
            pass
        self._delete_blobs_prefix(f"templates/{template_id}/")
        return True

    # ── Generated Decks (Blob only, ephemeral) ──────────────────────

    def save_deck(self, deck_id: str, pptx_bytes: bytes, metadata: dict,
                  preview_images: dict[int, bytes]):
        """
        Save a generated deck.

        Args:
            deck_id: unique ID (8-char UUID)
            pptx_bytes: the generated PPTX file
            metadata: deck metadata dict
            preview_images: {slide_index: png_bytes}
        """
        # PPTX file
        self._upload_blob(
            f"decks/{deck_id}/presentation.pptx",
            pptx_bytes,
            "application/vnd.openxmlformats-officedocument.presentationml.presentation",
        )
        # Metadata
        self._upload_blob(
            f"decks/{deck_id}/metadata.json",
            json.dumps(metadata).encode(),
            "application/json",
        )
        # Preview images
        for idx, png_bytes in preview_images.items():
            self._upload_blob(
                f"decks/{deck_id}/previews/slide_{idx + 1:02d}.png",
                png_bytes,
                "image/png",
            )

    def save_deck_state(self, deck_id: str, state: dict):
        """Save the mutable deck state (lineup + slide_contents)."""
        self._upload_blob(
            f"decks/{deck_id}/deck_state.json",
            json.dumps(state).encode(),
            "application/json",
        )

    def get_deck_state(self, deck_id: str) -> Optional[dict]:
        """Load deck state for modifications."""
        data = self._download_blob(f"decks/{deck_id}/deck_state.json")
        if data is None:
            return None
        return json.loads(data)

    def get_deck_metadata(self, deck_id: str) -> Optional[dict]:
        """Get deck metadata."""
        data = self._download_blob(f"decks/{deck_id}/metadata.json")
        if data is None:
            return None
        return json.loads(data)

    def get_deck_download_url(self, deck_id: str) -> Optional[str]:
        """Get SAS URL for deck PPTX download."""
        return self._blob_sas_url(f"decks/{deck_id}/presentation.pptx", expiry_hours=48)

    def get_deck_slide_preview_url(self, deck_id: str, slide_index: int) -> Optional[str]:
        """Get SAS URL for a deck slide preview image."""
        blob_name = f"decks/{deck_id}/previews/slide_{slide_index + 1:02d}.png"
        return self._blob_sas_url(blob_name)

    def delete_deck(self, deck_id: str):
        """Delete a generated deck."""
        self._delete_blobs_prefix(f"decks/{deck_id}/")

    def cleanup_expired_decks(self, ttl_hours: int = 48):
        """Delete decks older than ttl_hours. Call periodically."""
        container = self._blob_service.get_container_client(self._container_name)
        cutoff = datetime.utcnow() - timedelta(hours=ttl_hours)
        seen_decks = set()
        for blob in container.list_blobs(name_starts_with="decks/"):
            parts = blob.name.split("/")
            if len(parts) >= 2:
                deck_id = parts[1]
                if deck_id not in seen_decks:
                    seen_decks.add(deck_id)
                    if blob.last_modified and blob.last_modified.replace(tzinfo=None) < cutoff:
                        logger.info(f"Cleaning up expired deck: {deck_id}")
                        self.delete_deck(deck_id)
