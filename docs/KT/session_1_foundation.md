# Session 1 — Foundation: System, Stack, First Flow

## 1. What this system is

Sikich Assistant is an **enterprise Retrieval-Augmented Generation (RAG) system** for Sikich's internal documents. Three things, in order:

1. **Ingest** — users upload PDFs / DOCX / XLSX / PPTX / images. The system deduplicates, parses, chunks, embeds, and indexes them into Azure AI Search. Optional enrichments (summary, entity extraction, knowledge-graph population) follow.
2. **Ask** — users query in natural language. The system retrieves relevant chunks and either (a) answers directly from those chunks (simple RAG) or (b) hands the question to an agent that picks tools — search, compare documents, query the graph, generate documents, etc. — across up to 5 tool calls.
3. **Generate** — the system can produce DOCX (Statements of Work, etc.) and PPTX from registered templates, using LLM-extracted variables drawn from indexed documents.

It is **not** "ChatGPT for documents." It is opinionated: bounded agent loops, generic prompts, hybrid retrieval by default, processing-version bookkeeping for re-runs, and a single facade through which all business logic flows.

---

## 2. The Azure stack

The system runs on Microsoft Azure.

| Service | Role | Used by |
|---------|------|---------|
| **Azure OpenAI** | Smart LLM (GPT-4 family, default `gpt-4`), Fast LLM (default `gpt-35-turbo`), Embeddings (`text-embedding-3-large`). | `LLMProvider` → every service that calls the LLM |
| **Azure AI Search** | Vector store + BM25 hybrid search; the index also carries chunk-level metadata (`file_hash`, `is_anonymized`, `document_category`, etc.). | `IngestService` (write), `QueryService` / `AdvancedRetriever` (read), `FileService` (delete chunks by file_hash) |
| **Azure Blob Storage** | Raw uploaded files + generated DOCX/PPTX outputs. SAS URLs issued for download. | `BlobRepository`, `DocumentGenerator`, `PresentationService` |
| **Azure Table Storage** | File metadata, anonymization name lists, job history, generated-doc tracking, template registry. | `MetadataRepository` (`FileMetadataManager`), `NameListService`, `JobHistoryService`, `TemplateRepository` |
| **Azure Cosmos DB (Gremlin API)** | Optional knowledge graph. Two graphs: regular (`documents`) and anonymized (`anonymized_documents`). Gated by `settings.graph_enabled`. | `GraphRepository` |
| **Azure Document Intelligence** *(optional)* | High-fidelity PDF/Office parsing with table-aware extraction. Gated by `settings.doc_intelligence_enabled`. | `MultiFormatProcessor` (via `DocIntelligenceLoader`) |

### C4 system diagram

```mermaid
graph TD
subgraph User ["User"]
direction LR
user_actor("User")
end

subgraph FrontendLayer ["Frontend Layer"]
frontend_spa("React SPA (Vite)\n[frontend]")
end

subgraph ApiLayer ["API Layer"]
api_gateway("FastAPI Application\n[api]")
end

subgraph CoreLogicLayer ["Core Logic Layer"]
core_orchestrator("Orchestrator & Services\n[core]")
end

subgraph DeploymentEnv ["Deployment Environment"]
docker_container("Docker Container")
end

subgraph AzureCloudServices ["Azure Cloud Services"]
direction TB
azure_openai("Azure OpenAI\n(Embeddings & Chat Models)")
azure_ai_search("Azure AI Search\n(Vector Store)")
azure_blob_storage("Azure Blob Storage\n(File Store)")
azure_table_storage("Azure Table Storage\n(Metadata Store)")
azure_cosmos_gremlin("Azure Cosmos DB\n(Gremlin API - Graph Data)")
end

user_actor -- "Interacts with" --> frontend_spa
frontend_spa -- "Makes HTTP API Calls to" --> api_gateway
api_gateway -- "Delegates business logic to" --> core_orchestrator
core_orchestrator -- "Uses for LLM & Embeddings" --> azure_openai
core_orchestrator -- "Uses for Semantic Search" --> azure_ai_search
core_orchestrator -- "Uses for File Persistence" --> azure_blob_storage
core_orchestrator -- "Uses for Metadata CRUD" --> azure_table_storage
core_orchestrator -- "Uses for Graph Operations" --> azure_cosmos_gremlin
api_gateway -- "Is packaged into" --> docker_container
core_orchestrator -- "Is packaged into" --> docker_container

style FrontendLayer fill:#d1e8ff,stroke:#333,stroke-width:2px;
style ApiLayer fill:#d1ffd6,stroke:#333,stroke-width:2px;
style CoreLogicLayer fill:#ffe8d1,stroke:#333,stroke-width:2px;
style DeploymentEnv fill:#f0f0f0,stroke:#333,stroke-width:2px;
style AzureCloudServices fill:#e0f2f7,stroke:#333,stroke-width:2px;
```

