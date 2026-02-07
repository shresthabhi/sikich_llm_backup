[< Back to Documentation Hub](../../documentation_guide.md) | [< Back to Core Overview](./directory_map.md)
***

# Core Logic Diagram: EnhancedAzureRAGOrchestrator

This diagram details the structure of the main orchestrator class, which acts as the primary facade and initializer for the core application logic.

```mermaid
classDiagram
    direction LR
    
    class EnhancedAzureRAGOrchestrator {
        <<Facade>>
        +Settings settings
        +LLMProvider llm_provider
        +AzureSearch vector_store
        +BlobServiceClient blob_service
        +IngestService ingest_service
        +QueryService query_service
        +FileService file_service
        +ReprocessingService reprocessing_service
        +DocumentService document_service
        +GraphRepository graph_repo
        
        +__init__() void
        +ingest_and_index(files, tags) dict
        +ask(query) tuple
        +ask_agent(query, history) tuple
        +delete_file(file_hash) bool
        +list_files(tags) list
        +update_file_tags(file_hash, tags) bool
        +search_files(...) dict
        +generate_document_url(file_hash) str
    }

    class IngestService {
        <<Service>>
    }
    class QueryService {
        <<Service>>
    }
    class FileService {
        <<Service>>
    }
    class ReprocessingService {
        <<Service>>
    }
    class DocumentService {
        <<Service>>
    }

    EnhancedAzureRAGOrchestrator o-- IngestService : delegates to
    EnhancedAzureRAGOrchestrator o-- QueryService : delegates to
    EnhancedAzureRAGOrchestrator o-- FileService : delegates to
    EnhancedAzureRAGOrchestrator o-- ReprocessingService : delegates to
    EnhancedAzureRAGOrchestrator o-- DocumentService : delegates to

```

### Class Description

The `EnhancedAzureRAGOrchestrator` is the main entry point for the `core` layer. It follows the **Facade** design pattern.

-   **Initialization (`__init__`)**: Its primary role during initialization is to be a "composition root." It creates instances of all necessary components:
    -   Loads settings (`Settings`).
    -   Initializes clients for external systems (`LLMProvider`, `AzureSearch`, `BlobServiceClient`).
    -   Instantiates all repositories (`MetadataRepository`, `BlobRepository`, etc.).
    -   Instantiates all services (`IngestService`, `QueryService`, etc.), injecting the repositories and clients as dependencies.

-   **Public Methods (The Facade)**: The class exposes a clean, high-level API of the system's capabilities. Each public method is a simple pass-through call that delegates the actual work to the appropriate service instance. For example, `orchestrator.ask(query)` simply calls `query_service.ask(query)`. This design hides the internal complexity and dependencies from the consumer of the orchestrator (which is typically the `api` layer).

***
[< Back to Documentation Hub](../../documentation_guide.md) | [< Back to Core Overview](./directory_map.md)
