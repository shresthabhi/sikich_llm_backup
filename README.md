# Sikich Assistant — Enterprise RAG System

An enterprise-grade Retrieval-Augmented Generation (RAG) platform built on Microsoft Azure. Sikich Assistant enables organisations to upload documents in multiple formats, index them into a hybrid vector + keyword search engine, and query the corpus through a conversational chat interface powered by a 14-tool LangGraph agent.

---

## Project Vision

Sikich Assistant is designed to be the single knowledge-retrieval layer for an enterprise document library. Key capabilities:

- **Multi-format ingestion** — PDF, DOCX, TXT, XLSX processed by `MultiFormatProcessor` and deduplicated via SHA-256 hash before indexing.
- **SmartChunker** — MarkdownHeader-aware two-stage chunking that propagates H1/H2/H3 section metadata into every chunk, enabling structure-aware retrieval.
- **Advanced retrieval pipeline** — Hybrid BM25 + vector search (always on), with optional LLM query rewriting and optional LLM or Cohere re-ranking.
- **14-tool LangGraph agent** — Multi-step reasoning loop (max 5 iterations) with tools for search, file management, document structure extraction, SOW variable extraction, and document generation.
- **Knowledge graph** — Optional Cosmos DB Gremlin graph of Client → Project → Technology → Document relationships, populated automatically during ingestion.
- **SSE streaming** — Server-Sent Events for both chat responses and file-upload progress, with per-file step-level status (hash → extract → upload → chunk → summary → entities → graph).
- **Document generation** — Agent-driven 9-step workflow to generate DOCX files from templated schemas populated by SOW variable extraction.

---

## System Architecture

