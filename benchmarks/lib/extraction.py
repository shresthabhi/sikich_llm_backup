"""Document text extraction using the app's MultiFormatProcessor."""


def extract_text(file_path: str, file_processor) -> str:
    """Load a document and return its concatenated page text."""
    file_type = file_processor.detect_file_type(file_path)
    documents = file_processor.load_document(file_path, file_type)
    return "\n".join(doc.page_content for doc in documents)
