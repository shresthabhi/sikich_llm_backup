[< Back to Documentation Hub](../../documentation_guide.md) | [< Back to Core Overview](./directory_map.md)
***

# Core Layer: Document Intelligence & OCR Deep Dive

This document details the high-fidelity document parsing and OCR fallback pipeline. The system prioritizes Azure AI Document Intelligence for structured extraction (tables, layout) and falls back to traditional extraction or OCR when necessary.

## Architecture Overview

The processing pipeline is encapsulated within `MultiFormatProcessor`, which uses a priority-based strategy for PDF documents.

```mermaid
classDiagram
    class MultiFormatProcessor {
        +SUPPORTED_FORMATS dict
        +doc_intelligence_loader DocIntelligenceLoader
        +load_document(file_path, file_type) List~Document~
        -_load_pdf(file_path) List~Document~
        -_load_word(file_path) List~Document~
    }

    class DocIntelligenceLoader {
        +endpoint str
        +key str
        +load_pdf(file_path) List~Document~
        -_clean_page_content(text) str
        -_html_table_to_markdown(match) str
        -_strip_di_metadata(metadata) dict
    }

    class OCRProcessor {
        <<Utility>>
        +needs_ocr(documents, file_size) bool
        +ocr_pdf(file_path) List~Document~
    }

    MultiFormatProcessor --> DocIntelligenceLoader : uses for PDF
    MultiFormatProcessor ..> OCRProcessor : falls back to
```

## PDF Processing Priority

When a PDF is processed via `_load_pdf()`, the following priority chain is executed:

1.  **Azure AI Document Intelligence**: If `doc_intelligence_enabled` is true in settings, the `DocIntelligenceLoader` is called first. It uses the `prebuilt-layout` model to extract text and tables, outputting clean Markdown.
2.  **Unstructured Loader**: If DI is disabled or returns insufficient text (less than 100 characters), the system falls back to the `UnstructuredFileLoader`.
3.  **PyPDF Loader**: If Unstructured fails, `PyPDFLoader` is used as a secondary legacy fallback.
4.  **OCR Fallback**: After traditional extraction (Steps 2 or 3), the system checks if the resulting text is sufficient for the file size via `needs_ocr()`. If it appears to be a scanned document, `ocr_pdf()` is triggered.

## Key Components

### DocIntelligenceLoader

Located in `core/processing/doc_intelligence.py`. It provides high-fidelity extraction that preserves document structure.

| Method | Description |
| :--- | :--- |
| `load_pdf(file_path)` | The main entry point. Orchestrates the Azure SDK call and subsequent cleaning. |
| `_clean_page_content(text)` | Converts raw HTML table tags from the DI output into clean Markdown pipe tables. |
| `_strip_di_metadata(dict)` | Removes verbose layout metadata (coordinates, polygon points, paragraph indices) to keep chunk metadata lean for RAG. |

### OCRProcessor

Located in `core/processing/ocr.py`. It uses `pdf2image` to convert PDF pages to high-DPI images and `pytesseract` to extract text.

| Method | Description |
| :--- | :--- |
| `needs_ocr(docs, size)` | Heuristic: returns True if total characters < 50 per page, or if file > 100KB but text < 200 chars. |
| `ocr_pdf(file_path)` | Performs the actual OCR. This is a heavy operation and is only performed as a last resort. |

## Data Transformation Flow

```mermaid
flowchart TD
    Start([PDF File]) --> DI{DI Enabled?}
    DI -->|"Yes"| DICall[Azure DI SDK\nprebuilt-layout]
    DICall --> DIClean[Clean HTML Tables\nStrip Metadata]
    DIClean --> Success{Success?}
    
    DI -->|"No"| Legacy[Traditional\nExtractors]
    Success -->|"No"| Legacy
    
    Legacy --> OCRCheck{Needs OCR?}
    OCRCheck -->|"Yes"| Tesseract[pdf2image +\npytesseract]
    OCRCheck -->|"No"| End
    
    Tesseract --> End([List of Documents])
    Success -->|"Yes"| End
```

## Implementation Details

- **Table Handling**: Azure Document Intelligence outputs tables in a specific HTML-like format. `DocIntelligenceLoader` uses regex-based transformation to convert these into standard Markdown pipe tables, ensuring they are searchable and legible for the LLM.
- **Metadata Stripping**: DI returns a massive amount of coordinate data (bounding boxes) for every word and paragraph. The `_DI_METADATA_TO_STRIP` set ensures this data doesn't bloat the search index or the LLM's context window.
- **Lazy Imports**: OCR dependencies (`pytesseract`, `pdf2image`) are imported lazily inside `ocr_pdf` to avoid requiring these heavy system-level dependencies on environments that only use Document Intelligence.

***
[< Back to Documentation Hub](../../documentation_guide.md) | [< Back to Core Overview](./directory_map.md)
