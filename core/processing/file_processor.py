"""Multi-format file processor for document loading and conversion"""

import os
from typing import List
from langchain_core.documents import Document


class MultiFormatProcessor:
    """Handles loading and conversion of multiple file formats"""

    # Supported file formats
    SUPPORTED_FORMATS = {
        'pdf': ['.pdf'],
        'word': ['.docx', '.doc'],
        'powerpoint': ['.pptx', '.ppt'],
        'excel': ['.xlsx', '.xls'],
        'text': ['.txt', '.md', '.csv'],
        'image': ['.png', '.jpg', '.jpeg', '.tiff', '.bmp']
    }

    def __init__(self, doc_intelligence_loader=None):
        """Initialize file processor.

        Args:
            doc_intelligence_loader: Optional DocIntelligenceLoader instance
                for table-aware PDF extraction. If None, falls back to
                legacy loaders (UnstructuredFileLoader → PyPDFLoader → OCR).
        """
        self.doc_intelligence_loader = doc_intelligence_loader

    def detect_file_type(self, filename: str, file_bytes: bytes = None) -> str:
        """
        Detect file type from filename extension

        Args:
            filename: Name of the file
            file_bytes: Optional file contents for MIME type detection

        Returns:
            File type category ('pdf', 'word', 'excel', etc.) or extension
        """
        # Get extension
        _, ext = os.path.splitext(filename.lower())

        # Find category
        for category, extensions in self.SUPPORTED_FORMATS.items():
            if ext in extensions:
                return category

        # Return raw extension if not in supported categories
        return ext

    def is_supported(self, file_type: str) -> bool:
        """
        Check if file type is supported

        Args:
            file_type: File type or extension

        Returns:
            True if supported, False otherwise
        """
        # Check if it's a category
        if file_type in self.SUPPORTED_FORMATS:
            return True

        # Check if extension is in any category
        for extensions in self.SUPPORTED_FORMATS.values():
            if file_type in extensions:
                return True

        return False

    def load_document(self, file_path: str, file_type: str) -> List[Document]:
        """
        Load document using appropriate loader based on file type

        Args:
            file_path: Path to the file
            file_type: Detected file type

        Returns:
            List of LangChain Document objects
        """
        if file_type == 'pdf' or file_type == '.pdf':
            return self._load_pdf(file_path)
        elif file_type == 'word' or file_type in ['.docx', '.doc']:
            return self._load_word(file_path)
        elif file_type == 'powerpoint' or file_type in ['.pptx', '.ppt']:
            return self._load_powerpoint(file_path)
        elif file_type == 'excel' or file_type in ['.xlsx', '.xls']:
            return self._load_excel(file_path)
        elif file_type == 'text' or file_type in ['.txt', '.md', '.csv']:
            return self._load_text(file_path)
        elif file_type == 'image' or file_type in ['.png', '.jpg', '.jpeg', '.tiff', '.bmp']:
            return self._load_image(file_path)
        else:
            raise ValueError(f"Unsupported file type: {file_type}")

    def _load_pdf(self, file_path: str) -> List[Document]:
        """
        Load PDF document with table-aware extraction.

        Priority chain:
          1. Azure AI Document Intelligence (markdown output, preserves tables)
          2. UnstructuredFileLoader (legacy fallback)
          3. PyPDFLoader (secondary fallback)
          4. OCR via pytesseract (last resort for scanned docs)

        Args:
            file_path: Path to PDF file

        Returns:
            List of Document objects
        """
        # Stage 1: Azure Document Intelligence (table-aware, markdown output)
        if self.doc_intelligence_loader:
            result = self.doc_intelligence_loader.load_pdf(file_path)
            if result:
                return result

        # Stage 2-3: Legacy text extraction
        documents = None
        try:
            from langchain_community.document_loaders import UnstructuredFileLoader
            loader = UnstructuredFileLoader(file_path)
            documents = loader.load()
        except Exception:
            try:
                from langchain_community.document_loaders import PyPDFLoader
                loader = PyPDFLoader(file_path)
                documents = loader.load()
            except Exception:
                documents = []

        # Stage 4: OCR fallback if text extraction yields too little
        file_size = os.path.getsize(file_path) if os.path.exists(file_path) else 0
        try:
            from .ocr import needs_ocr, ocr_pdf
            if needs_ocr(documents or [], file_size):
                ocr_docs = ocr_pdf(file_path)
                if ocr_docs:
                    return ocr_docs
        except ImportError:
            pass  # pdf2image / pytesseract not installed — skip OCR
        except Exception:
            pass  # OCR failed — return whatever we got from normal extraction

        if not documents:
            raise Exception(f"Failed to load PDF: no text extracted and OCR unavailable")

        return documents

    def _load_word(self, file_path: str) -> List[Document]:
        """
        Load Word document with fallback handling.

        Primary path uses UnstructuredWordDocumentLoader (richer element
        parsing). Falls back to python-docx for ANY primary-path failure,
        including:
          - ``unstructured`` not installed (ImportError / ModuleNotFoundError)
          - table parsing bugs ('_Row' object has no attribute 'grid_cols_before')
          - any other Unstructured runtime error

        python-docx (``python-docx`` in requirements) covers paragraph + table
        text and is always available, so a missing/broken ``unstructured`` no
        longer hard-fails ingestion.

        Args:
            file_path: Path to Word file

        Returns:
            List of Document objects

        Raises:
            Exception only if BOTH loaders fail.
        """
        try:
            from langchain_community.document_loaders import UnstructuredWordDocumentLoader
            loader = UnstructuredWordDocumentLoader(file_path)
            documents = loader.load()
            if documents:
                return documents
            # Empty result — fall through to python-docx (some .doc files
            # yield nothing via Unstructured but parse fine with python-docx).
            print(f"Warning: UnstructuredWordDocumentLoader returned no content for {file_path}. Trying python-docx.")
            return self._load_word_with_python_docx(file_path)
        except (ImportError, ModuleNotFoundError) as e:
            # ``unstructured`` (or a transitive dep) is missing — use fallback.
            print(f"Warning: 'unstructured' unavailable ({e}). Using python-docx fallback for {file_path}.")
            return self._load_word_with_python_docx(file_path, primary_error=e)
        except Exception as e:
            # Table parsing bugs and any other Unstructured runtime error.
            print(f"Warning: UnstructuredWordDocumentLoader failed ({type(e).__name__}: {e}). Using python-docx fallback for {file_path}.")
            return self._load_word_with_python_docx(file_path, primary_error=e)

    def _load_word_with_python_docx(self, file_path: str, primary_error: Exception = None) -> List[Document]:
        """
        Fallback Word loader using python-docx for plain text + table extraction.

        Args:
            file_path: Path to .docx file
            primary_error: the exception from the primary loader, for richer
                error reporting if this fallback also fails.

        Returns:
            Single-Document list with concatenated paragraph + table text.

        Raises:
            Exception if python-docx also fails (surfaces both errors).
        """
        try:
            from docx import Document as DocxDocument
            doc = DocxDocument(file_path)

            text_content = []
            for para in doc.paragraphs:
                if para.text.strip():
                    text_content.append(para.text)

            for table in doc.tables:
                for row in table.rows:
                    row_text = []
                    for cell in row.cells:
                        if cell.text.strip():
                            row_text.append(cell.text.strip())
                    if row_text:
                        text_content.append(" | ".join(row_text))

            full_text = "\n\n".join(text_content)

            return [Document(
                page_content=full_text,
                metadata={"source": file_path, "loader": "python-docx-fallback"}
            )]
        except Exception as e2:
            if primary_error is not None:
                raise Exception(
                    f"Failed to load Word document with both loaders. "
                    f"Primary: {primary_error}; python-docx: {e2}"
                )
            raise Exception(f"Failed to load Word document with python-docx: {e2}")

    def _load_powerpoint(self, file_path: str) -> List[Document]:
        """
        Load PowerPoint document

        Args:
            file_path: Path to PowerPoint file

        Returns:
            List of Document objects
        """
        try:
            from langchain_community.document_loaders import UnstructuredPowerPointLoader
            loader = UnstructuredPowerPointLoader(file_path)
            documents = loader.load()
            return documents
        except Exception as e:
            raise Exception(f"Failed to load PowerPoint: {e}")

    def _load_excel(self, file_path: str) -> List[Document]:
        """
        Load Excel document

        Args:
            file_path: Path to Excel file

        Returns:
            List of Document objects
        """
        try:
            from langchain_community.document_loaders import UnstructuredExcelLoader
            loader = UnstructuredExcelLoader(file_path)
            documents = loader.load()
            return documents
        except Exception as e:
            raise Exception(f"Failed to load Excel: {e}")

    def _load_text(self, file_path: str) -> List[Document]:
        """
        Load a text file, tolerant of non-UTF-8 encodings.

        Real-world .txt/.md/.csv files are frequently saved as Windows-1252
        (cp1252) — Word-pasted "smart quotes", em-dashes, etc. produce bytes
        that are invalid UTF-8 and used to hard-fail ingestion at the extract
        step (which left no blob, so retry was impossible either).

        Strategy: try a prioritized list of encodings, then charset
        autodetect, then latin-1 as an always-succeeds last resort (latin-1
        maps every byte 0x00-0xFF, so it never raises — worst case is minor
        mojibake, which still indexes and searches).

        Args:
            file_path: Path to text file

        Returns:
            List of Document objects

        Raises:
            Exception only if every strategy fails (effectively never, since
            latin-1 cannot raise UnicodeDecodeError).
        """
        from langchain_community.document_loaders import TextLoader

        # Ordered: strict UTF-8 first (most files), BOM variant, then the
        # dominant Windows codepage for office documents.
        candidate_encodings = ("utf-8", "utf-8-sig", "cp1252")
        last_err: Exception = None

        for enc in candidate_encodings:
            try:
                docs = TextLoader(file_path, encoding=enc).load()
                if enc != "utf-8":
                    print(f"Loaded text file {file_path} using encoding '{enc}' (non-UTF-8).")
                return docs
            except Exception as e:
                # TextLoader wraps UnicodeDecodeError in RuntimeError, so catch broad.
                last_err = e
                continue

        # charset-normalizer powered autodetect (langchain dependency).
        try:
            docs = TextLoader(file_path, autodetect_encoding=True).load()
            print(f"Loaded text file {file_path} via charset autodetect.")
            return docs
        except Exception as e:
            last_err = e

        # Last resort: latin-1 decodes any byte stream without raising.
        try:
            docs = TextLoader(file_path, encoding="latin-1").load()
            print(f"Loaded text file {file_path} using latin-1 fallback (possible mojibake).")
            return docs
        except Exception as e:
            raise Exception(
                f"Failed to load text file after trying utf-8, cp1252, "
                f"autodetect and latin-1: {e} (last error: {last_err})"
            )

    def _load_image(self, file_path: str) -> List[Document]:
        """
        Load image file using OCR

        Args:
            file_path: Path to image file

        Returns:
            List of Document objects
        """
        try:
            from langchain_community.document_loaders import UnstructuredImageLoader
            loader = UnstructuredImageLoader(file_path)
            documents = loader.load()
            return documents
        except Exception as e:
            raise Exception(f"Failed to load image: {e}")

    def convert_to_pdf(self, file_path: str, file_type: str) -> str:
        """
        Attempt to convert unsupported file to PDF

        Args:
            file_path: Path to the file
            file_type: Detected file type

        Returns:
            Path to converted PDF file
        """
        # This is a placeholder for auto-conversion functionality
        # In a production system, you would use libraries like:
        # - python-docx2pdf for Word to PDF
        # - img2pdf for images to PDF
        # - External APIs like Azure Form Recognizer

        raise NotImplementedError(
            f"Auto-conversion for {file_type} is not yet implemented. "
            f"Please convert the file to PDF manually using Microsoft Office or online tools."
        )