> Source: [`docs/image_documentation/architecture/system_architecture.md`](../image_documentation/architecture/system_architecture.md). The whole app — frontend assets and FastAPI backend — ships as **one Docker container** running on Azure App Service.

---

## 3. Repository layout

The code is organized into four top-level layers. Each has its own canonical directory map you should bookmark.

```
Project_v1/
├── api/         # FastAPI HTTP layer. Thin — only wiring + request/response.
├── core/        # Business logic. The orchestrator, services, repos, agent, retrieval, processing.
├── frontend/    # React SPA (Vite + TypeScript). Built into api/static/ for production.
├── deployment/  # Dockerfile, Azure Bicep IaC, deploy.sh.
├── docs/        # image_documentation/ (auto-generated reference) + KT/ (this folder)
├── templates/   # DOCX + JSON-schema templates for document generation
├── tests/       # pytest tests (most coverage on PPT engine today)
└── logs/        # Rotating daily logs (sikich_rag_YYYYMMDD.log)
```

**The four canonical directory maps** (start here whenever you need to find something):

- **Core** → [`docs/image_documentation/core/directory_map.md`](../image_documentation/core/directory_map.md)
- **API** → [`docs/image_documentation/api/directory_map.md`](../image_documentation/api/directory_map.md)
- **Frontend** → [`docs/image_documentation/frontend/directory_map.md`](../image_documentation/frontend/directory_map.md)
- **Deployment** → [`docs/image_documentation/deployment/directory_map.md`](../image_documentation/deployment/directory_map.md)

Inside `core/` the high-level structure is:

```
core/
├── orchestrator.py         # The facade. Wires everything.
├── config/settings.py      # Env-driven settings.
├── models/metadata.py      # FileMetadata — canonical data model
├── llm/provider.py         # LLMProvider — smart/fast/embedding model factory
├── agent/                  # RAGAgent (LangGraph), 14 tools, prompts
├── services/               # IngestService, QueryService, FileService, etc.
├── repositories/           # Metadata/Blob/Graph/Template repos (3-layer abstract → adapter → impl)
├── retrieval/              # AdvancedRetriever, QueryRewriter, Rerankers
├── processing/             # Chunker, dedup, file processor, anonymizer, doc intelligence, OCR, entity detector, query classifier, graph extractor
├── document_generation/    # Template manager, DOCX generator, template analyzer
└── utils/logger.py         # Rotating daily file + console logger
```

---

## 4. The two patterns that hold everything together

Two patterns recur all over `core/`. Internalize these and the rest of the codebase becomes legible.

### 4.1 Orchestrator facade

**Single entry point.** `EnhancedAzureRAGOrchestrator` (in `core/orchestrator.py`) instantiates every Azure client, every service, every repository, the LLM provider, and the advanced retriever — in dependency order — and exposes a small set of facade methods (`ingest_and_index`, `ask`, `ask_agent`, `delete_file`, `list_files`, …) that delegate to the right service.

**One singleton per process.** `api/dependencies.py:get_orchestrator()` lazily creates the orchestrator on first request and returns it for all subsequent ones, with a thread-safe double-checked lock. Routers receive it via FastAPI's `Depends(get_orchestrator)`.

