"""Azure AI Document Intelligence loader for table-aware PDF extraction.

Wraps the Azure DI SDK behind a simple interface so callers don't handle
credentials or SDK details. Created once by the orchestrator and injected
into MultiFormatProcessor.
"""

from typing import List, Optional

from langchain_core.documents import Document

from ..utils.logger import setup_logger


class DocIntelligenceLoader:
    """Thin wrapper around Azure AI Document Intelligence.

    Extracts text and tables from PDFs as markdown, preserving table structure.
    """

    def __init__(self, endpoint: str, key: str):
        self.endpoint = endpoint
        self.key = key
        self.logger = setup_logger("doc_intelligence")

    def load_pdf(self, file_path: str) -> Optional[List[Document]]:
        """Extract text + tables from a PDF using Azure Document Intelligence.

        Args:
            file_path: Path to the PDF file on disk.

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

            # Tag every document so downstream can identify the loader
            for doc in documents:
                doc.metadata["loader"] = "azure_doc_intelligence"

            self.logger.info(
                f"Document Intelligence extracted {total_chars} chars "
                f"from {len(documents)} page(s): {file_path}"
            )
            return documents

        except Exception as e:
            self.logger.warning(f"Document Intelligence failed for {file_path}: {e}")
            return None
