[< Back to Documentation Hub](../../documentation_guide.md) | [< Back to Core Overview](./directory_map.md)
***

# Core Layer: Directory Map

This document provides a visual map and functional description of the `core` directory, which contains the application's primary business logic.

```mermaid
graph TD
    subgraph core
    direction TB

    %% Top-level files
    F1("orchestrator.py")

    %% Directories
    D1("agent/")
    D2("config/")
    D3("document_generation/")
    D4("llm/")
    D5("models/")
    D6("processing/")
    D7("repositories/")
    D8("services/")
    D9("utils/")
    D10("retrieval/")

    subgraph agent
    D1 --> D1F1("agent_executor.py")
    D1 --> D1F2("prompts.py")
    D1 --> D1F3("tools.py")
    D1 --> D1F4("query_classifier.py")
    end

    subgraph config
    D2 --> D2F1("settings.py")
    end

    subgraph document_generation
    D3 --> D3F1("document_generator.py")
    D3 --> D3F2("template_manager.py")
    D3 --> D3F3("variable_collector.py")
    D3 --> D3F4("template_analyzer.py")
    end

    subgraph llm
    D4 --> D4F1("provider.py")
    end

    subgraph models
    D5 --> D5F1("metadata.py")
    end

    subgraph processing
    D6 --> D6F1("deduplication.py")
    D6 --> D6F2("file_processor.py")
    D6 --> D6F3("chunker.py")
    D6 --> D6F4("graph_extractor.py")
    D6 --> D6F5("doc_intelligence.py")
    D6 --> D6F6("ocr.py")
    D6 --> D6F7("entity_detector.py")
    D6 --> D6F8("anonymizer_v2.py")
    D6 --> D6F9("pptx_analyzer.py")
    end

    subgraph repositories
    D7 --> D7F1("base_repository.py")
    D7 --> D7F2("blob_repository.py")
    D7 --> D7F3("graph_repository.py")
    D7 --> D7F4("metadata_manager.py")
    D7 --> D7F5("metadata_repository.py")
    D7 --> D7F6("template_repository.py")
    end

    subgraph services
    D8 --> D8F1("base_service.py")
    D8 --> D8F2("document_service.py")
    D8 --> D8F3("file_service.py")
    D8 --> D8F4("ingest_service.py")
    D8 --> D8F5("query_service.py")
    D8 --> D8F6("reprocessing_service.py")
    D8 --> D8F7("job_history_service.py")
    D8 --> D8F8("name_list_service.py")
    D8 --> D8F9("template_service.py")
    end

    subgraph retrieval
    D10 --> D10F1("__init__.py")
    D10 --> D10F2("advanced_retriever.py")
    D10 --> D10F3("query_rewriter.py")
    D10 --> D10F4("reranker.py")
    end

    subgraph utils
    D9 --> D9F1("logger.py")
    end
    end

    style core fill:#ffe8d1,stroke:#333,stroke-width:2px
```

### Deep Dive & Logic Flows

- **[Internal Dependency Graph](./internal_dependencies.md)**: See how all the modules in the `core` layer connect to each other.
- **Sub-folder Analysis**:
    - [Agent](./deep_dive_agent.md)
    - [Config](./deep_dive_config.md)
    - [Document Generation](./deep_dive_document_generation.md)
    - [LLM](./deep_dive_llm.md)
    - [Models](./deep_dive_models.md)
    - [Processing](./deep_dive_processing.md)
    - [Repositories](./deep_dive_repositories.md)
    - [Retrieval](./deep_dive_retrieval.md)
    - [Services](./deep_dive_services.md)
    - [Utils](./deep_dive_utils.md)
- **Key Class Diagrams**:
    - [EnhancedAzureRAGOrchestrator](./logic_orchestrator.md)
    - [IngestService](./logic_ingest_service.md)
    - [QueryService](./logic_query_service.md)
    - [FileService](./logic_file_service.md)
    - [LLMProvider](./logic_llm_provider.md)
    - [RAGAgent](./logic_rag_agent.md)

### Functional Descriptions