```python
# api/dependencies.py L25–L37
_orchestrator_lock = threading.Lock()
_orchestrator_instance: "EnhancedAzureRAGOrchestrator | None" = None


def get_orchestrator() -> "EnhancedAzureRAGOrchestrator":
    """Return the singleton orchestrator (thread-safe lazy init)."""
    global _orchestrator_instance
    if _orchestrator_instance is None:
        with _orchestrator_lock:
            if _orchestrator_instance is None:
                from core.orchestrator import EnhancedAzureRAGOrchestrator
                _orchestrator_instance = EnhancedAzureRAGOrchestrator()
    return _orchestrator_instance
```

**Initialization order** (`core/orchestrator.py:49–301`):

```mermaid
flowchart TD
    A["__init__() starts"] --> B["Settings()<br/>(reads .env, validates required vars)"]
    B --> C["LLMProvider(settings)<br/>smart, fast, embedding models"]
    C --> D["AzureSearch vector_store"]
    D --> E["SmartChunker text_splitter"]
    E --> F["raw SearchClient<br/>(for chunk deletion by file_hash)"]
    F --> F2["_ensure_*_index_field()<br/>self-heals AI Search schema"]
    F2 --> G["BlobServiceClient + FileMetadataManager"]
    G --> H["Repositories<br/>(metadata, blob)"]
    H --> I["_build_advanced_retriever()<br/>QueryRewriter + Reranker (env-gated)"]
    I --> J{settings.graph_enabled?}
    J -- Yes --> K["GraphRepository<br/>(regular + anonymized graphs)"]
    J -- No --> L["graph_repo = None"]
    K --> M
    L --> M["Services (in DI order):<br/>IngestService<br/>QueryService → set_orchestrator(self)<br/>FileService<br/>ReprocessingService"]
    M --> N["DocumentService<br/>(try/except — graceful if templates missing)"]
    N --> O["TemplateService<br/>(try/except)"]
    O --> P["AnonymizationServiceV2 + NameListService<br/>(try/except)"]
    P --> Q["JobHistoryService<br/>(try/except)"]
    Q --> R["PresentationService<br/>(try/except)"]
    R --> S["Initialization complete"]
    style B fill:#fff3cd
    style I fill:#d4edda
    style M fill:#ffe8d1
    style N fill:#fde2e4
    style O fill:#fde2e4
    style P fill:#fde2e4
    style Q fill:#fde2e4
    style R fill:#fde2e4
```

Every optional subsystem is wrapped in `try/except` and logs a warning instead of crashing. Production starts with what's wired and degrades gracefully if something isn't configured (graph, doc intelligence, presentations).

> Full deep-dive with class diagram: [`docs/image_documentation/core/logic_orchestrator.md`](../image_documentation/core/logic_orchestrator.md). Cross-component dependency graph: [`docs/image_documentation/core/internal_dependencies.md`](../image_documentation/core/internal_dependencies.md).

### 4.2 Repository pattern

Three layers. Adding a new abstract method means changing all three.

```
core/repositories/
├── base_repository.py        # Abstract: MetadataRepository, BlobRepository
├── metadata_repository.py    # Adapter: AzureTableMetadataRepository
└── metadata_manager.py       # Azure impl: FileMetadataManager (direct Table Storage)
```

The abstract layer means service code never imports Azure SDKs directly. If Sikich ever swaps Table Storage for Cosmos NoSQL or Postgres, only `metadata_manager.py` needs to change.

```python
# core/repositories/base_repository.py L7–L17
class MetadataRepository(ABC):
    """
    Abstract interface for file metadata storage operations.

    This allows for swapping out Azure Table Storage with other
    implementations (e.g., PostgreSQL, MongoDB) without changing
    service layer code.
    """

    @abstractmethod
    def save(self, metadata: Dict) -> str:
        ...
```

**`GraphRepository`** stands apart: it's standalone (not in the abstract chain), uses `gremlinpython`, and lazy-connects on first query.

> Deep-dive: [`docs/image_documentation/core/deep_dive_repositories.md`](../image_documentation/core/deep_dive_repositories.md).

---

## 5. End-to-end behavior — what to expect at runtime

Imagine a fresh user opens the app and uploads `services_agreement.pdf`.

