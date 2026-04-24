[< Back to Documentation Hub](../../documentation_guide.md) | [< Back to Core Overview](./directory_map.md)
***

# Core Layer: Internal Dependency Graph

This diagram illustrates the internal dependencies between the primary modules and layers within the `core` directory.

```mermaid
graph TD
    subgraph Initialization
        O(orchestrator.py)
    end

    subgraph Services
        direction TB
        IS(IngestService)
        QS(QueryService)
        FS(FileService)
        RS(ReprocessingService)
        DS(DocumentService)
        TS(TemplateService)
        NLS(NameListService)
        JHS(JobHistoryService)
    end

    subgraph Repositories
        direction LR
        MR(MetadataRepository)
        BR(BlobRepository)
        GR(GraphRepository)
        TR(TemplateRepository)
    end

    subgraph Processing
        direction TB
        Proc(file_processor.py\nMultiFormatProcessor)
        Dedup(deduplication.py)
        SC(chunker.py\nSmartChunker)
        GE(graph_extractor.py\nDynamicGraphExtractor)
        DI(doc_intelligence.py\nDocIntelligenceLoader)
        OCR(ocr.py\nOCRProcessor)
        ED(entity_detector.py\nEntityDetectionPipeline)
        Anon(anonymizer_v2.py\nAnonymizationServiceV2)
        QC(query_classifier.py\nQueryClassifier)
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
        Prompts(agent/prompts.py)
    end

    subgraph DocGen
        DocGenM(document_generation)
        TA(template_analyzer.py)
    end

    subgraph Config
        Conf(config/settings.py)
    end

    subgraph AzureSDK
        SrchClient(SearchClient\nraw Azure SDK)
        TableClient(TableServiceClient)
    end

    %% Orchestrator initializes everything
    O -->|initializes| IS
    O -->|initializes| QS
    O -->|initializes| FS
    O -->|initializes| RS
    O -->|initializes| DS
    O -->|initializes| TS
    O -->|initializes| NLS
    O -->|initializes| JHS
    O -->|builds| AR
    O -->|creates| SC
    O -->|creates| SrchClient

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
    RS -->|calls| IS
    
    DS -->|uses| MR
    DS -->|uses| DocGenM
    
    TS -->|uses| TR
    TS -->|uses| BR
    TS -->|uses| TA
    TS -->|uses| LLMP
    
    NLS -->|uses| TableClient
    NLS -->|uses| Anon
    NLS -->|uses| BR
    NLS -->|uses| MR
    NLS -->|uses| Proc
    NLS -->|uses| LLMP
    
    JHS -->|uses| TableClient

    %% IngestService dependencies
    IS -->|uses| Proc
    IS -->|uses| Dedup
    IS -->|uses| SC
    IS -->|uses| SrchClient
    IS -->|uses| GE
    IS -->|uses| LLMP
    IS -->|uses| NLS

    %% Processing internal
    Proc -->|uses| DI
    Proc -->|uses| OCR
    Anon -->|uses| ED
    
    %% QueryService dependencies
    QS -->|uses| AR
    QS -->|uses| LLMP
    QS -->|initializes| AgentEx

    %% Retrieval pipeline
    AR --> QR
    AR --> RR
    QR --> LLMP
    RR --> LLMP

    %% Agent logic
    AgentEx --> Tools
    AgentEx --> Prompts
    AgentEx --> LLMP
    Tools -->|uses via Orchestrator| AR
    Tools -->|uses| SrchClient

    %% Template Analysis
    TA --> LLMP

    %% Common
    IS --> Conf
    QS --> Conf
    FS --> Conf
    RS --> Conf
    DS --> Conf
    TS --> Conf
    NLS --> Conf
    JHS --> Conf
    LLMP --> Conf

    %% Style definitions
    style O fill:#ffe8d1,stroke:#333,stroke-width:2px
    classDef service fill:#ffe8d1,stroke:#a76f2e,stroke-width:2px,color:#000
    class IS,QS,FS,RS,DS,TS,NLS,JHS service

    classDef repo fill:#e0e0e0,stroke:#333,stroke-width:1px
    class MR,BR,GR,TR repo

    classDef retrieval fill:#d4edda,stroke:#28a745,stroke-width:1px
    class AR,QR,RR retrieval

    classDef processing fill:#fff3cd,stroke:#856404,stroke-width:1px
    class Proc,Dedup,SC,GE,DI,OCR,ED,Anon,QC processing

    classDef other fill:#f5f5f5,stroke:#555,stroke-width:1px,stroke-dasharray: 5 5
    class LLMP,AgentEx,Tools,DocGenM,Conf,SrchClient,TableClient,Prompts,TA other
```

### Dependency Flow Description

1. **Orchestrator as the Hub**: `orchestrator.py` acts as the central initializer. It instantiates all repositories and services, builds the `AdvancedRetriever`, and sets up the shared `LLMProvider`.

2. **Services Layer (Expanded)**:
    - **`IngestService`**: Orchestrates file ingestion. Now uses `NameListService` for automatic entity discovery during upload and supports Document Intelligence/OCR via the updated `MultiFormatProcessor`.
    - **`TemplateService`**: **NEW** Manages the lifecycle of document templates. Uses `TemplateRepository` for metadata and `TemplateAnalyzer` (LLM-based) to extract variables.
    - **`NameListService`**: **NEW** Handles the "Human-in-the-loop" anonymization workflow. Uses `AnonymizationServiceV2` for detection/redaction and persists candidate/approved lists in Azure Table Storage.
    - **`JobHistoryService`**: **NEW** Provides persistent tracking of background operations (like bulk anonymization) using Azure Table Storage.

3. **Processing Layer (Updated)**:
    - **`MultiFormatProcessor`**: Now integrates `DocIntelligenceLoader` for high-fidelity extraction and `OCRProcessor` for scanned documents.
    - **`AnonymizationServiceV2`**: Uses an `EntityDetectionPipeline` (SpaCy + Regex + LLM) to identify sensitive information.
    - **`SmartChunker`**: Provides structure-aware chunking, propagating hierarchy metadata (H1-H3) to all downstream chunks.

4. **Retrieval Layer**: `AdvancedRetriever` provides a unified interface for hybrid search, query rewriting, and re-ranking. It is used by both `QueryService` and the agentic `Tools`.

5. **Repositories Layer**: Includes the new `TemplateRepository` for managing Word/Excel templates. All repositories abstract Azure-specific storage (Blob, Table, Search, Cosmos DB).

6. **Agent & Tools**: The LangGraph agent executor uses `Prompts` and `Tools`. Tools interact back with the `Orchestrator` to access retrieval and search capabilities.

***
[< Back to Documentation Hub](../../documentation_guide.md) | [< Back to Core Overview](./directory_map.md)
