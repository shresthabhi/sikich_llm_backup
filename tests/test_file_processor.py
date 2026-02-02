"""Tests for core/processing/file_processor.py"""

import pytest
import os
import tempfile
from unittest.mock import patch, MagicMock, Mock
from langchain_core.documents import Document


def test_detect_file_type_pdf():
    """Test file type detection for PDF"""
    from core.processing.file_processor import MultiFormatProcessor

    processor = MultiFormatProcessor()

    file_type = processor.detect_file_type("document.pdf")
    assert file_type == "pdf"

    file_type = processor.detect_file_type("DOCUMENT.PDF")
    assert file_type == "pdf"


def test_detect_file_type_word():
    """Test file type detection for Word documents"""
    from core.processing.file_processor import MultiFormatProcessor

    processor = MultiFormatProcessor()

    assert processor.detect_file_type("document.docx") == "word"
    assert processor.detect_file_type("document.doc") == "word"


def test_detect_file_type_powerpoint():
    """Test file type detection for PowerPoint"""
    from core.processing.file_processor import MultiFormatProcessor

    processor = MultiFormatProcessor()

    assert processor.detect_file_type("presentation.pptx") == "powerpoint"
    assert processor.detect_file_type("presentation.ppt") == "powerpoint"


def test_detect_file_type_excel():
    """Test file type detection for Excel"""
    from core.processing.file_processor import MultiFormatProcessor

    processor = MultiFormatProcessor()

    assert processor.detect_file_type("spreadsheet.xlsx") == "excel"
    assert processor.detect_file_type("spreadsheet.xls") == "excel"


def test_detect_file_type_text():
    """Test file type detection for text files"""
    from core.processing.file_processor import MultiFormatProcessor

    processor = MultiFormatProcessor()

    assert processor.detect_file_type("readme.txt") == "text"
    assert processor.detect_file_type("notes.md") == "text"
    assert processor.detect_file_type("data.csv") == "text"


def test_detect_file_type_image():
    """Test file type detection for images"""
    from core.processing.file_processor import MultiFormatProcessor

    processor = MultiFormatProcessor()

    assert processor.detect_file_type("photo.png") == "image"
    assert processor.detect_file_type("scan.jpg") == "image"
    assert processor.detect_file_type("diagram.jpeg") == "image"


def test_detect_file_type_unsupported():
    """Test file type detection for unsupported formats"""
    from core.processing.file_processor import MultiFormatProcessor

    processor = MultiFormatProcessor()

    # Should return the extension itself
    file_type = processor.detect_file_type("video.mp4")
    assert file_type == ".mp4"


def test_detect_file_type_no_extension():
    """Test file type detection for files without extension"""
    from core.processing.file_processor import MultiFormatProcessor

    processor = MultiFormatProcessor()

    file_type = processor.detect_file_type("README")
    assert file_type == ""


def test_is_supported_pdf():
    """Test is_supported for PDF"""
    from core.processing.file_processor import MultiFormatProcessor

    processor = MultiFormatProcessor()

    assert processor.is_supported("pdf") is True
    assert processor.is_supported(".pdf") is True


def test_is_supported_all_categories():
    """Test is_supported for all supported categories"""
    from core.processing.file_processor import MultiFormatProcessor

    processor = MultiFormatProcessor()

    supported = ["pdf", "word", "powerpoint", "excel", "text", "image"]

    for category in supported:
        assert processor.is_supported(category) is True


def test_is_supported_extensions():
    """Test is_supported for specific extensions"""
    from core.processing.file_processor import MultiFormatProcessor

    processor = MultiFormatProcessor()

    extensions = [".pdf", ".docx", ".pptx", ".xlsx", ".txt", ".png"]

    for ext in extensions:
        assert processor.is_supported(ext) is True


def test_is_supported_unsupported():
    """Test is_supported for unsupported formats"""
    from core.processing.file_processor import MultiFormatProcessor

    processor = MultiFormatProcessor()

    assert processor.is_supported(".mp4") is False
    assert processor.is_supported(".zip") is False
    assert processor.is_supported("video") is False


def test_load_document_pdf_success():
    """Test loading PDF document"""
    from core.processing.file_processor import MultiFormatProcessor

    processor = MultiFormatProcessor()

    mock_docs = [
        Document(page_content="Page 1 content", metadata={"page": 1}),
        Document(page_content="Page 2 content", metadata={"page": 2})
    ]

    with patch('core.processing.file_processor.UnstructuredFileLoader') as mock_loader:
        mock_loader.return_value.load.return_value = mock_docs

        docs = processor.load_document("/path/to/file.pdf", "pdf")

        assert len(docs) == 2
        assert docs[0].page_content == "Page 1 content"


def test_load_document_pdf_fallback():
    """Test PDF loading falls back to PyPDFLoader when UnstructuredLoader fails"""
    from core.processing.file_processor import MultiFormatProcessor

    processor = MultiFormatProcessor()

    mock_docs = [Document(page_content="Fallback content", metadata={})]

    with patch('core.processing.file_processor.UnstructuredFileLoader') as mock_unstructured:
        mock_unstructured.return_value.load.side_effect = Exception("Unstructured failed")

        with patch('core.processing.file_processor.PyPDFLoader') as mock_pypdf:
            mock_pypdf.return_value.load.return_value = mock_docs

            docs = processor.load_document("/path/to/file.pdf", "pdf")

            assert len(docs) == 1
            assert docs[0].page_content == "Fallback content"


