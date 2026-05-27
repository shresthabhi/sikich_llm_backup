"""Core document generation logic using docxtpl"""

import uuid
from datetime import datetime
from pathlib import Path
from typing import Dict, Any, Optional
from docxtpl import DocxTemplate
from azure.storage.blob import BlobServiceClient, ContentSettings

from core.utils.logger import setup_logger
from .template_manager import TemplateManager


class DocumentGenerator:
    """Generates documents from templates using docxtpl"""

    def __init__(self, blob_service_client: BlobServiceClient, template_manager: TemplateManager):
        self.logger = setup_logger("document_generator")
        self.blob_service = blob_service_client
        self.template_manager = template_manager
        self.container_name = "documents"  # Use existing container

    def generate(
        self,
        template_id: str,
        variables: Dict[str, Any],
        output_format: str = "docx",
        client_name: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Generate a document from template

        Args:
            template_id: ID of the template to use
            variables: Dictionary of variable values
            output_format: 'docx' or 'pdf'
            client_name: Optional client name for filename

        Returns:
            Dictionary with: success, blob_url, filename, error (if failed)
        """
        try:
            # 1. Validate template exists
            template_schema = self.template_manager.get_template(template_id)
            if not template_schema:
                raise ValueError(f"Template not found: {template_id}")

            # 1b. Auto-fill fields that have generators (don't fail strict
            #     validation for these — _prepare_context will fill them).
            variables = dict(variables)  # immutable: don't mutate caller's dict
            if not variables.get('sow_number'):
                variables['sow_number'] = self._generate_sow_number()
            if not variables.get('effective_date'):
                variables['effective_date'] = datetime.now().strftime('%B %d, %Y')

            # 2. Validate variables — strict: required must be non-empty
            is_valid, missing = self.template_manager.validate_variables(template_id, variables)
            if not is_valid:
                raise ValueError(
                    f"Missing or empty required variables: {', '.join(missing)}. "
                    f"Template '{template_id}' needs all required fields filled. "
                    f"Available fields: {[v.name for v in template_schema.variables]}"
                )

            # 2b. Surface unknown keys — silently dropped by docxtpl render. The
            #     chat-path bug pattern: agent passes free-form keys like
            #     "Record Types" that don't exist in the template, real fields
            #     stay empty, renderer falls back to defaults → looks like
            #     duplicate / wrong content in generated doc.
            unknown = self.template_manager.get_unknown_keys(template_id, variables)
            if unknown:
                self.logger.warning(
                    f"generate_document: dropping unknown keys not in template "
                    f"'{template_id}' schema: {unknown}. "
                    f"These values will NOT appear in the generated document."
                )

            # 2c. Duplicate-value heuristic — two distinct vars holding identical
            #     non-trivial string values usually means the user/agent pasted
            #     the same content into two fields by mistake (test case:
            #     Record Types == Record Count). Warn, don't block.
            duplicates: dict[str, list[str]] = {}
            for k, v in variables.items():
                if isinstance(v, str) and len(v.strip()) >= 20:
                    duplicates.setdefault(v.strip(), []).append(k)
            collisions = {val: keys for val, keys in duplicates.items() if len(keys) > 1}
            if collisions:
                for val, keys in collisions.items():
                    self.logger.warning(
                        f"generate_document: same value in multiple fields "
                        f"{keys} — likely a data-entry bug. value=\"{val[:60]}...\""
                    )

            # 3. Perform calculations
            context = self._prepare_context(variables, template_schema)

            # 4. Load template file
            template_file = self.template_manager.get_template_file_path(template_id)
            if not template_file or not template_file.exists():
                raise FileNotFoundError(f"Template file not found: {template_schema.template_file}")

            self.logger.info(f"Loading template from: {template_file}")
            doc = DocxTemplate(template_file)

            # 5. Render template
            doc.render(context)

            # 6. Save to temp file
            temp_dir = Path("/tmp")
            temp_filename = f"{uuid.uuid4()}.docx"
            temp_path = temp_dir / temp_filename
            doc.save(str(temp_path))
            self.logger.info(f"Document rendered to: {temp_path}")

            # 7. Convert to PDF if needed (future enhancement)
            if output_format == "pdf":
                # TODO: Implement PDF conversion
                self.logger.warning("PDF conversion not yet implemented, returning DOCX")

            # 8. Generate filename
            client_part = client_name or variables.get('client_name', 'Client')
            client_part = client_part.replace(' ', '_')
            date_part = datetime.now().strftime('%Y-%m-%d')
            doc_type = template_schema.name.replace(' ', '_')
            final_filename = f"{client_part}_{doc_type}_{date_part}.{output_format}"

            # 9. Upload to Azure Blob
            blob_url = self._upload_to_blob(
                temp_path,
                f"generated/{final_filename}",
                content_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document"
            )

            # 10. Cleanup temp file
            temp_path.unlink()

            result: Dict[str, Any] = {
                'success': True,
                'blob_url': blob_url,
                'filename': final_filename,
                'template_id': template_id,
                'generation_date': datetime.now().isoformat(),
                'variables_used': variables,
            }
            if unknown:
                result['warnings'] = result.get('warnings', [])
                result['warnings'].append(
                    f"Unknown keys ignored (not in template schema): {unknown}"
                )
            if collisions:
                result['warnings'] = result.get('warnings', [])
                for val, keys in collisions.items():
                    result['warnings'].append(
                        f"Fields {keys} share identical value — verify this is intentional."
                    )
            return result

        except Exception as e:
            self.logger.error(f"Document generation failed: {e}", exc_info=True)
            return {
                'success': False,
                'error': str(e)
            }

    def _prepare_context(self, variables: Dict[str, Any], template_schema) -> Dict[str, Any]:
        """
        Prepare rendering context with calculations

        Performs calculations defined in template schema (e.g., totals)
        """
        context = variables.copy()

        # Auto-generate SOW number if not provided
        if 'sow_number' not in context or not context['sow_number']:
            context['sow_number'] = self._generate_sow_number()

        # Set effective_date to today if not provided
        if 'effective_date' not in context or not context['effective_date']:
            context['effective_date'] = datetime.now().strftime('%B %d, %Y')

        # Perform calculations if defined
        if template_schema.calculations:
            # Example: Calculate total_cost from services array
            if 'total_cost' in template_schema.calculations:
                if 'services' in variables:
                    total = sum(
                        s.get('hours', 0) * s.get('hourly_rate', 0)
                        for s in variables['services']
                    )
                    context['total_cost'] = total

            # Calculate total_hours
            if 'total_hours' in template_schema.calculations:
                if 'services' in variables:
                    total_hours = sum(s.get('hours', 0) for s in variables['services'])
                    context['total_hours'] = total_hours

            # Calculate installment amounts (4 equal installments)
            if 'installment_amount' in template_schema.calculations:
                if 'total_cost' in context:
                    context['installment_amount'] = context['total_cost'] / 4

                    # Generate installment schedule
                    context['installments'] = [
                        {
                            'number': i,
                            'schedule': 'Upon Execution' if i == 1 else f'Installment {i}',
                            'percentage': 25,
                            'amount': context['installment_amount']
                        }
                        for i in range(1, 5)
                    ]

        # Add generation metadata
        context['generated_date'] = datetime.now().strftime('%B %d, %Y')

        return context

    def _generate_sow_number(self) -> str:
        """Generate a unique SOW number"""
        # Generate 6-digit number based on timestamp
        timestamp = int(datetime.now().timestamp())
        return str(timestamp)[-6:]

    def _upload_to_blob(self, file_path: Path, blob_name: str, content_type: str) -> str:
        """Upload file to Azure Blob Storage and return URL"""
        try:
            blob_client = self.blob_service.get_blob_client(
                container=self.container_name,
                blob=blob_name
            )

            # Set content settings for inline viewing
            content_settings = ContentSettings(
                content_type=content_type,
                content_disposition='inline'
            )

            # Upload file
            with open(file_path, 'rb') as data:
                blob_client.upload_blob(
                    data,
                    overwrite=True,
                    content_settings=content_settings
                )

            # Return blob URL
            blob_url = blob_client.url
            self.logger.info(f"Uploaded to blob: {blob_url}")

            return blob_url

        except Exception as e:
            self.logger.error(f"Blob upload failed: {e}")
            raise
