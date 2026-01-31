"""Service for document generation operations"""

from typing import Dict, Optional
import hashlib

from .base_service import BaseService
from ..repositories import MetadataRepository


class DocumentService(BaseService):
    """
    Handles document generation and metadata storage.

    Responsibilities:
    - Coordinate document generation
    - Store generated document metadata
    - Manage document templates
    """

    def __init__(
        self,
        metadata_repo: MetadataRepository,
        template_manager=None,
        document_generator=None
    ):
        """
        Initialize document service with dependencies.

        Args:
            metadata_repo: Repository for file metadata operations
            template_manager: Template manager instance (optional)
            document_generator: Document generator instance (optional)
        """
        super().__init__("document_service")

        self.metadata_repo = metadata_repo
        self.template_manager = template_manager
        self.document_generator = document_generator

        if template_manager and document_generator:
            self.logger.info("Document generation system initialized")
        else:
            self.logger.warning("Document generation system not fully initialized")

    def store_generated_document_metadata(self, generation_result: Dict) -> None:
        """
        Store metadata for a generated document.

        Args:
            generation_result: Result dictionary from document_generator.generate()
        """
        self._log_operation_start(
            "store_metadata",
            filename=generation_result.get('filename', 'unknown')
        )

        try:
            # Create unique ID for generated document
            doc_id = hashlib.sha256(
                f"{generation_result['filename']}{generation_result['generation_date']}".encode()
            ).hexdigest()

            # Store in Azure Table Storage
            metadata = {
                'file_hash': doc_id,  # Using doc_id as partition key
                'original_filename': generation_result['filename'],
                'document_id': doc_id,
                'template_id': generation_result['template_id'],
                'blob_name': f"generated/{generation_result['filename']}",
                'file_size': 0,  # TODO: Get actual file size
                'file_type': 'docx',
                'upload_timestamp': generation_result['generation_date'],
                'generation_date': generation_result['generation_date'],
                'client_name': generation_result.get('variables_used', {}).get('client_name', 'Unknown'),
                'document_type': 'generated',
                'variables_used': str(generation_result.get('variables_used', {})),
                'status': 'generated',
                'tags': ['generated'],
                'chunk_ids': []  # Generated documents are not indexed in vector store
            }

            self.metadata_repo.save(metadata)

            self.logger.info(f"Stored metadata for generated document: {doc_id}")
            self._log_operation_end("store_metadata", success=True, doc_id=doc_id[:16])

        except Exception as e:
            self.logger.error(f"Failed to store generated document metadata: {e}")
            raise self._handle_error("store_metadata", e)

    def list_templates(self) -> Optional[Dict]:
        """
        List all available document templates.

        Returns:
            Dictionary with template information or None if not initialized
        """
        if not self.template_manager:
            self.logger.warning("Template manager not initialized")
            return None

        try:
            templates = self.template_manager.list_templates()
            return {
                'templates': templates,
                'count': len(templates)
            }

        except Exception as e:
            raise self._handle_error("list_templates", e)

    def generate_document(
        self,
        template_id: str,
        variables: Dict,
        output_format: str = "docx"
    ) -> Dict:
        """
        Generate a new document from a template.

        Args:
            template_id: ID of the template to use
            variables: Dictionary of template variables
            output_format: Output format (docx or pdf)

        Returns:
            Generation result dictionary
        """
        if not self.document_generator:
            return {'error': 'Document generation system not initialized'}

        self._log_operation_start(
            "generate_document",
            template_id=template_id,
            output_format=output_format
        )

        try:
            result = self.document_generator.generate(
                template_id=template_id,
                variables=variables,
                output_format=output_format,
                client_name=variables.get('client_name')
            )

            if result['success']:
                # Store metadata
                self.store_generated_document_metadata(result)

            self._log_operation_end("generate_document", success=result['success'])

            return result

        except Exception as e:
            raise self._handle_error("generate_document", e, template_id=template_id)