1. **Frontend** (`/files`) accepts the drop, calls `POST /api/documents/upload/stream` (Server-Sent Events).
2. **API router** (`api/routers/documents.py`) reads bytes, hands to `IngestService.ingest_and_index()`.
3. **IngestService** computes SHA-256 hash → checks dedup → extracts text via `MultiFormatProcessor` (Doc Intelligence if configured, else langchain loaders) → uploads bytes to Blob → chunks via `SmartChunker` → embeds + indexes to AI Search → saves `FileMetadata` to Table Storage. Step events stream back as SSE.
4. **Optional enrichments** fire: short+long summary, entity extraction, structured graph (Client/Project/Tech vertices), dynamic graph (LLM-extracted entities and relations).
5. **User asks "What is the cancellation clause?"** → frontend calls `POST /api/query/agent/stream`.
6. **Agent** (LangGraph state machine, max 5 tool calls) decides which tools to call. Likely: `search_documents` first, possibly `extract_document_structure` if it needs section context, then synthesizes an answer with citations.
7. **Frontend** streams tokens + sources + tool-call events into the chat UI; user sees citations linked back to the source document with SAS URLs.

The full sequence diagrams live at:
- Upload: [`docs/image_documentation/use-cases/file_upload_flow.md`](../image_documentation/use-cases/file_upload_flow.md)
- Chat: [`docs/image_documentation/use-cases/chat_flow.md`](../image_documentation/use-cases/chat_flow.md)

Sessions 2 and 3 walk these sequences in detail.

---

## 6. Local dev setup — cookbook

### 6.1 Prereqs

- Python 3.11
- Node 18+ and npm
- A populated `.env` file (see §6.3)
- (Optional) Docker if you want to test container builds

### 6.2 Backend

```bash
# from repo root
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn api.main:app --reload   # runs on http://localhost:8000
```

Hit `http://localhost:8000/api/health` to confirm. Open `http://localhost:8000/api/docs` for the auto-generated OpenAPI / Swagger UI.

### 6.3 Environment configuration

Two env files, loaded in this order by `api/dependencies.py:21-23`:

1. **`config.env`** (committed to git) — non-secret defaults like feature flags, table names, default container names.
2. **`.env`** (gitignored) — secrets and deployment-specific values. Overrides `config.env`.

Required keys (`Settings._validate()` raises if any missing):

```env
AZURE_OPENAI_ENDPOINT=
AZURE_OPENAI_API_KEY=
AZURE_OPENAI_CHAT_DEPLOYMENT_SMART=gpt-4
AZURE_OPENAI_CHAT_DEPLOYMENT_FAST=gpt-35-turbo
AZURE_OPENAI_EMBEDDING_DEPLOYMENT=text-embedding-3-large
AZURE_SEARCH_ENDPOINT=
AZURE_SEARCH_KEY=
AZURE_SEARCH_INDEX_NAME=
AZURE_STORAGE_CONNECTION_STRING=
```

Optional but commonly set:

```env
COSMOS_GREMLIN_ENDPOINT=                 # enables knowledge graph
COSMOS_GREMLIN_KEY=
AZURE_DOC_INTELLIGENCE_ENDPOINT=         # enables high-fidelity PDF parsing
AZURE_DOC_INTELLIGENCE_KEY=
COHERE_API_KEY=                          # if set, uses CohereReranker
RETRIEVAL_RERANKING_ENABLED=true         # turn on rerank pipeline (default OFF)
RETRIEVAL_QUERY_REWRITING_ENABLED=true   # multi-query expansion (default ON)
SIKICH_LOG_LEVEL=DEBUG
MAX_TOOL_CALLS=5
```

Full settings reference: `core/config/settings.py:7-156` and [`docs/image_documentation/core/deep_dive_config.md`](../image_documentation/core/deep_dive_config.md).

### 6.4 Frontend (development server)

```bash
cd frontend
npm install
npm run dev   # runs on http://localhost:5173, proxies /api to localhost:8000
```

### 6.5 Frontend (production build, served by FastAPI)

```bash
cd frontend && npm run build     # outputs to ../api/static/
# then start uvicorn — FastAPI serves both /api/* and the SPA at /
```