```mermaid
%%{init: {'theme': 'base', 'themeVariables': {'fontSize': '14px'}}}%%
graph TD
    classDef frontend fill:#5C2D91,stroke:#3B1A6B,color:#fff
    classDef api fill:#107C10,stroke:#0A5A0A,color:#fff
    classDef core fill:#0078D4,stroke:#004E8C,color:#fff
    classDef agent fill:#D83B01,stroke:#A02C00,color:#fff
    classDef processing fill:#217346,stroke:#145230,color:#fff
    classDef retrieval fill:#00897B,stroke:#005B50,color:#fff
    classDef azure fill:#0078D4,stroke:#004E8C,color:#fff
    classDef repo fill:#6B7280,stroke:#374151,color:#fff

    User(["User (Browser)"])

    subgraph FRONTEND["Frontend — React SPA (Vite + TypeScript)"]
        direction TB
        ChatPage["ChatPage\nuseAsk / chatStore"]
        FilesPage["FilesPage\nUploadDropzone / fileStore"]
        DocsPage["DocumentsPage\nGenerateForm / useDocuments"]
        GraphPage["ExplorerPage\nKnowledge Graph Viz"]
    end

    subgraph API["API Layer — FastAPI"]
        direction TB
        QueryRouter["query.py\n/query/agent/stream"]
        DocsRouter["documents.py\n/documents/upload/stream"]
        GraphRouter["graph.py\n/graph/overview"]
        ReprocessRouter["reprocessing.py\n/reprocess"]
        DepsModule["dependencies.py\nget_orchestrator()"]
    end

    subgraph CORE["Core Services"]
        direction TB
        Orch["Orchestrator\n(Facade / DI hub)"]
        IngestSvc["IngestService\ningest_and_index()"]
        QuerySvc["QueryService\nask_agent_stream()"]
        FileSvc["FileService\nlist / delete / tag"]
        ReprocessSvc["ReprocessingService\nsubmit_reprocessing_job()"]
        DocSvc["DocumentService\nstore_generated_document_metadata()"]
    end

    subgraph AGENT["LangGraph Agent"]
        direction TB
        RAGAgent["RAGAgent\nStateGraph (max 5 iter)"]
        Tools["14 Tools\nsearch · list · extract · generate…"]
    end

    subgraph PROCESSING["Processing Pipeline"]
        direction TB
        MFP["MultiFormatProcessor\nPDF · DOCX · TXT · XLSX"]
        Dedup["DeduplicationService\nSHA-256 hash check"]
        SmartChunker["SmartChunker\nMarkdownHeader + RecursiveChar"]
        GraphExtractor["DynamicGraphExtractor\nLLM entity/rel extraction"]
    end

    subgraph RETRIEVAL["Advanced Retrieval"]
        direction TB
        AdvRetriever["AdvancedRetriever\nhybrid search + dedup"]
        QueryRewriter["QueryRewriter\nLLM multi-query expansion (opt)"]
        Reranker["LLMReranker / CohereReranker\n(optional)"]
    end

    subgraph REPOS["Repositories"]
        direction LR
        MetaRepo["MetadataRepository\n→ Azure Table Storage"]
        BlobRepo["BlobRepository\n→ Azure Blob Storage"]
        GraphRepo["GraphRepository\n→ Cosmos DB Gremlin"]
    end

    subgraph AZURE["Azure Cloud Services"]
        direction TB
        AzureOpenAI["Azure OpenAI\nGPT-4 · GPT-3.5 · text-embedding-3-large"]
        AzureSearch["Azure AI Search\nHybrid BM25 + Vector Index"]
        AzureBlob["Azure Blob Storage\nRaw file store"]
        AzureTable["Azure Table Storage\nMetadata store"]
        AzureCosmos["Azure Cosmos DB (Gremlin)\nKnowledge graph — optional"]
    end

    %% User → Frontend
    User --> ChatPage
    User --> FilesPage
    User --> DocsPage
    User --> GraphPage

    %% Frontend → API
    ChatPage -->|"SSE /query/agent/stream"| QueryRouter
    FilesPage -->|"SSE /documents/upload/stream"| DocsRouter
    DocsPage -->|"POST /documents/generate"| DocsRouter
    GraphPage -->|"GET /graph/overview"| GraphRouter

    %% API → Core (via DI)
    QueryRouter --> DepsModule
    DocsRouter --> DepsModule
    GraphRouter --> DepsModule
    ReprocessRouter --> DepsModule
    DepsModule --> Orch

    %% Orchestrator → Services
    Orch --> IngestSvc
    Orch --> QuerySvc
    Orch --> FileSvc
    Orch --> ReprocessSvc
    Orch --> DocSvc

    %% QueryService → Agent
    QuerySvc --> RAGAgent
    RAGAgent --> Tools

    %% Tools + QueryService → Retrieval
    Tools -->|"search_documents"| AdvRetriever
    QuerySvc -->|"_retrieve()"| AdvRetriever
    AdvRetriever -.->|optional| QueryRewriter
    AdvRetriever -.->|optional| Reranker
    QueryRewriter --> AzureOpenAI
    Reranker --> AzureOpenAI

    %% IngestService → Processing
    IngestSvc --> MFP
    IngestSvc --> Dedup
    IngestSvc --> SmartChunker
    IngestSvc -.->|optional| GraphExtractor

    %% Services → Repositories
    IngestSvc --> MetaRepo
    IngestSvc --> BlobRepo
    IngestSvc -.->|optional| GraphRepo
    QuerySvc --> MetaRepo
    QuerySvc --> BlobRepo
    FileSvc --> MetaRepo
    FileSvc --> BlobRepo
    FileSvc -.->|optional| GraphRepo
    ReprocessSvc --> MetaRepo
    DocSvc --> MetaRepo
    GraphExtractor -.->|optional| GraphRepo

    %% Retrieval → Azure Search
    AdvRetriever --> AzureSearch

    %% Repositories → Azure Services
    MetaRepo --> AzureTable
    BlobRepo --> AzureBlob
    GraphRepo -.->|optional| AzureCosmos

    %% LLM usage
    IngestSvc --> AzureOpenAI
    QuerySvc --> AzureOpenAI
    RAGAgent --> AzureOpenAI
    Tools --> AzureOpenAI

    %% Styling
    class ChatPage,FilesPage,DocsPage,GraphPage frontend
    class QueryRouter,DocsRouter,GraphRouter,ReprocessRouter,DepsModule api
    class Orch,IngestSvc,QuerySvc,FileSvc,ReprocessSvc,DocSvc core
    class RAGAgent,Tools agent
    class MFP,Dedup,SmartChunker,GraphExtractor processing
    class AdvRetriever,QueryRewriter,Reranker retrieval
    class MetaRepo,BlobRepo,GraphRepo repo
    class AzureOpenAI,AzureSearch,AzureBlob,AzureTable,AzureCosmos azure
```