| Path | Item | Description |
| :--- | :--- | :--- |
| `core/` | **orchestrator.py** | The main entry point and facade for the core logic, delegating tasks to various services. |
| `core/` | **agent/** | Contains the logic for the LangGraph-based agent, including its executor, tools, and prompts. |
| `core/agent/` | agent_executor.py | Defines and compiles the LangGraph agent for multi-step reasoning. |
| `core/agent/` | prompts.py | Contains the prompt templates used by the agent to guide its reasoning process. |
| `core/agent/` | tools.py | Defines the tools (e.g., search, file listing, document structure extraction) the agent can use. |
| `core/agent/` | query_classifier.py | **NEW** `QueryClassifier`: uses LLM to classify query intent and select appropriate tools. |
| `core/` | **config/** | Holds application configuration and settings management. |
| `core/config/` | settings.py | Defines and validates application settings using Pydantic, loading from environment variables. |
| `core/` | **document_generation/** | Logic for creating new documents from templates (e.g., DOCX). |
| `core/document_generation/` | document_generator.py | Handles the generation of a document file from a template and variables. |
| `core/document_generation/` | template_manager.py | Manages the loading and parsing of document templates from the filesystem. |
| `core/document_generation/`| variable_collector.py | Gathers variables required for populating a document template. |
| `core/document_generation/` | template_analyzer.py | **NEW** `TemplateAnalyzer`: Analyzes Word/Excel templates to extract variables and structure. |
| `core/` | **llm/** | Manages interactions with Large Language Models. |
| `core/llm/` | provider.py | Centralized provider for accessing different LLMs (e.g., chat, embeddings) from Azure OpenAI. |
| `core/` | **models/** | Defines the data structures and Pydantic models for the application. |
| `core/models/` | metadata.py | Defines the `FileMetadata` Pydantic model, representing a document's stored properties. |
| `core/` | **processing/** | Contains logic for handling and transforming raw file data. |
| `core/processing/` | deduplication.py | Implements file deduplication logic based on SHA-256 hashing. |
| `core/processing/` | file_processor.py | Handles multi-format file loading and conversion (e.g., PDF, DOCX). |
| `core/processing/` | chunker.py | **NEW** `SmartChunker`: 2-stage chunking (MarkdownHeaderTextSplitter + RecursiveChar); propagates H1/H2/H3 metadata. |
| `core/processing/` | graph_extractor.py | **NEW** `DynamicGraphExtractor`: per-chunk LLM entity/relationship extraction into Cosmos Gremlin. |
| `core/processing/` | doc_intelligence.py | **NEW** `DocIntelligenceProcessor`: Uses Azure Document Intelligence for high-fidelity PDF/office document parsing. |
| `core/processing/` | ocr.py | **NEW** `OCRProcessor`: OCR fallback for scanned documents. |
| `core/processing/` | entity_detector.py | **NEW** `EntityDetector`: Detects PII and sensitive entities for anonymization. |
| `core/processing/` | anonymizer_v2.py | **NEW** `AnonymizerV2`: Thread-safe anonymization using unique placeholders and entity detection. |
| `core/processing/` | pptx_analyzer.py | **NEW** `PPTXAnalyzer`: Specialized analyzer for PowerPoint structure and slide content. |
| `core/` | **repositories/** | Data access layer; abstracts interactions with databases and storage. |
| `core/repositories/` | base_repository.py | Defines the base interface or class for all repository implementations. |
| `core/repositories/` | blob_repository.py | Manages CRUD operations for files in Azure Blob Storage. |
| `core/repositories/` | graph_repository.py | Manages interactions with the Azure Cosmos DB (Gremlin) graph database. |
| `core/repositories/` | metadata_manager.py | Direct Azure Table Storage implementation for metadata operations. |
| `core/repositories/` | metadata_repository.py | Adapter layer: `AzureTableMetadataRepository` wraps `metadata_manager`. |
| `core/repositories/` | template_repository.py | **NEW** `TemplateRepository`: Manages storage and retrieval of document templates. |
| `core/` | **retrieval/** | **NEW** Advanced retrieval pipeline: query rewriting, hybrid search, deduplication, re-ranking. |
| `core/retrieval/` | __init__.py | Package entry point; exports `AdvancedRetriever`, `QueryRewriter`, `LLMReranker`, `CohereReranker`. |
| `core/retrieval/` | advanced_retriever.py | Orchestrates full retrieval pipeline; drop-in replacement for `vector_store.similarity_search()`. |
| `core/retrieval/` | query_rewriter.py | Uses fast LLM to generate N query variants for multi-query retrieval. |
| `core/retrieval/` | reranker.py | `LLMReranker` (LLM-based) + `CohereReranker` (Cohere API); re-ranks candidate chunks. |
| `core/` | **services/** | Contains discrete business logic units that perform specific tasks. |
| `core/services/` | base_service.py | Defines the base interface or class for all service implementations. |
| `core/services/` | document_service.py | Business logic related to generating new documents from templates. |
| `core/services/` | file_service.py | Business logic for managing files (list, delete, update tags). |
| `core/services/` | ingest_service.py | Orchestrates the entire file ingestion pipeline: upload, processing, indexing, and enrichment. |
| `core/services/` | query_service.py | Handles the RAG query process, including simple and agent-based searches. |
| `core/services/` | reprocessing_service.py | Logic for reprocessing existing documents. |
| `core/services/` | job_history_service.py | **NEW** `JobHistoryService`: Persistent tracking of background jobs in Azure Table Storage. |
| `core/services/` | name_list_service.py | **NEW** `NameListService`: Manages candidate and approved names for anonymization. |
| `core/services/` | template_service.py | **NEW** `TemplateService`: Orchestrates template analysis, storage, and document generation. |
| `core/` | **utils/** | Common utility functions, such as logging. |
| `core/utils/` | logger.py | Sets up and configures the application-wide logger. |

---

***
[< Back to Documentation Hub](../../documentation_guide.md) | [< Back to Core Overview](./directory_map.md)