`api/main.py:60-78` handles the SPA routing: any unknown path falls back to `index.html`.

### 6.6 Logs

`logs/sikich_rag_YYYYMMDD.log` rotates daily. `tail -f logs/sikich_rag_$(date +%Y%m%d).log` while testing.

---

## 7. The HTTP API surface

Everything is mounted under `/api`. Open `/api/docs` for Swagger.

| Family | Routes | Router |
|--------|--------|--------|
| **Health** | `GET /api/health` | `api/routers/health.py` |
| **Documents** | `POST /api/documents/upload`, `POST /api/documents/upload/stream` (SSE), `GET /api/documents`, `GET /api/documents/search`, `POST /api/documents/bulk-delete`, `POST /api/documents/bulk-tag`, `GET /api/documents/{file_hash}`, `POST /api/documents/{file_hash}/tags`, `DELETE /api/documents/{file_hash}`, `POST /api/documents/generate` | `api/routers/documents.py` |
| **Query** | `POST /api/query`, `POST /api/query/agent`, `POST /api/query/stream` (SSE), `POST /api/query/agent/stream` (SSE) | `api/routers/query.py` |
| **Templates** | `GET /api/templates`, register / generate / etc. | `api/routers/templates.py` |
| **Reprocessing** | `POST /api/reprocess` | `api/routers/reprocessing.py` |
| **Anonymization** | Discover entities, approve, redact, list mappings | `api/routers/anonymization.py` |
| **Jobs** | `GET /api/jobs`, `GET /api/jobs/{job_id}` — background job state from `JobHistoryService` | `api/routers/jobs.py` |
| **Graph** | `GET /api/graph/overview`, `GET /api/graph/node/{id}` | `api/routers/graph.py` |
| **Presentations** | `POST /api/presentations/generate`, template registration | `api/routers/presentations.py` |

Routers are wired in `api/main.py:39-47`. The router list is the canonical contract surface — anything not in there isn't an API.

> Routers deep-dive: [`docs/image_documentation/api/deep_dive_routers.md`](../image_documentation/api/deep_dive_routers.md). Middleware (CORS, error handler, request logging): [`docs/image_documentation/api/deep_dive_middleware.md`](../image_documentation/api/deep_dive_middleware.md).

---

## 8. Frontend SPA wiring

The frontend is a Vite-built React SPA in `frontend/src/`. Build artifacts land in `api/static/` and FastAPI serves them.

**Routes (`frontend/src/App.tsx:13-34`):**

| Path | Page | Purpose |
|------|------|---------|
| `/chat` | `ChatPage` | Q&A with RAG / agent toggle |
| `/files` | `FilesPage` | Upload, list, search, tag, delete |
| `/documents` | `DocumentsPage` | DOCX template-based generation |
| `/templates` | `TemplatesPage` | Template registry |
| `/templates/:templateId/generate` | `TemplateGeneratePage` | Per-template variable form |
| `/anonymization` | `AnonymizationPage` | Entity discovery → approve → redact UI |
| `/presentations` | `PresentationPage` | PPTX generation UI |
| `/explorer` | `ExplorerPage` | Knowledge graph visualization |

**State management:** TanStack Query (server state — caching, mutations, invalidation) + Zustand stores (client state — UI toggles, in-flight stream controllers, upload progress). Two stores carry most of the weight: `chatStore` and `fileStore`. Session 4 walks them in detail.

> Frontend directory map: [`docs/image_documentation/frontend/directory_map.md`](../image_documentation/frontend/directory_map.md). Internal dependencies: [`docs/image_documentation/frontend/internal_dependencies.md`](../image_documentation/frontend/internal_dependencies.md).

---

## 9. The two glue conventions you'll see daily

### 9.1 `BaseService`

Every service inherits this. It gives you a `self.logger` and standard operation-logging helpers — no per-file logger boilerplate.

```python
# core/services/base_service.py L6-L24
class BaseService:
    """
    Base class for all services providing common functionality.

    All services inherit from this to get:
    - Logger instance
    - Common error handling patterns
    - Shared utilities
    """

    def __init__(self, service_name: str):
        self.logger = setup_logger(service_name)
        self.logger.debug(f"{service_name} initialized")
```

