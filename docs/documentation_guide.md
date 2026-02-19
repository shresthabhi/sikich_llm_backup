# Sikich Assistant - Visual Documentation Hub

Welcome to the central index for the visual documentation of the Sikich Assistant project. This guide provides a structured overview of the generated diagrams and architectural documents.

## 1. Top-Level Architecture

These diagrams provide a high-level overview of the entire system and its core workflows.

-   **[System Architecture (C4-Style)](./image_documentation/architecture/system_architecture.md)**: A high-level view of the main components (Frontend, API, Core) and their interactions with external Azure services.

### Core Use-Case Flows

-   **[Chat/Messaging Flow](./image_documentation/use-cases/chat_flow.md)**: Sequence diagram detailing how a user's question is processed by the RAG pipeline.
-   **[File Upload Flow](./image_documentation/use-cases/file_upload_flow.md)**: Sequence diagram showing the end-to-end process of ingesting a new document.
-   **[Data Reprocessing Flow](./image_documentation/use-cases/reprocessing_flow.md)**: Sequence diagram illustrating how existing documents are re-processed for metadata enrichment.
-   **[Analysis of Document Triggers](./image_documentation/use-cases/document_triggers_analysis.md)**: An explanation of why a separate trigger diagram is not applicable to the current synchronous architecture.

---

## 2. Module-Level Deep Dives

Explore the detailed architecture of each major application layer.

### [Core Layer Documentation](./image_documentation/core/directory_map.md)

The `core` layer contains the heart of the application's business logic.

-   **[Directory Map](./image_documentation/core/directory_map.md)**: A visual map of all files and folders in the `core` layer.
-   **[Internal Dependency Graph](./image_documentation/core/internal_dependencies.md)**: Shows how the services, repositories, and other components are wired together.
-   **Sub-folder Deep Dives**:
    -   [Agent](./image_documentation/core/deep_dive_agent.md)
    -   [Config](./image_documentation/core/deep_dive_config.md)
    -   [Document Generation](./image_documentation/core/deep_dive_document_generation.md)
    -   [LLM](./image_documentation/core/deep_dive_llm.md)
    -   [Models](./image_documentation/core/deep_dive_models.md)
    -   [Processing](./image_documentation/core/deep_dive_processing.md)
    -   [Repositories](./image_documentation/core/deep_dive_repositories.md)
    -   [Retrieval](./image_documentation/core/deep_dive_retrieval.md)
    -   [Services](./image_documentation/core/deep_dive_services.md)
    -   [Utils](./image_documentation/core/deep_dive_utils.md)
-   **File Logic Diagrams**:
    -   [EnhancedAzureRAGOrchestrator](./image_documentation/core/logic_orchestrator.md)
    -   [IngestService](./image_documentation/core/logic_ingest_service.md)
    -   [QueryService](./image_documentation/core/logic_query_service.md)
    -   [FileService](./image_documentation/core/logic_file_service.md)
    -   [LLMProvider](./image_documentation/core/logic_llm_provider.md)
    -   [RAGAgent](./image_documentation/core/logic_rag_agent.md)

### [API Layer Documentation](./image_documentation/api/directory_map.md)

The `api` layer provides the HTTP interface to the application.

-   **[Directory Map](./image_documentation/api/directory_map.md)**: A visual map of all files and folders in the `api` layer.
-   **[Internal Dependency Graph](./image_documentation/api/internal_dependencies.md)**: Shows how routers, schemas, and dependencies interact.
-   **Sub-folder Deep Dives**:
    -   [Middleware](./image_documentation/api/deep_dive_middleware.md)
    -   [Routers](./image_documentation/api/deep_dive_routers.md)
    -   [Schemas](./image_documentation/api/deep_dive_schemas.md)
-   **File Logic Diagrams**:
    -   [get_orchestrator (Dependency)](./image_documentation/api/logic_get_orchestrator.md)
    -   [query_stream (Router)](./image_documentation/api/logic_query_stream.md)
    -   [upload_documents (Router)](./image_documentation/api/logic_upload_documents.md)

### [Frontend Layer Documentation](./image_documentation/frontend/directory_map.md)

The `frontend` layer contains the React-based single-page application.

-   **[Directory Map](./image_documentation/frontend/directory_map.md)**: A visual map of all files and folders in the `frontend` layer.
-   **[Internal Dependency Graph](./image_documentation/frontend/internal_dependencies.md)**: Shows the data flow between components, hooks, and stores.
-   **Sub-folder Deep Dives**:
    -   [API](./image_documentation/frontend/deep_dive_api.md)
    -   [Components](./image_documentation/frontend/deep_dive_components.md)
    -   [Hooks](./image_documentation/frontend/deep_dive_hooks.md)
    -   [Stores](./image_documentation/frontend/deep_dive_stores.md)
    -   [Types](./image_documentation/frontend/deep_dive_types.md)
-   **File Logic Diagrams**:
    -   [useAsk Hook](./image_documentation/frontend/logic_use_ask.md)
    -   [useDocuments Hook](./image_documentation/frontend/logic_use_documents.md)

### [Deployment Layer Documentation](./image_documentation/deployment/directory_map.md)

The `deployment` layer contains assets for packaging and deploying the application.

-   **[Directory Map](./image_documentation/deployment/directory_map.md)**: A visual map of all files and folders in the `deployment` layer.
-   **[Internal Dependency Graph](./image_documentation/deployment/internal_dependencies.md)**: Shows the workflow from CI/CD to Docker builds and cloud infrastructure.
-   **Sub-folder Deep Dives**:
    -   [Azure](./image_documentation/deployment/deep_dive_azure.md)
-   **File Logic Diagrams**:
    -   [Dockerfile](./image_documentation/deployment/logic_dockerfile.md)
    -   [deploy.sh](./image_documentation/deployment/logic_deploy_sh.md)

---
