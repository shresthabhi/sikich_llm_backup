"""Processing modules for document loading and deduplication"""

from .file_processor import MultiFormatProcessor
from .deduplication import DeduplicationService

__all__ = ['MultiFormatProcessor', 'DeduplicationService']