Every service constructor calls `super().__init__("MyService")`. Then `self.logger.info(...)` works everywhere. There are also `_log_operation_start`, `_log_operation_end`, and `_handle_error` helpers — use them for consistency.

### 9.2 `APIResponse` envelope

Every router returns the same shape. The frontend has one parser. Errors are uniform.

```python
# api/schemas/responses.py L7-L20
class APIResponse(BaseModel):
    """Standard envelope for every API response."""
    success: bool
    data: Optional[Any] = None
    error: Optional[str] = None

    @classmethod
    def ok(cls, data: Any = None) -> "APIResponse":
        return cls(success=True, data=data)

    @classmethod
    def fail(cls, error: str) -> "APIResponse":
        return cls(success=False, error=error)
```

**Important:** the method is `.fail(message)`, not `.error()`. The field is named `error` (because the payload exposes an `error` field), but the constructor method is `.fail()`. This trips people up.

```python
# correct
return APIResponse.fail("File not found")

# wrong — will AttributeError
return APIResponse.error("File not found")
```

> API schemas deep-dive: [`docs/image_documentation/api/deep_dive_schemas.md`](../image_documentation/api/deep_dive_schemas.md).

---

## 10. Key design decisions and the "why"

These choices recur across the codebase. Knowing the reasoning is more useful than memorizing the code.

### 10.1 Orchestrator facade as the single composition root

**Decision:** All Azure clients, services, and repositories are constructed in one `__init__` in `EnhancedAzureRAGOrchestrator`. Every router gets the same orchestrator instance via DI.

**Why:** A single seam for testing (mock the orchestrator), a single DI point (no per-router wiring), and no circular imports between services. The cost is a long `__init__` (~250 lines) — accepted because composition is centralized rather than scattered.

### 10.2 Singleton orchestrator with lazy double-checked locking

**Decision:** `get_orchestrator()` creates the orchestrator on first request, behind a thread-safe lock.

**Why:** Init is heavy (Azure SDK clients, embedding model, several services with their own setup). Doing it on every request is wasteful; doing it at module import would break tests and slow startup. Lazy init means the first request pays the cost; everyone else gets a cached instance.

### 10.3 Two env files, deterministic precedence

**Decision:** `config.env` (committed) loads first; `.env` (gitignored) overrides. See `api/dependencies.py:21-23`.

**Why:** Defaults that everyone shares (table names, feature flag defaults) live in version control where they can be reviewed in PRs. Secrets and deployment-specific values stay out of git. New devs get a working configuration just by adding their secrets to `.env`.

### 10.4 Hybrid retrieval ON by default, reranking OFF by default

**Decision:** `RETRIEVAL_HYBRID_SEARCH_ENABLED=true`, `RETRIEVAL_RERANKING_ENABLED=false`. Query rewriting defaults to **on** (`RETRIEVAL_QUERY_REWRITING_ENABLED=true`).

**Why:** Hybrid (BM25 + vector) is essentially free at search time and improves recall on technical/term-heavy queries. Reranking adds an LLM or Cohere call per query — real cost — so it's gated behind a flag for query workloads where quality justifies the spend. Query rewriting fans out one query into three variants, again costing one LLM call but improving recall enough to be worth it by default.

### 10.5 Bounded agent loops (`MAX_TOOL_CALLS=5`)

**Decision:** The LangGraph agent stops after at most 5 tool invocations.

**Why:** Defense-in-depth against runaway agents. Most useful queries finish in 1–3 tool calls; 5 is the upper bound for legitimate multi-step reasoning. Unbounded loops in production can rack up cost or stall behind a tool that always returns. The bound is now configurable via the `MAX_TOOL_CALLS` env var (`core/config/settings.py:43`) for cases where 5 is genuinely too few.

### 10.6 Repository pattern with abstract base

**Decision:** Service code talks to `MetadataRepository` (abstract), not directly to Azure Table Storage.

