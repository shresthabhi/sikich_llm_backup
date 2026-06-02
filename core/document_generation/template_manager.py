"""Template management and validation"""

import json
from typing import Dict, List, Optional
from pathlib import Path
from pydantic import BaseModel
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
                    # Dup-check: same var.name twice in one template causes form
                    # overwrite + docx ambiguity. Fail fast at load time.
                    seen: set[str] = set()
                    dups: set[str] = set()
                    for n in (v.name for v in template.variables):
                        if n in seen:
                            dups.add(n)
                        else:
                            seen.add(n)
                    if dups:
                        self.logger.error(
                            f"Template {template.template_id} has duplicate "
                            f"variable names: {sorted(dups)} — refusing to load."
                        )
                        continue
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
        Validate provided variables against template schema.

        Considers a required variable "present" only if its value is non-empty
        (empty strings, None, and empty lists no longer satisfy required). This
        catches the bug where the form submits "" for unfilled required fields
        and template renders with blank/duplicate placeholders.

        Returns:
            (is_valid, missing_variables)
        """
        template = self.get_template(template_id)
        if not template:
            return False, [f"Template not found: {template_id}"]

        def _empty(v) -> bool:
            if v is None:
                return True
            if isinstance(v, str) and not v.strip():
                return True
            if isinstance(v, (list, dict)) and len(v) == 0:
                return True
            return False

        missing = []
        for var in template.variables:
            if not var.required:
                continue
            if var.name not in variables or _empty(variables[var.name]):
                missing.append(var.name)

        if missing:
            return False, missing

        return True, []

    def get_unknown_keys(self, template_id: str, variables: Dict) -> List[str]:
        """Return variable keys present in input but not in template schema.

        These keys would be silently dropped by docxtpl render. Surface them
        so the caller (or agent) can correct the dict.
        """
        template = self.get_template(template_id)
        if not template:
            return list(variables.keys())
        known = {v.name for v in template.variables}
        # Standard auto-filled fields the generator adds (don't flag as orphans)
        auto = {"sow_number", "effective_date", "total_hours", "total_cost",
                "installment_amount", "installments", "generated_date"}
        return [k for k in variables.keys() if k not in known and k not in auto]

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
