[< Back to Documentation Hub](../../documentation_guide.md) | [< Back to Core Overview](./directory_map.md)
***

# Core Layer: Internal Dependency Graph

This diagram illustrates the internal dependencies between the primary modules and layers within the `core` directory. It shows how the services, repositories, and other components are wired together. The `retrieval` package and the new processing modules introduced in 2026-02-18 are included.

```mermaid
graph TD
    subgraph Initialization
        O(orchestrator.py)
    end

    subgraph Services
        direction LR
        IS(IngestService)
        QS(QueryService)
        FS(FileService)
        RS(ReprocessingService)
        DS(DocumentService)
    end

    subgraph Repositories
        direction LR
        MR(MetadataRepository)
        BR(BlobRepository)
        GR(GraphRepository)
    end

    subgraph Processing
        direction LR
        Proc(file_processor.py)
        Dedup(deduplication.py)
        SC(chunker.py\nSmartChunker)
        GE(graph_extractor.py\nDynamicGraphExtractor)
    end

    subgraph Retrieval
        direction LR
        AR(advanced_retriever.py\nAdvancedRetriever)
        QR(query_rewriter.py\nQueryRewriter)
        RR(reranker.py\nLLMReranker/CohereReranker)
    end

    subgraph LLM
        LLMP(llm/provider.py)
    end

    subgraph Agent
        AgentEx(agent/agent_executor.py)
        Tools(agent/tools.py)
    end

    subgraph DocGen
        DocGenM(document_generation)
    end

    subgraph Config
        Conf(config/settings.py)
    end

    subgraph AzureSDK
        SrchClient(SearchClient\nraw Azure SDK)
    end

    %% Orchestrator initializes everything
    O -->|initializes| IS
    O -->|initializes| QS
    O -->|initializes| FS
    O -->|initializes| RS
    O -->|initializes| DS
    O -->|builds| AR
    O -->|creates as text_splitter| SC
    O -->|creates as search_client| SrchClient

    %% Service to Repository dependencies
    IS -->|uses| MR
    IS -->|uses| BR
    IS -->|uses| GR

    QS -->|uses| MR
    QS -->|uses| BR

    FS -->|uses| MR
    FS -->|uses| BR
    FS -->|uses| GR

    RS -->|uses| MR
    DS -->|uses| MR

    %% Cross-Service dependencies
    RS -->|calls enrichment methods on| IS
    QS -->|initializes| AgentEx

    %% IngestService — new dependencies
    IS -->|uses| Proc
    IS -->|uses| Dedup
    IS -->|uses| SC
    IS -->|uses raw SDK via| SrchClient
    IS -->|creates lazily| GE
    IS -->|uses for embeddings & enrichment| LLMP

    %% QueryService — new retrieval dependency
    QS -->|uses via _retrieve()| AR
    QS -->|uses for generation| LLMP

    %% Retrieval pipeline internal
    AR -->|optional| QR
    AR -->|optional| RR
    QR -->|uses| LLMP
    RR -->|uses| LLMP

    %% DynamicGraphExtractor
    GE -->|upserts into| GR
    GE -->|uses| LLMP

    %% Agent tools access orchestrator
    Tools -->|uses via get_orchestrator()| AR
    Tools -->|reads H1/H2/H3 via| SrchClient

    DS -->|uses| DocGenM

    AgentEx -->|uses tools defined in| Tools
    AgentEx -->|uses| LLMP

    %% Common dependencies
    O --> Conf
    IS --> Conf
    QS --> Conf
    FS --> Conf
    RS --> Conf
    DS --> Conf
    LLMP --> Conf

    %% Style definitions
    style O fill:#ffe8d1,stroke:#333,stroke-width:2px
    classDef service fill:#ffe8d1,stroke:#a76f2e,stroke-width:2px,color:#000
    class IS,QS,FS,RS,DS service

    classDef repo fill:#e0e0e0,stroke:#333,stroke-width:1px
    class MR,BR,GR repo

    classDef retrieval fill:#d4edda,stroke:#28a745,stroke-width:1px
    class AR,QR,RR retrieval

    classDef processing fill:#fff3cd,stroke:#856404,stroke-width:1px
    class Proc,Dedup,SC,GE processing

    classDef other fill:#f5f5f5,stroke:#555,stroke-width:1px,stroke-dasharray: 5 5
    class LLMP,AgentEx,Tools,DocGenM,Conf,SrchClient other
```

### Dependency Flow Description

1. **Orchestrator as the Hub**: `orchestrator.py` acts as the central initializer. It reads settings from `config/settings.py`, instantiates all repositories and services, builds the `AdvancedRetriever`, creates the `SmartChunker` as `text_splitter`, and constructs the raw `SearchClient`. It is responsible for dependency injection, passing all components into the services that need them.

2. **Services Layer**: This is the primary business logic layer.
    - **`IngestService`**: The most complex service. Depends on `MetadataRepository` and `BlobRepository` for storage, `GraphRepository` for graph updates, `SmartChunker` for structure-aware chunking, the raw `SearchClient` for chunk deletion during re-chunking, `DynamicGraphExtractor` (created lazily) for dynamic graph population, and `LLMProvider` for embeddings and enrichments.
    - **`QueryService`**: Depends on repositories, `LLMProvider` for answer generation, and `AdvancedRetriever` for the retrieval pipeline. It also has a unique dependency on the `agent` module to run complex multi-step queries.
    - **`FileService`**: Depends on all three repositories (metadata for listing, blob for deletion, graph for graph node cleanup).
    - **`ReprocessingService`**: A meta-service that depends on `MetadataRepository` to find files to process and calls enrichment methods on `IngestService` to do the actual work.
    - **`DocumentService`**: Depends on `MetadataRepository` to save generated file metadata and the `document_generation` module to create DOCX files.

3. **Retrieval Layer** (new): `AdvancedRetriever` orchestrates `QueryRewriter` (optional) and `LLMReranker`/`CohereReranker` (optional). Both `QueryService._retrieve()` and the agent's `search_documents` tool access `AdvancedRetriever`. `QueryRewriter` and `LLMReranker` both use `LLMProvider` for their LLM calls.

4. **Processing Layer** (updated): `SmartChunker` is now the canonical text splitter, used by `IngestService` during ingestion and directly by `_rechunk_and_reindex()`. `DynamicGraphExtractor` is created lazily inside `_extract_dynamic_graph()` and requires both `LLMProvider` and `GraphRepository`.

5. **Repositories Layer**: The data access layer, abstracting the underlying Azure storage. Each repository handles communication with a specific data source (Table Storage, Blob Storage, Cosmos DB). The raw `SearchClient` (Azure SDK) is a separate client used only for index-level bulk operations (chunk scanning and deletion).

6. **Agent Tools** (updated): `tools.py` now accesses `AdvancedRetriever` via `orchestrator.advanced_retriever` in `search_documents`, and accesses `SearchClient` via `orchestrator.search_client` in `extract_document_structure` (Strategy A).

***
[< Back to Documentation Hub](../../documentation_guide.md) | [< Back to Core Overview](./directory_map.md)