**Why:** Sikich may eventually want to migrate metadata to Postgres, Cosmos NoSQL, or another store. With this pattern, only `metadata_manager.py` (the Azure impl) changes; service code untouched. Cost: adding a new abstract method requires editing all three layers (abstract → adapter → impl).

### 10.7 Optional subsystems with try/except wrappers

**Decision:** Graph, Document Intelligence, Anonymization V2, Templates, Job History, Presentations all start in `try` blocks; failures log a warning and set the relevant attribute to `None`.

**Why:** The system should boot in dev environments that haven't configured every Azure resource. A missing Cosmos endpoint shouldn't prevent ingestion. Code that depends on these features must check for `None` before using them — see `settings.graph_enabled` for the pattern.

### 10.8 `BaseService` + `APIResponse` as the only "framework-y" abstractions

**Decision:** Avoid building a custom framework. Two small base classes carry all the cross-cutting weight: `BaseService` for logging, `APIResponse` for response shape.

**Why:** Each is ~50 lines. The cost of forcing every service through them is trivial; the benefit (consistent logs, consistent responses, easy to onboard) is large. Resist the urge to grow either class.

### 10.9 SmartChunker, processing-version bookkeeping

**Decision:** Every enrichment step (chunking, summarization, entity extraction, graph, dynamic-graph) writes a key into `FileMetadata.processing_versions` (e.g., `{"chunking": "v2_smart_headers"}`).

**Why:** When the algorithm changes, you can find files lacking the new version and reprocess only those. Sessions 2 and 4 cover this.

### 10.10 Single Docker container for backend + frontend

**Decision:** The Vite build outputs to `api/static/` and the Dockerfile produces one image. FastAPI serves both `/api/*` and the SPA at `/`.

**Why:** One deployment unit, one set of environment variables, one place to look at logs. Splitting frontend onto a CDN was considered and rejected — single-tenant deployment, modest scale, simplicity wins.

---

## 11. Integration points, dependencies, and gotchas

### 11.1 Required external services

| Service | Required? | If missing... |
|---------|-----------|---------------|
| Azure OpenAI (chat + embeddings) | Yes | `Settings._validate()` raises at startup |
| Azure AI Search | Yes | Same — startup fails |
| Azure Blob Storage | Yes | Same |
| Azure Table Storage | Yes (uses same connection string as Blob) | Same |
| Azure Cosmos DB Gremlin | Optional | `settings.graph_enabled = False`; graph features silently disabled |
| Azure Document Intelligence | Optional | `MultiFormatProcessor` falls back to langchain loaders |
| Cohere API key | Optional | If reranking enabled but no Cohere key, uses `LLMReranker` instead |

### 11.2 Internal dependencies (Session-1 surface)

- `api/routers/*` → `api/dependencies.get_orchestrator()` → all of `core/`
- `core/orchestrator.py` is the only place that imports Azure clients — services receive them via DI
- `core/services/base_service.py` is imported by every service constructor
- `api/schemas/responses.py:APIResponse` is imported by every router

### 11.3 Gotchas

- **`APIResponse.fail()` not `.error()`** — the field is named `error` but the constructor method is `.fail`. Mixing them up gives `AttributeError`.
- **`Settings._validate()` raises on missing required env vars** — fail-fast at startup. If your local `uvicorn` exits immediately with a `ValueError`, check `.env`.
- **`config.env` loads BEFORE `.env`** — and `.env` overrides. So putting `RETRIEVAL_RERANKING_ENABLED=false` in `config.env` and `RETRIEVAL_RERANKING_ENABLED=true` in `.env` will result in **true**.
- **Frontend dev server proxies `/api` to localhost:8000** — both servers must be running for full-stack dev.
- **The orchestrator's `__init__` is heavy** — keep it as a singleton via `get_orchestrator()`. Constructing a fresh one per request is a real performance bug.
- **`_ensure_anonymization_index_field()` and `_ensure_document_category_index_field()` mutate the AI Search index on startup** — they add filterable fields if missing. If you point at a brand-new search index, the first orchestrator init will modify it. This is intentional but worth knowing if you're sharing an index across environments.
- **CLAUDE.md is not the source of truth for env defaults** — it lags real code. `core/config/settings.py` is authoritative.

