"""OCR fallback for scanned/image-based PDFs.

Uses pdf2image + pytesseract to extract text when normal PDF text extraction fails.
This module is only imported when needed (lazy) — no dependency burden on normal flow.
"""

import os
import tempfile
from typing import List

from langchain_core.documents import Document


# Minimum chars-per-page to consider extraction "good enough"
MIN_CHARS_PER_PAGE = 50


def needs_ocr(documents: List[Document], file_size_bytes: int = 0) -> bool:
    """Check if extracted documents have too little text for the file size.

    Args:
        documents: Documents returned by the normal PDF loader.
        file_size_bytes: Original file size (0 to skip size check).

    Returns:
        True if OCR should be attempted.
    """
    total_chars = sum(len(d.page_content.strip()) for d in documents)
    num_pages = max(len(documents), 1)

    # If we got very little text overall
    if total_chars < MIN_CHARS_PER_PAGE * num_pages:
        return True

    # Large file but almost no text — likely scanned
    if file_size_bytes > 100_000 and total_chars < 200:
        return True

    return False


def ocr_pdf(file_path: str) -> List[Document]:
    """Extract text from a PDF using OCR (pdf2image + pytesseract).

    Args:
        file_path: Path to the PDF file.

    Returns:
        List of LangChain Document objects (one per page).

    Raises:
        ImportError: If pdf2image or pytesseract are not installed.
        Exception: If OCR processing fails.
    """
    from pdf2image import convert_from_path
    import pytesseract

    images = convert_from_path(file_path, dpi=300)

    documents = []
    for i, image in enumerate(images):
        text = pytesseract.image_to_string(image)
        if text.strip():
            documents.append(Document(
                page_content=text,
                metadata={
                    "source": file_path,
                    "page": i + 1,
                    "loader": "ocr_pytesseract",
                },
            ))

    return documents