def test_load_document_word_success():
    """Test loading Word document"""
    from core.processing.file_processor import MultiFormatProcessor

    processor = MultiFormatProcessor()

    mock_docs = [Document(page_content="Word content", metadata={})]

    with patch('core.processing.file_processor.UnstructuredWordDocumentLoader') as mock_loader:
        mock_loader.return_value.load.return_value = mock_docs

        docs = processor.load_document("/path/to/file.docx", "word")

        assert len(docs) == 1
        assert docs[0].page_content == "Word content"


def test_load_document_word_fallback_table_error():
    """Test Word loading fallback when table parsing fails"""
    from core.processing.file_processor import MultiFormatProcessor

    processor = MultiFormatProcessor()

    with patch('core.processing.file_processor.UnstructuredWordDocumentLoader') as mock_loader:
        # Simulate table parsing error
        mock_loader.return_value.load.side_effect = AttributeError("'_Row' object has no attribute 'grid_cols_before'")

        with patch('core.processing.file_processor.DocxDocument') as mock_docx:
            # Mock document with paragraphs and tables
            mock_doc = MagicMock()
            mock_para = MagicMock()
            mock_para.text = "Test paragraph"
            mock_doc.paragraphs = [mock_para]
            mock_doc.tables = []
            mock_docx.return_value = mock_doc

            docs = processor.load_document("/path/to/file.docx", "word")

            assert len(docs) == 1
            assert "Test paragraph" in docs[0].page_content
            assert docs[0].metadata["loader"] == "python-docx-fallback"


def test_load_document_text_success():
    """Test loading text file"""
    from core.processing.file_processor import MultiFormatProcessor

    processor = MultiFormatProcessor()

    mock_docs = [Document(page_content="Text file content", metadata={})]

    with patch('core.processing.file_processor.TextLoader') as mock_loader:
        mock_loader.return_value.load.return_value = mock_docs

        docs = processor.load_document("/path/to/file.txt", "text")

        assert len(docs) == 1
        assert docs[0].page_content == "Text file content"


def test_load_document_unsupported_type():
    """Test loading unsupported file type raises ValueError"""
    from core.processing.file_processor import MultiFormatProcessor

    processor = MultiFormatProcessor()

    with pytest.raises(ValueError) as exc_info:
        processor.load_document("/path/to/file.mp4", "video")

    assert "Unsupported file type" in str(exc_info.value)


def test_load_document_image_success():
    """Test loading image file"""
    from core.processing.file_processor import MultiFormatProcessor

    processor = MultiFormatProcessor()

    mock_docs = [Document(page_content="OCR extracted text", metadata={})]

    with patch('core.processing.file_processor.UnstructuredImageLoader') as mock_loader:
        mock_loader.return_value.load.return_value = mock_docs

        docs = processor.load_document("/path/to/image.png", "image")

        assert len(docs) == 1
        assert docs[0].page_content == "OCR extracted text"


def test_load_document_powerpoint_success():
    """Test loading PowerPoint file"""
    from core.processing.file_processor import MultiFormatProcessor

    processor = MultiFormatProcessor()

    mock_docs = [Document(page_content="Slide content", metadata={})]

    with patch('core.processing.file_processor.UnstructuredPowerPointLoader') as mock_loader:
        mock_loader.return_value.load.return_value = mock_docs

        docs = processor.load_document("/path/to/presentation.pptx", "powerpoint")

        assert len(docs) == 1


def test_load_document_excel_success():
    """Test loading Excel file"""
    from core.processing.file_processor import MultiFormatProcessor

    processor = MultiFormatProcessor()

    mock_docs = [Document(page_content="Spreadsheet data", metadata={})]

    with patch('core.processing.file_processor.UnstructuredExcelLoader') as mock_loader:
        mock_loader.return_value.load.return_value = mock_docs

        docs = processor.load_document("/path/to/spreadsheet.xlsx", "excel")

        assert len(docs) == 1


def test_convert_to_pdf_not_implemented():
    """Test convert_to_pdf raises NotImplementedError"""
    from core.processing.file_processor import MultiFormatProcessor

    processor = MultiFormatProcessor()

    with pytest.raises(NotImplementedError) as exc_info:
        processor.convert_to_pdf("/path/to/file.docx", "word")

    assert "Auto-conversion" in str(exc_info.value)


def test_supported_formats_structure():
    """Test SUPPORTED_FORMATS class attribute has correct structure"""
    from core.processing.file_processor import MultiFormatProcessor

    assert hasattr(MultiFormatProcessor, 'SUPPORTED_FORMATS')
    formats = MultiFormatProcessor.SUPPORTED_FORMATS

    # Check all expected categories exist
    assert 'pdf' in formats
    assert 'word' in formats
    assert 'powerpoint' in formats
    assert 'excel' in formats
    assert 'text' in formats
    assert 'image' in formats

    # Check formats are lists
    assert isinstance(formats['pdf'], list)
    assert '.pdf' in formats['pdf']
