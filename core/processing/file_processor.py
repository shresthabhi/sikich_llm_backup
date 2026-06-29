"""Multi-format file processor for document loading and conversion.

Unified table-aware parsing: every loader returns markdown-with-tables so the
downstream SmartChunker, entity extraction, and anonymization all consume one
consistent structure.

Routing (see docs/DESIGN-unified-document-parsing.md):
  - DI-eligible (pdf, docx, pptx, html, images) → Azure Document Intelligence
    (markdown + tables), tiered fallback to native structured loaders → OCR.
  - Excel (xlsx/xls)  → pandas/openpyxl → markdown table per sheet, DI fallback.
  - csv               → pandas → markdown table.
  - txt / md          → native text (already clean).
  - legacy .doc/.ppt  → flagged (no pure-python reader; needs re-save to ooxml).
"""

import os
from typing import List
from langchain_core.documents import Document


class MultiFormatProcessor:
    """Handles loading and conversion of multiple file formats."""

    # Supported file formats
    SUPPORTED_FORMATS = {
        'pdf': ['.pdf'],
        'word': ['.docx', '.doc'],
        'powerpoint': ['.pptx', '.ppt'],
        'excel': ['.xlsx', '.xls'],
        'text': ['.txt', '.md', '.csv'],
        'image': ['.png', '.jpg', '.jpeg', '.tiff', '.bmp']
    }

    # Extensions Azure Document Intelligence prebuilt-layout accepts directly.
    DI_ELIGIBLE_EXT = {'.pdf', '.docx', '.pptx', '.html', '.htm',
                       '.png', '.jpg', '.jpeg', '.tiff', '.bmp', '.heif'}

    # Legacy binary formats with no reliable pure-python reader (need re-save).
    LEGACY_BINARY_EXT = {'.doc', '.ppt'}

    def __init__(self, doc_intelligence_loader=None):
        """Initialize file processor.

        Args:
            doc_intelligence_loader: Optional DocIntelligenceLoader instance for
                table-aware extraction. If None, falls back to native loaders.
        """
        self.doc_intelligence_loader = doc_intelligence_loader

    def detect_file_type(self, filename: str, file_bytes: bytes = None) -> str:
        """Detect file type category for an uploaded file.

        Primary: filename extension (from the user's local path). Fallback:
        magic-byte content sniffing via the ``filetype`` lib, so files with a
        missing or wrong extension are still routed correctly.
        """
        _, ext = os.path.splitext(filename.lower())
        for category, extensions in self.SUPPORTED_FORMATS.items():
            if ext in extensions:
                return category

        # Extension unknown/missing — sniff the content's magic bytes.
        if file_bytes:
            sniffed_ext = self._sniff_extension(file_bytes)
            if sniffed_ext:
                for category, extensions in self.SUPPORTED_FORMATS.items():
                    if sniffed_ext in extensions:
                        return category
                return sniffed_ext

        return ext

    @staticmethod
    def _sniff_extension(file_bytes: bytes) -> str:
        """Return a leading-dot extension sniffed from magic bytes, or ''."""
        try:
            import filetype
            kind = filetype.guess(file_bytes)
            if kind and kind.extension:
                return f".{kind.extension}"
        except Exception:
            pass
        return ""

    def is_supported(self, file_type: str) -> bool:
        """Check if file type is supported."""
        if file_type in self.SUPPORTED_FORMATS:
            return True
        for extensions in self.SUPPORTED_FORMATS.values():
            if file_type in extensions:
                return True
        return False

    def load_document(self, file_path: str, file_type: str) -> List[Document]:
        """Load document using the appropriate loader, returning markdown-with-tables.

        Args:
            file_path: Path to the file.
            file_type: Detected file type category or extension.

        Returns:
            List of LangChain Document objects (markdown content).
        """
        ext = os.path.splitext(file_path.lower())[1]

        # Excel: native pandas → markdown per sheet (D2), DI fallback.
        if file_type == 'excel' or ext in ('.xlsx', '.xls'):
            return self._load_excel(file_path)

        # CSV: pandas → markdown table.
        if ext == '.csv':
            return self._load_csv(file_path)

        # Plain text / markdown: native (already clean).
        if file_type == 'text' or ext in ('.txt', '.md'):
            return self._load_text(file_path)

        # Legacy binaries — no pure-python reader.
        if ext in self.LEGACY_BINARY_EXT:
            raise ValueError(
                f"Legacy binary format '{ext}' is not supported. "
                f"Please re-save as .docx/.pptx (or PDF) and re-upload."
            )

        # DI-eligible documents and images → tiered DI → native → OCR.
        if file_type in ('pdf', 'word', 'powerpoint', 'image') or ext in self.DI_ELIGIBLE_EXT:
            return self._load_via_tiers(file_path, file_type, ext)

        raise ValueError(f"Unsupported file type: {file_type}")

    # ------------------------------------------------------------------
    # Tiered loader for DI-eligible formats (D1, D4)
    # ------------------------------------------------------------------

    def _load_via_tiers(self, file_path: str, file_type: str, ext: str) -> List[Document]:
        """DI → native structured → OCR → raise.

        Each tier preserves as much structure (markdown tables) as it can.
        """
        # Tier 1: Azure Document Intelligence (markdown + tables, all formats).
        if self.doc_intelligence_loader:
            result = self.doc_intelligence_loader.load(file_path)
            if result:
                return result

        # Tier 2: native structured loaders (still aim for markdown tables).
        documents: List[Document] = []
        try:
            if file_type == 'word' or ext == '.docx':
                documents = self._load_word_native(file_path)
            elif file_type == 'powerpoint' or ext == '.pptx':
                documents = self._load_powerpoint_native(file_path)
            elif file_type == 'image' or ext in ('.png', '.jpg', '.jpeg', '.tiff', '.bmp', '.heif'):
                documents = self._load_image_native(file_path)
            else:  # pdf / html
                documents = self._load_pdf_native(file_path)
        except Exception:
            documents = []

        # Tier 3: OCR fallback for scanned/low-text PDFs and images.
        file_size = os.path.getsize(file_path) if os.path.exists(file_path) else 0
        try:
            from .ocr import needs_ocr, ocr_pdf
            if (ext == '.pdf' or file_type == 'pdf') and needs_ocr(documents or [], file_size):
                ocr_docs = ocr_pdf(file_path)
                if ocr_docs:
                    return ocr_docs
        except ImportError:
            pass
        except Exception:
            pass

        if not documents:
            raise Exception(f"Failed to load {ext or file_type}: no text extracted and OCR unavailable")
        return documents

    # ------------------------------------------------------------------
    # Native structured loaders (fallback tier)
    # ------------------------------------------------------------------

    def _load_pdf_native(self, file_path: str) -> List[Document]:
        """PDF via Unstructured → PyPDF (fallback tier when DI unavailable)."""
        try:
            from langchain_community.document_loaders import UnstructuredFileLoader
            return UnstructuredFileLoader(file_path).load()
        except Exception:
            from langchain_community.document_loaders import PyPDFLoader
            return PyPDFLoader(file_path).load()

    def _load_word_native(self, file_path: str) -> List[Document]:
        """Word via python-docx, emitting markdown pipe tables for embedded tables."""
        from docx import Document as DocxDocument
        doc = DocxDocument(file_path)

        parts: List[str] = []
        for para in doc.paragraphs:
            if para.text.strip():
                parts.append(para.text)

        for table in doc.tables:
            md = self._docx_table_to_markdown(table)
            if md:
                parts.append(md)

        full_text = "\n\n".join(parts)
        return [Document(
            page_content=full_text,
            metadata={"source": file_path, "loader": "python-docx"},
        )]

    @staticmethod
    def _docx_table_to_markdown(table) -> str:
        """Convert a python-docx table to a markdown pipe table (with separator row)."""
        rows = []
        for row in table.rows:
            cells = [c.text.strip().replace("\n", " ") for c in row.cells]
            rows.append(cells)
        if not rows:
            return ""
        header = rows[0]
        md = ["| " + " | ".join(header) + " |",
              "| " + " | ".join(["---"] * len(header)) + " |"]
        for r in rows[1:]:
            # pad/truncate to header width so the table stays rectangular
            r = (r + [""] * len(header))[:len(header)]
            md.append("| " + " | ".join(r) + " |")
        return "\n".join(md)

    def _load_powerpoint_native(self, file_path: str) -> List[Document]:
        """PowerPoint via python-pptx (text + table markdown)."""
        from pptx import Presentation
        prs = Presentation(file_path)
        parts: List[str] = []
        for i, slide in enumerate(prs.slides, 1):
            parts.append(f"## Slide {i}")
            for shape in slide.shapes:
                if shape.has_text_frame and shape.text_frame.text.strip():
                    parts.append(shape.text_frame.text)
                if shape.has_table:
                    md = self._pptx_table_to_markdown(shape.table)
                    if md:
                        parts.append(md)
        return [Document(
            page_content="\n\n".join(parts),
            metadata={"source": file_path, "loader": "python-pptx"},
        )]

    @staticmethod
    def _pptx_table_to_markdown(table) -> str:
        rows = []
        for row in table.rows:
            rows.append([c.text.strip().replace("\n", " ") for c in row.cells])
        if not rows:
            return ""
        header = rows[0]
        md = ["| " + " | ".join(header) + " |",
              "| " + " | ".join(["---"] * len(header)) + " |"]
        for r in rows[1:]:
            r = (r + [""] * len(header))[:len(header)]
            md.append("| " + " | ".join(r) + " |")
        return "\n".join(md)

    def _load_image_native(self, file_path: str) -> List[Document]:
        """Image via Unstructured/OCR (fallback tier)."""
        from langchain_community.document_loaders import UnstructuredImageLoader
        return UnstructuredImageLoader(file_path).load()

    # ------------------------------------------------------------------
    # Excel + CSV → markdown (D2)
    # ------------------------------------------------------------------

    def _load_excel(self, file_path: str) -> List[Document]:
        """Excel → one markdown table per sheet (sheet name as H2 header).

        Falls back to Document Intelligence if pandas mangles a merged-cell /
        doc-in-cells layout, or to UnstructuredExcelLoader if pandas is missing.
        """
        try:
            import pandas as pd
            sheets = pd.read_excel(file_path, sheet_name=None, header=0, dtype=str)
            parts: List[str] = []
            for name, df in sheets.items():
                df = df.fillna("")
                if df.empty:
                    continue
                parts.append(f"## {name}")
                parts.append(df.to_markdown(index=False))
            full = "\n\n".join(parts).strip()
            if full:
                return [Document(
                    page_content=full,
                    metadata={"source": file_path, "loader": "pandas-excel"},
                )]
            # Empty parse — likely merged-cell/doc-in-cells; try DI.
        except Exception:
            pass

        # DI fallback for complex layout.
        if self.doc_intelligence_loader:
            result = self.doc_intelligence_loader.load(file_path)
            if result:
                return result

        # Last resort: Unstructured.
        try:
            from langchain_community.document_loaders import UnstructuredExcelLoader
            return UnstructuredExcelLoader(file_path).load()
        except Exception as e:
            raise Exception(f"Failed to load Excel: {e}")

    def _load_csv(self, file_path: str) -> List[Document]:
        """CSV → markdown table via pandas (tolerant of ragged rows)."""
        try:
            import pandas as pd
            df = pd.read_csv(file_path, dtype=str, keep_default_na=False,
                             on_bad_lines="skip", engine="python")
            return [Document(
                page_content=df.to_markdown(index=False),
                metadata={"source": file_path, "loader": "pandas-csv"},
            )]
        except Exception:
            # Fall back to plain text so ingestion never hard-fails on a CSV.
            return self._load_text(file_path)

    # ------------------------------------------------------------------
    # Plain text (encoding-robust)
    # ------------------------------------------------------------------

    def _load_text(self, file_path: str) -> List[Document]:
        """Load a text file, tolerant of non-UTF-8 encodings.

        Tries a prioritized encoding list, then charset autodetect, then
        latin-1 (which never raises) as an always-succeeds last resort.
        """
        from langchain_community.document_loaders import TextLoader

        candidate_encodings = ("utf-8", "utf-8-sig", "cp1252")
        last_err: Exception = None

        for enc in candidate_encodings:
            try:
                docs = TextLoader(file_path, encoding=enc).load()
                if enc != "utf-8":
                    print(f"Loaded text file {file_path} using encoding '{enc}' (non-UTF-8).")
                return docs
            except Exception as e:
                last_err = e
                continue

        try:
            docs = TextLoader(file_path, autodetect_encoding=True).load()
            print(f"Loaded text file {file_path} via charset autodetect.")
            return docs
        except Exception as e:
            last_err = e

        try:
            docs = TextLoader(file_path, encoding="latin-1").load()
            print(f"Loaded text file {file_path} using latin-1 fallback (possible mojibake).")
            return docs
        except Exception as e:
            raise Exception(
                f"Failed to load text file after trying utf-8, cp1252, "
                f"autodetect and latin-1: {e} (last error: {last_err})"
            )

    def convert_to_pdf(self, file_path: str, file_type: str) -> str:
        """Placeholder for auto-conversion of unsupported files."""
        raise NotImplementedError(
            f"Auto-conversion for {file_type} is not yet implemented. "
            f"Please convert the file to PDF manually."
        )