---

## 12. References

### From `docs/image_documentation/` (deeper detail)

- [System Architecture (C4)](../image_documentation/architecture/system_architecture.md)
- [Core Directory Map](../image_documentation/core/directory_map.md)
- [Core Internal Dependencies](../image_documentation/core/internal_dependencies.md)
- [Orchestrator Logic & Class Diagram](../image_documentation/core/logic_orchestrator.md)
- [Settings / Config Deep-Dive](../image_documentation/core/deep_dive_config.md)
- [Repositories Deep-Dive](../image_documentation/core/deep_dive_repositories.md)
- [Services Deep-Dive](../image_documentation/core/deep_dive_services.md)
- [API Directory Map](../image_documentation/api/directory_map.md)
- [API Routers Deep-Dive](../image_documentation/api/deep_dive_routers.md)
- [API Middleware Deep-Dive](../image_documentation/api/deep_dive_middleware.md)
- [API Schemas Deep-Dive](../image_documentation/api/deep_dive_schemas.md)
- [`get_orchestrator` Logic](../image_documentation/api/logic_get_orchestrator.md)
- [Frontend Directory Map](../image_documentation/frontend/directory_map.md)
- [Frontend Internal Dependencies](../image_documentation/frontend/internal_dependencies.md)

### Code anchors cited in this session

- `core/orchestrator.py` (full file; key blocks: `__init__` L49-301, `_build_advanced_retriever` L353-382, facade methods L388-554)
- `core/config/settings.py` (full file; `_validate` L100-120, `graph_enabled` L122-125)
- `api/dependencies.py` (`get_orchestrator` L29-37, env loading L21-23)
- `api/main.py` (app assembly L26-30, routers L39-47, SPA mount L60-78)
- `api/schemas/responses.py` (full file)
- `core/services/base_service.py` (full file)
- `core/repositories/base_repository.py` (`MetadataRepository` L7+, `BlobRepository` L179+)
- `frontend/src/App.tsx` (Routes L19-29)

---

## Glossary

| Term | Meaning |
|------|---------|
| **RAG** | Retrieval-Augmented Generation — pattern where an LLM is grounded with retrieved documents before generating an answer |
| **LLM** | Large Language Model |
| **SPA** | Single Page Application — client-rendered web app (here: React + Vite) |
| **SSE** | Server-Sent Events — one-way streaming over HTTP, used here for upload/query progress |
| **DI** | Dependency Injection — pattern where dependencies are passed in rather than constructed |
| **Facade** | Design pattern where a single object hides a complex subsystem behind a simple interface (the orchestrator here) |
| **Composition root** | The single place where all dependencies are wired together — here, `EnhancedAzureRAGOrchestrator.__init__` |
| **BM25** | Best Matching 25 — a probabilistic relevance ranking algorithm; "keyword" half of hybrid search |
| **Vector / semantic search** | Retrieval via cosine similarity of embeddings |
| **Hybrid search** | Combination of BM25 keyword scoring and vector cosine — Azure AI Search supports both natively |
| **Embedding** | A high-dimensional vector representation of text (here, 3072-dim from `text-embedding-3-large`) |
| **Chunk** | A passage of a document indexed as a unit (~1000 chars, 150 overlap by default) |
| **C4** | Context-Containers-Components-Code — architecture diagramming method |
| **IaC** | Infrastructure as Code — declarative provisioning (here: Bicep) |
| **Bicep** | Azure's declarative IaC language; compiles to ARM JSON |
| **ACR** | Azure Container Registry |
| **App Service** | Azure's PaaS for hosting web apps and containers |
| **Cosmos Gremlin** | Cosmos DB's graph API, speaks the Gremlin query language |
| **DOCX / PPTX** | Microsoft Word / PowerPoint Open XML formats |
| **CRUD** | Create / Read / Update / Delete |
| **OpenAPI / Swagger** | Spec + UI for documenting REST APIs — FastAPI generates both at `/api/docs` |

---

[← Back to KT Index](./README.md) | **Session 1 of 4** | [Session 2 → Ingestion & Retrieval](./session_2_ingestion_retrieval.md)
