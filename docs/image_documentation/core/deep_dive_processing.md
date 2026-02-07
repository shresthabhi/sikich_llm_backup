[< Back to Documentation Hub](../../documentation_guide.md) | [< Back to Core Overview](./directory_map.md)
***

# Core Deep Dive: `processing`

This document provides a detailed breakdown of the `core/processing` directory.

### Tree Diagram

```mermaid
graph TD
    subgraph subgraph_0 ["core/processing"]
        direction LR
        D["deduplication.py"]
        FP["file_processor.py"]
    end;
    style subgraph_0 fill:#ffe8d1,stroke:#333
```

### Architectural Role

The `processing` directory contains the logic for handling the initial, raw processing of incoming files. Its architectural role is to transform unstructured, user-provided files into a structured format that the rest of the system can work with. It sits at the beginning of the ingestion pipeline and is responsible for two key functions: ensuring data uniqueness (deduplication) and handling the complexity of multiple file formats (file processing). This isolates the "messy" work of file handling, providing a clean stream of text and data to the downstream services.

---

### Technical Breakdown

| File | Role |
| :--- | :--- |
| **`deduplication.py`** | This file contains the `DeduplicationService`. Its sole responsibility is to prevent duplicate files from being processed. It does this by calculating a SHA-256 hash of a file's contents and checking if that hash already exists in the `MetadataRepository`. It provides a clear "is duplicate?" check before any expensive processing or storage operations are performed. |
| **`file_processor.py`** | This file contains the `MultiFormatProcessor` class. This is a crucial component that abstracts the complexity of handling different document types (PDF, DOCX, PPTX, etc.). It uses the `unstructured` library and other tools to detect a file's type, extract its text content, and potentially convert unsupported formats. It provides a single `load_document` method that the `IngestService` can call without needing to know the specifics of the file format. |

***
[< Back to Documentation Hub](../../documentation_guide.md) | [< Back to Core Overview](./directory_map.md)
