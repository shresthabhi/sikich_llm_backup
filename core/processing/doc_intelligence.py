"""Azure AI Document Intelligence loader for table-aware PDF extraction.

Wraps the Azure DI SDK behind a simple interface so callers don't handle
credentials or SDK details. Created once by the orchestrator and injected
into MultiFormatProcessor.
"""

import re
from typing import List, Optional

from langchain_core.documents import Document

from ..utils.logger import setup_logger

# DI metadata keys that are layout/coordinate data — not needed for RAG
_DI_METADATA_TO_STRIP = {
    "pages", "paragraphs", "tables", "figures", "sections",
    "content", "contentFormat", "stringIndexType",
}

# HTML table → markdown pipe table conversion
_HTML_TABLE_RE = re.compile(r"<table>(.*?)</table>", re.DOTALL)
_HTML_ROW_RE = re.compile(r"<tr>(.*?)</tr>", re.DOTALL)
_HTML_HEADER_CELL_RE = re.compile(r"<th>(.*?)</th>", re.DOTALL)
_HTML_CELL_RE = re.compile(r"<td>(.*?)</td>", re.DOTALL)

# HTML artifacts to strip
_HTML_COMMENT_RE = re.compile(r"<!--.*?-->", re.DOTALL)
_FIGURE_RE = re.compile(r"<figure>.*?</figure>", re.DOTALL)
_CAPTION_RE = re.compile(r"<caption>.*?</caption>", re.DOTALL)


def _html_table_to_markdown(match: re.Match) -> str:
    """Convert a single <table>...</table> to a markdown pipe table."""
    table_html = match.group(1)
    rows = _HTML_ROW_RE.findall(table_html)
    if not rows:
        return match.group(0)  # return original if parsing fails

    md_rows: list[str] = []
    for i, row_html in enumerate(rows):
        # Extract header cells or data cells
        headers = _HTML_HEADER_CELL_RE.findall(row_html)
        cells = _HTML_CELL_RE.findall(row_html)

        values = headers if headers else cells
        # Clean whitespace within each cell
        values = [re.sub(r"\s+", " ", v).strip() for v in values]

        md_rows.append("| " + " | ".join(values) + " |")

        # Add separator after header row
        if i == 0 and headers:
            md_rows.append("| " + " | ".join(["---"] * len(values)) + " |")

    return "\n".join(md_rows)


def _clean_page_content(text: str) -> str:
    """Convert HTML tables to markdown and strip DI HTML artifacts."""
    text = _HTML_TABLE_RE.sub(_html_table_to_markdown, text)
    text = _HTML_COMMENT_RE.sub("", text)
    text = _FIGURE_RE.sub("", text)
    text = _CAPTION_RE.sub("", text)
    # Clean up excessive blank lines left by removed elements
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def _strip_di_metadata(metadata: dict) -> dict:
    """Remove bloated DI layout metadata, keep only useful fields."""
    return {k: v for k, v in metadata.items() if k not in _DI_METADATA_TO_STRIP}


class DocIntelligenceLoader:
    """Thin wrapper around Azure AI Document Intelligence.

    Extracts text and tables from PDFs as markdown, preserving table structure.
    """

    def __init__(self, endpoint: str, key: str):
        self.endpoint = endpoint
        self.key = key
        self.logger = setup_logger("doc_intelligence")

    def load(self, file_path: str) -> Optional[List[Document]]:
        """Extract text + tables from any DI-eligible file using Azure Document Intelligence.

        ``prebuilt-layout`` accepts PDF, DOCX, XLSX, PPTX, HTML and images —
        not just PDF — so this is format-agnostic.

        Returns cleaned documents with:
        - HTML tables converted to markdown pipe tables
        - HTML comments/figures/captions stripped
        - Bloated DI metadata (pages, paragraphs, etc.) removed

        Args:
            file_path: Path to the file on disk.

        Returns:
            List of LangChain Document objects with markdown content,
            or None if extraction fails or yields too little text.
        """
        try:
            from langchain_community.document_loaders import AzureAIDocumentIntelligenceLoader

            loader = AzureAIDocumentIntelligenceLoader(
                file_path=file_path,
                api_endpoint=self.endpoint,
                api_key=self.key,
                api_model="prebuilt-layout",
                mode="markdown",
            )
            documents = loader.load()

            # Sanity check — reject if almost no text came back
            total_chars = sum(len(d.page_content.strip()) for d in documents)
            if total_chars < 100:
                self.logger.warning(
                    f"Document Intelligence returned only {total_chars} chars "
                    f"for {file_path}, falling back"
                )
                return None

            # Clean each document: convert HTML tables, strip artifacts and metadata
            for doc in documents:
                doc.page_content = _clean_page_content(doc.page_content)
                doc.metadata = _strip_di_metadata(doc.metadata)
                doc.metadata["loader"] = "azure_doc_intelligence"

            clean_chars = sum(len(d.page_content) for d in documents)
            self.logger.info(
                f"Document Intelligence extracted {clean_chars} chars "
                f"from {len(documents)} page(s): {file_path}"
            )
            return documents

        except Exception as e:
            self.logger.warning(f"Document Intelligence failed for {file_path}: {e}")
            return None

    # Back-compat alias — older callers used load_pdf(); load() is format-agnostic.
    def load_pdf(self, file_path: str) -> Optional[List[Document]]:
        return self.load(file_path)