> Dashed arrows (`-.->`) indicate optional or async flows that are gated by configuration flags or the presence of optional Azure services.

---

## Tech Stack

| Layer | Technology |
| :--- | :--- |
| **Frontend** | React 18, Vite, TypeScript, Zustand, TanStack Query |
| **Backend** | Python 3.11, FastAPI, Uvicorn |
| **Agent / Orchestration** | LangGraph (StateGraph), LangChain |
| **AI / LLM** | Azure OpenAI — GPT-4 (smart), GPT-3.5-Turbo (fast), text-embedding-3-large |
| **Search** | Azure AI Search — hybrid BM25 + vector index |
| **Storage** | Azure Blob Storage (files), Azure Table Storage (metadata) |
| **Knowledge Graph** | Azure Cosmos DB (Gremlin API) — optional |
| **Reranking** | LLM reranker (built-in, no extra key) or Cohere Rerank API — optional |
| **Deployment** | Docker, Azure App Service, Bicep IaC |

---

## Quick Start

**Backend**

```bash
# 1. Activate Python virtual environment
source .venv/bin/activate

# 2. Install dependencies
pip install -r requirements.txt

# 3. Copy and populate environment variables
cp .env.example .env   # fill in Azure credentials

# 4. Start the FastAPI backend (port 8000)
uvicorn api.main:app --reload
```

**Frontend**

```bash
# 5. Install Node dependencies
cd frontend && npm install

# 6. Start Vite dev server (port 5173)
npm run dev

# 7. (Optional) Build the SPA into api/static/ for production
npm run build
```

**Other**

```bash
# Run document generation smoke test
python test_document_generation.py
```

---

## Environment Variables

Copy `.env.example` to `.env` and fill in the values below.

```env
# Azure OpenAI
AZURE_OPENAI_API_KEY=
AZURE_OPENAI_ENDPOINT=
AZURE_OPENAI_CHAT_DEPLOYMENT_SMART=     # e.g. gpt-4
AZURE_OPENAI_CHAT_DEPLOYMENT_FAST=      # e.g. gpt-35-turbo
AZURE_OPENAI_EMBEDDING_DEPLOYMENT=      # e.g. text-embedding-3-large

# Azure AI Search
AZURE_SEARCH_ENDPOINT=
AZURE_SEARCH_KEY=
AZURE_SEARCH_INDEX_NAME=

# Azure Storage
AZURE_STORAGE_CONNECTION_STRING=
AZURE_STORAGE_CONTAINER=               # default: landing
AZURE_METADATA_TABLE_NAME=

# Azure Cosmos DB Gremlin (optional — enables knowledge graph features)
COSMOS_GREMLIN_ENDPOINT=
COSMOS_GREMLIN_KEY=
COSMOS_GREMLIN_DATABASE=
COSMOS_GREMLIN_GRAPH=

# Advanced Retrieval (all optional — sensible defaults apply)
RETRIEVAL_HYBRID_SEARCH_ENABLED=true   # BM25+vector hybrid (default on)
RETRIEVAL_QUERY_REWRITING_ENABLED=false
RETRIEVAL_RERANKING_ENABLED=false
RETRIEVAL_CANDIDATE_COUNT=50
RETRIEVAL_TOP_K=5
COHERE_API_KEY=                        # set to use CohereReranker
COHERE_RERANK_MODEL=rerank-english-v3.0

# Logging
SIKICH_LOG_LEVEL=INFO                  # DEBUG | INFO | WARNING | ERROR
```

---

## Visual Documentation Hub

This project ships a comprehensive suite of Mermaid-based architectural diagrams covering every layer, module, and workflow.

**Start your exploration at the main guide:**

- **[Main Documentation Hub](./docs/documentation_guide.md)**

### Quick Access

