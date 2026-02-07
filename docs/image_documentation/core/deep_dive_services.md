[< Back to Documentation Hub](../../documentation_guide.md) | [< Back to Core Overview](./directory_map.md)
***

# Core Deep Dive: `services`

This document provides a detailed breakdown of the `core/services` directory.

### Tree Diagram

```mermaid
graph TD
    subgraph subgraph_0 ["core/services"]
        direction LR
        BS["base_service.py"]
        IS["ingest_service.py"]
        QS["query_service.py"]
        FS["file_service.py"]
        RS["reprocessing_service.py"]
        DS["document_service.py"]
    end;
    style subgraph_0 fill:#ffe8d1,stroke:#333
```

### Architectural Role

The `services` directory represents the **Service Layer** of the application. It contains the core business logic. Each service is a cohesive unit responsible for a specific domain of functionality (e.g., ingestion, querying). The architectural role of this layer is to orchestrate operations, enforce business rules, and coordinate between the data layer (repositories) and other components like the LLM provider. It acts as the "brain" of the application, providing a clean API of high-level operations (like `ingest_and_index` or `ask_agent`) that the `orchestrator` and the API layer can call without needing to know the implementation details. This separation of concerns makes the business logic reusable, testable, and independent of the delivery mechanism (e.g., API vs. CLI).

---

### Technical Breakdown

| File | Role |
| :--- | :--- |
| **`base_service.py`** | Provides a `BaseService` class that other services can inherit from. This base class likely includes common functionalities such as standardized logging and error handling, ensuring consistency across all services. |
| **`ingest_service.py`** | Orchestrates the entire file ingestion pipeline. It coordinates the `DeduplicationService`, `MultiFormatProcessor`, `BlobRepository`, and `MetadataRepository` to process, store, index, and enrich new files. |
| **`query_service.py`** | Handles all aspects of answering user questions. It uses the vector store for semantic search, the `LLMProvider` for generating answers, and the repositories for retrieving source metadata. It also contains the logic for invoking the more complex `RAGAgent`. |
| **`file_service.py`** | Contains the business logic for managing existing files. This includes listing files with filters, updating tags, and performing a complete, multi-step deletion of a file across all its storage locations (vector store, blob storage, and table storage). |
| **`reprocessing_service.py`** | Implements the logic for reprocessing existing documents. It queries the `MetadataRepository` to find candidates and then calls internal methods on the `IngestService` to re-run specific enrichment steps (like summarization) on them. |
| **`document_service.py`** | Manages the business logic related to the document generation feature. It coordinates with the `TemplateManager` and `DocumentGenerator` to create a new file and then uses the `MetadataRepository` to save a record of the generated document. |

***
[< Back to Documentation Hub](../../documentation_guide.md) | [< Back to Core Overview](./directory_map.md)
