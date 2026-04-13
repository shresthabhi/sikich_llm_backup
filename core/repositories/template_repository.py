"""Repository for document-generation template metadata in Azure Table Storage."""

import json
from datetime import datetime, timezone
from typing import Dict, List, Optional

from azure.data.tables import TableServiceClient
from azure.core.exceptions import ResourceNotFoundError

from core.utils.logger import setup_logger

logger = setup_logger("template_repository")


class TemplateRepository:
    """CRUD operations for docgen template metadata stored in Azure Table Storage.

    Each template entity uses:
      PartitionKey = "template"
      RowKey       = template_id  (UUID string)
    """

    PARTITION_KEY = "template"

    def __init__(self, connection_string: str, table_name: str = "docgentemplates"):
        self.table_name = table_name
        self.table_service = TableServiceClient.from_connection_string(connection_string)
        self._ensure_table_exists()
        self.table_client = self.table_service.get_table_client(self.table_name)
        logger.info(f"TemplateRepository initialized (table={self.table_name})")

    def _ensure_table_exists(self):
        try:
            self.table_service.create_table(self.table_name)
        except Exception:
            pass  # already exists

    # ------------------------------------------------------------------
    # CRUD
    # ------------------------------------------------------------------

    def save(self, template_id: str, data: Dict) -> None:
        """Insert or update a template entity.

        ``data`` must include at minimum: name, blob_name, variables_schema,
        placeholder_map, original_filename.  Lists/dicts are JSON-encoded
        before storage.
        """
        entity = {
            "PartitionKey": self.PARTITION_KEY,
            "RowKey": template_id,
            "name": data["name"],
            "description": data.get("description", ""),
            "version": data.get("version", 1),
            "blob_name": data["blob_name"],
            "variables_schema": json.dumps(data["variables_schema"]),
            "placeholder_map": json.dumps(data["placeholder_map"]),
            "original_filename": data["original_filename"],
            "upload_timestamp": data.get(
                "upload_timestamp", datetime.now(timezone.utc).isoformat()
            ),
            "status": data.get("status", "active"),
        }
        self.table_client.upsert_entity(entity)
        logger.info(f"Saved template {template_id} (v{entity['version']})")

    def get(self, template_id: str) -> Optional[Dict]:
        """Return a template entity dict or None if not found."""
        try:
            entity = self.table_client.get_entity(self.PARTITION_KEY, template_id)
            return self._deserialize(entity)
        except ResourceNotFoundError:
            return None

    def list_all(self, status: str = "active") -> List[Dict]:
        """Return all templates with the given status."""
        query = f"PartitionKey eq '{self.PARTITION_KEY}' and status eq '{status}'"
        entities = self.table_client.query_entities(query)
        return [self._deserialize(e) for e in entities]

    def delete(self, template_id: str) -> bool:
        """Delete a template entity. Returns True if it existed."""
        try:
            self.table_client.delete_entity(self.PARTITION_KEY, template_id)
            logger.info(f"Deleted template {template_id}")
            return True
        except ResourceNotFoundError:
            return False

    def update(self, template_id: str, updates: Dict) -> Optional[Dict]:
        """Merge updates into an existing template entity.

        ``updates`` may contain any subset of editable fields.
        Lists/dicts in updates are JSON-encoded automatically.
        """
        existing = self.get(template_id)
        if not existing:
            return None

        entity = {
            "PartitionKey": self.PARTITION_KEY,
            "RowKey": template_id,
        }
        for key, val in updates.items():
            if isinstance(val, (list, dict)):
                entity[key] = json.dumps(val)
            else:
                entity[key] = val

        self.table_client.update_entity(entity, mode="merge")
        logger.info(f"Updated template {template_id}: {list(updates.keys())}")
        return self.get(template_id)

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _deserialize(entity: Dict) -> Dict:
        """Convert a raw Table Storage entity back to a clean dict with
        JSON-decoded fields."""
        result = dict(entity)
        result["template_id"] = result.pop("RowKey", "")
        result.pop("PartitionKey", None)

        for json_field in ("variables_schema", "placeholder_map"):
            raw = result.get(json_field)
            if isinstance(raw, str):
                try:
                    result[json_field] = json.loads(raw)
                except json.JSONDecodeError:
                    result[json_field] = raw

        # Ensure version is int
        if "version" in result:
            try:
                result["version"] = int(result["version"])
            except (ValueError, TypeError):
                result["version"] = 1

        return result
