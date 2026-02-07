[< Back to Documentation Hub](../../documentation_guide.md) | [< Back to Core Overview](./directory_map.md)
***

# Core Layer: Internal Dependency Graph

This diagram illustrates the internal dependencies between the primary modules and layers within the `core` directory. It shows how the services, repositories, and other components are wired together.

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
    end

    subgraph LLM
        LLMP(llm/provider.py)
    end
    
    subgraph Agent
        AgentEx(agent/agent_executor.py)
    end

    subgraph DocGen
        DocGenM(document_generation)
    end
    
    subgraph Config
        Conf(config/settings.py)
    end

    %% Orchestrator initializes everything
    O -->|initializes| IS
    O -->|initializes| QS
    O -->|initializes| FS
    O -->|initializes| RS
    O -->|initializes| DS
    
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

    %% Service to other module dependencies
    IS -->|uses| Proc
    IS -->|uses| Dedup
    IS -->|uses for embeddings & enrichment| LLMP
    
    QS -->|uses for generation| LLMP
    
    DS -->|uses| DocGenM
    
    AgentEx -->|uses tools defined in| FS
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
    
    classDef other fill:#f5f5f5,stroke:#555,stroke-width:1px,stroke-dasharray: 5 5
    class Proc,Dedup,LLMP,AgentEx,DocGenM,Conf other
```

### Dependency Flow Description

1.  **Orchestrator as the Hub**: `orchestrator.py` acts as the central initializer. It reads settings from `config/settings.py` and instantiates all repositories and services. It is responsible for dependency injection, passing repository instances into the services that need them.

2.  **Services Layer**: This is the primary business logic layer.
    -   **`IngestService`**: The most complex service. It depends on the `MetadataRepository` and `BlobRepository` for storage, the `GraphRepository` for graph updates, `file_processor` and `deduplication` for handling raw files, and the `LLMProvider` for generating embeddings and enrichments.
    -   **`QueryService`**: Depends on repositories to fetch metadata and the `LLMProvider` to generate answers. It also has a unique dependency on the `agent` module to run complex, multi-step queries.
    -   **`FileService`**: Depends on all three repositories to perform its tasks (e.g., getting metadata, deleting the blob, and removing graph nodes upon file deletion).
    -   **`ReprocessingService`**: A meta-service that depends on the `MetadataRepository` to find files to process and then calls internal methods on the `IngestService` to perform the actual work.
    -   **`DocumentService`**: Depends on the `MetadataRepository` to save information about generated files and the `document_generation` module to create them.

3.  **Repositories Layer**: This is the data access layer, abstracting the underlying Azure storage. Each repository handles communication with a specific data source (Table Storage, Blob Storage, Cosmos DB).

4.  **Supporting Modules**:
    -   **`processing`**: Provides stateless, utility-like functions for handling files.
    -   **`llm`**: Centralizes access to the Azure OpenAI models.
    -   **`agent`**: Contains the self-sufficient logic for the conversational agent.
    -   **`config`**: Provides settings to all other modules that need them.

***
[< Back to Documentation Hub](../../documentation_guide.md) | [< Back to Core Overview](./directory_map.md)