| Diagram | Description | Link |
| :--- | :--- | :--- |
| **System Architecture** | High-level C4-style view of the entire system | [View](./docs/image_documentation/architecture/system_architecture.md) |
| **Chat Flow** | End-to-end sequence: user → SSE stream → LangGraph agent → Azure OpenAI | [View](./docs/image_documentation/use-cases/chat_flow.md) |
| **File Upload Flow** | End-to-end sequence: upload → processing → indexing (SSE) | [View](./docs/image_documentation/use-cases/file_upload_flow.md) |
| **Reprocessing Flow** | Backfill enrichment pipeline sequence | [View](./docs/image_documentation/use-cases/reprocessing_flow.md) |
| **Document Generation** | 9-step agent-driven DOCX generation triggers | [View](./docs/image_documentation/use-cases/document_triggers_analysis.md) |
| **Core Layer** | Business logic, services, repositories, retrieval | [View](./docs/image_documentation/core/directory_map.md) |
| **API Layer** | FastAPI routers, schemas, middleware | [View](./docs/image_documentation/api/directory_map.md) |
| **Frontend Layer** | React components, hooks, Zustand stores | [View](./docs/image_documentation/frontend/directory_map.md) |
| **Deployment Layer** | Docker, Azure App Service, Bicep IaC | [View](./docs/image_documentation/deployment/directory_map.md) |

---

### Documentation Index

```
docs/image_documentation/
├── architecture/
│   └── system_architecture.md
├── use-cases/
│   ├── chat_flow.md
│   ├── document_triggers_analysis.md
│   ├── file_upload_flow.md
│   └── reprocessing_flow.md
├── core/
│   ├── directory_map.md
│   ├── internal_dependencies.md
│   ├── deep_dive_agent.md
│   ├── deep_dive_config.md
│   ├── deep_dive_document_generation.md
│   ├── deep_dive_llm.md
│   ├── deep_dive_models.md
│   ├── deep_dive_processing.md
│   ├── deep_dive_repositories.md
│   ├── deep_dive_retrieval.md          ← Advanced retrieval pipeline
│   ├── deep_dive_services.md
│   ├── deep_dive_utils.md
│   ├── logic_orchestrator.md
│   ├── logic_ingest_service.md
│   ├── logic_query_service.md
│   ├── logic_file_service.md
│   ├── logic_rag_agent.md
│   └── logic_llm_provider.md
├── api/
│   ├── directory_map.md
│   ├── internal_dependencies.md
│   ├── deep_dive_middleware.md
│   ├── deep_dive_routers.md
│   ├── deep_dive_schemas.md
│   ├── logic_get_orchestrator.md
│   ├── logic_query_stream.md
│   └── logic_upload_documents.md
├── frontend/
│   ├── directory_map.md
│   ├── internal_dependencies.md
│   ├── deep_dive_api.md
│   ├── deep_dive_components.md
│   ├── deep_dive_hooks.md
│   ├── deep_dive_stores.md
│   ├── deep_dive_types.md
│   ├── logic_use_ask.md
│   └── logic_use_documents.md
└── deployment/
    ├── directory_map.md
    ├── internal_dependencies.md
    ├── deep_dive_azure.md
    ├── logic_dockerfile.md
    └── logic_deploy_sh.md
```

---

## Key Pipelines at a Glance

### Upload Pipeline (SSE)

```
POST /api/documents/upload/stream
→ Read file bytes (async route handler)
→ StreamingResponse: threading.Thread + Queue
  → per-file: hash → extract → upload → chunk → summary → entities → graph
  → SSE events: start | file_start | step_start/step_done | file_done | summary | [DONE]
```

### Agent Query Pipeline (SSE)

```
POST /api/query/agent/stream
→ QueryService.ask_agent_stream()
  → RAGAgent.invoke() — LangGraph loop (max 5 tool calls)
    → agent node → tool calls → tool node → back to agent
    → AdvancedRetriever: hybrid search → dedup → (rewrite) → (rerank) → top-k
  → SSE token stream back to browser
  → AbortController cancels stream on Escape or New Chat
```

### Reprocessing Pipeline

```
POST /api/reprocess  { process_name, target_version, file_hashes }
→ ReprocessingService.submit_reprocessing_job()
  → find_files_without_version()
  → reconstruct FileMetadata(**metadata)
  → IngestService enrichment method (3-arg signature)
```

Supported `process_name` values: `summarization` · `entity_extraction` · `graph_population` · `dynamic_graph_extraction` · `chunking`
