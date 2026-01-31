"""Template management and validation"""

import json
from typing import Dict, List, Optional
from pathlib import Path
from pydantic import BaseModel, Field
from core.utils.logger import setup_logger


class TemplateVariable(BaseModel):
    """Schema for a template variable"""
    name: str
    type: str  # string, number, date, text, array
    required: bool
    description: str
    prompt: str
    item_schema: Optional[Dict] = None  # For array types


class TemplateSchema(BaseModel):
    """Schema for a document template"""
    template_id: str
    name: str
    description: str
    version: str
    doc_type: str  # docx, pdf
    template_file: str
    extracted_from_document: Optional[str] = None
    variables: List[TemplateVariable]
    calculations: Optional[Dict[str, str]] = None


class TemplateManager:
    """Manages document templates"""

    def __init__(self, templates_dir: str = "templates"):
        self.logger = setup_logger("template_manager")
        self.templates_dir = Path(templates_dir)
        self.schemas_dir = self.templates_dir / "schemas"
        self.templates = self._load_all_templates()
        self.logger.info(f"Loaded {len(self.templates)} template(s)")

    def _load_all_templates(self) -> Dict[str, TemplateSchema]:
        """Load all template schemas from the schemas directory"""
        templates = {}

        if not self.schemas_dir.exists():
            self.logger.warning(f"Templates directory not found: {self.schemas_dir}")
            return templates

        for schema_file in self.schemas_dir.glob("*.json"):
            try:
                with open(schema_file, 'r') as f:
                    schema_data = json.load(f)
                    template = TemplateSchema(**schema_data)
                    templates[template.template_id] = template
                    self.logger.info(f"Loaded template: {template.template_id}")
            except Exception as e:
                self.logger.error(f"Failed to load template {schema_file}: {e}")

        return templates

    def get_template(self, template_id: str) -> Optional[TemplateSchema]:
        """Get a template by ID"""
        return self.templates.get(template_id)

    def list_templates(self) -> List[Dict]:
        """List all available templates"""
        return [
            {
                "id": t.template_id,
                "name": t.name,
                "description": t.description,
                "version": t.version,
                "variables_count": len(t.variables)
            }
            for t in self.templates.values()
        ]

    def get_required_variables(self, template_id: str) -> List[TemplateVariable]:
        """Get required variables for a template"""
        template = self.get_template(template_id)
        if not template:
            return []
        return [v for v in template.variables if v.required]

    def validate_variables(self, template_id: str, variables: Dict) -> tuple[bool, List[str]]:
        """
        Validate provided variables against template schema

        Returns:
            (is_valid, missing_variables)
        """
        template = self.get_template(template_id)
        if not template:
            return False, [f"Template not found: {template_id}"]

        required_vars = {v.name for v in template.variables if v.required}
        provided_vars = set(variables.keys())
        missing = required_vars - provided_vars

        if missing:
            return False, list(missing)

        return True, []

    def get_template_file_path(self, template_id: str) -> Optional[Path]:
        """Get the file path for a template's DOCX file"""
        template = self.get_template(template_id)
        if not template:
            return None

        # Resolve path relative to project root
        template_path = Path(template.template_file)
        if not template_path.is_absolute():
            template_path = Path.cwd() / template_path

        return template_path if template_path.exists() else None
