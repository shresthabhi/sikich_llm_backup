"""Document generation package for creating client documents from templates"""

from .template_manager import TemplateManager, TemplateSchema, TemplateVariable
from .document_generator import DocumentGenerator

__all__ = [
    'TemplateManager',
    'TemplateSchema',
    'TemplateVariable',
    'DocumentGenerator'
]
