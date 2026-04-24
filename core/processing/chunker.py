"""Two-stage smart chunker: MarkdownHeaderTextSplitter + RecursiveCharacterTextSplitter.

Table-aware: markdown tables are detected, extracted as atomic units, and
never split mid-row by the character splitter.
"""

import re
from typing import Dict, List, Tuple

from langchain_core.documents import Document
from langchain_text_splitters import (
    MarkdownHeaderTextSplitter,
    RecursiveCharacterTextSplitter,
)

from ..utils.logger import setup_logger

# Matches a markdown table: header row, separator row (|---|), and 1+ data rows
_TABLE_RE = re.compile(
    r'(\|[^\n]+\|\n\|[-:| ]+\|\n(?:\|[^\n]+\|\n?)+)',
    re.MULTILINE,
)


class SmartChunker:
    """
    Two-stage chunker that preserves document structure for markdown/docx/text:

    Stage 1 — MarkdownHeaderTextSplitter:
      Splits on #, ##, ### boundaries. Header text is kept in the chunk and
      also propagated as metadata keys (H1, H2, H3) so downstream retrieval
      can filter or boost by section.

    Stage 2 — RecursiveCharacterTextSplitter:
      Any chunk still larger than chunk_size after Stage 1 is split again.
      Chunks that had no markdown headers pass directly through Stage 2.

    Table preservation:
      Markdown tables (from Azure Document Intelligence) are extracted before
      splitting, replaced with placeholders, and re-inserted afterwards so
      they are never split mid-row.

    The interface is identical to RecursiveCharacterTextSplitter so it can be
    used as a drop-in replacement anywhere text_splitter.split_documents() is called.
    """

    HEADER_SPLITS = [("#", "H1"), ("##", "H2"), ("###", "H3")]

    def __init__(self, chunk_size: int = 1000, chunk_overlap: int = 150):
        self.chunk_size = chunk_size
        self.chunk_overlap = chunk_overlap
        self._header_splitter = MarkdownHeaderTextSplitter(
            headers_to_split_on=self.HEADER_SPLITS,
            strip_headers=False,
        )
        self._char_splitter = RecursiveCharacterTextSplitter(
            chunk_size=chunk_size,
            chunk_overlap=chunk_overlap,
        )
        self.logger = setup_logger("smart_chunker")

    def split_documents(self, documents: List[Document]) -> List[Document]:
        """Split a list of documents. Mirrors RecursiveCharacterTextSplitter API."""
        result = []
        for doc in documents:
            result.extend(self._split_single(doc))
        return result

    # ------------------------------------------------------------------
    # Private helpers
    # ------------------------------------------------------------------

    def _extract_tables(self, text: str) -> Tuple[Dict[str, str], str]:
        """Extract markdown tables from text, replacing them with placeholders.

        Returns:
            (dict of placeholder → table_text, modified text with placeholders)
        """
        tables: Dict[str, str] = {}
        counter = 0

        def _replace(match: re.Match) -> str:
            nonlocal counter
            placeholder = f"__TABLE_{counter}__"
            tables[placeholder] = match.group(0)
            counter += 1
            return placeholder

        processed = _TABLE_RE.sub(_replace, text)
        return tables, processed

    def _split_single(self, doc: Document) -> List[Document]:
        """Split a single Document using both stages, preserving tables."""
        text = doc.page_content
        tables, processed_text = self._extract_tables(text)

        # If tables were found, split the non-table text and re-insert tables
        if tables:
            return self._split_with_tables(doc, tables, processed_text)

        # No tables — use the existing header + char split logic
        return self._split_text_only(doc)

    def _split_with_tables(
        self, doc: Document, tables: Dict[str, str], processed_text: str
    ) -> List[Document]:
        """Split text that had tables extracted, then re-insert them."""
        # Split the placeholder-bearing text normally
        temp_doc = Document(page_content=processed_text, metadata=doc.metadata)
        chunks = self._split_text_only(temp_doc)

        # Re-insert table content into chunks that contain placeholders
        result: List[Document] = []
        claimed: set = set()

        for chunk in chunks:
            content = chunk.page_content
            for placeholder, table_text in tables.items():
                if placeholder in content:
                    content = content.replace(placeholder, table_text)
                    claimed.add(placeholder)
            result.append(Document(page_content=content, metadata=chunk.metadata))

        # Any table not claimed by a chunk becomes its own standalone chunk
        for placeholder, table_text in tables.items():
            if placeholder not in claimed:
                result.append(Document(
                    page_content=table_text,
                    metadata={**doc.metadata, "chunk_type": "table"},
                ))

        return result if result else self._char_splitter.split_documents([doc])

    def _split_text_only(self, doc: Document) -> List[Document]:
        """Original two-stage split logic (no table handling)."""
        try:
            header_chunks = self._header_splitter.split_text(doc.page_content)
        except Exception as e:
            self.logger.debug(f"MarkdownHeaderTextSplitter failed, falling back: {e}")
            return self._char_splitter.split_documents([doc])

        # If no headers found, fall through to char splitter
        if not header_chunks or (
            len(header_chunks) == 1
            and header_chunks[0].page_content.strip() == doc.page_content.strip()
            and len(doc.page_content) <= self.chunk_size
        ):
            return self._char_splitter.split_documents([doc])

        result = []
        for chunk in header_chunks:
            merged_meta = {**doc.metadata, **chunk.metadata}
            merged_doc = Document(page_content=chunk.page_content, metadata=merged_meta)

            if len(chunk.page_content) > self.chunk_size:
                result.extend(self._char_splitter.split_documents([merged_doc]))
            else:
                result.append(merged_doc)

        return result if result else self._char_splitter.split_documents([doc])
