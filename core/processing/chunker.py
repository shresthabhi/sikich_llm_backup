"""Two-stage smart chunker: MarkdownHeaderTextSplitter + RecursiveCharacterTextSplitter."""

from typing import List

from langchain_core.documents import Document
from langchain_text_splitters import (
    MarkdownHeaderTextSplitter,
    RecursiveCharacterTextSplitter,
)

from ..utils.logger import setup_logger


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

    def _split_single(self, doc: Document) -> List[Document]:
        """Split a single Document using both stages."""
        try:
            header_chunks = self._header_splitter.split_text(doc.page_content)
        except Exception as e:
            self.logger.debug(f"MarkdownHeaderTextSplitter failed, falling back: {e}")
            return self._char_splitter.split_documents([doc])

        # If no headers found (single chunk with identical text), fall through to char splitter
        if not header_chunks or (
            len(header_chunks) == 1
            and header_chunks[0].page_content.strip() == doc.page_content.strip()
            and len(doc.page_content) <= self.chunk_size
        ):
            return self._char_splitter.split_documents([doc])

        result = []
        for chunk in header_chunks:
            # Merge original doc metadata (file_hash, page, source …) with header metadata
            merged_meta = {**doc.metadata, **chunk.metadata}
            merged_doc = Document(page_content=chunk.page_content, metadata=merged_meta)

            # Stage 2: secondary split for oversized chunks
            if len(chunk.page_content) > self.chunk_size:
                result.extend(self._char_splitter.split_documents([merged_doc]))
            else:
                result.append(merged_doc)

        # Safety net: if all chunks were empty, fall back
        return result if result else self._char_splitter.split_documents([doc])
