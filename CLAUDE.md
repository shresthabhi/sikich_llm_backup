# CLAUDE.md — Sikich Assistant Project Guide

> **Purpose**: Complete reference for Claude Code sessions. Read this before touching any code.
> **Architecture docs**: `docs/image_documentation/` — deep-dives on every module.

---

## 1. Project Overview

**Sikich Assistant** is an enterprise RAG system on Microsoft Azure with:
- Document ingestion (multi-format, dedup, chunking, vector indexing)
- AI Q&A via LangGraph agent with 14 tools
- Knowledge graph (Cosmos DB Gremlin, optional)
- Document generation from DOCX templates
- React SPA frontend + FastAPI backend

**Stack**: Python (FastAPI), React (Vite + TypeScript), Azure OpenAI, Azure AI Search, Azure Blob Storage, Azure Table Storage, Azure Cosmos DB (Gremlin, optional)

---

## 2. Build & Run Commands

```bash
source .venv/bin/activate          # activate Python venv
pip install -r requirements.txt    # install backend deps
uvicorn api.main:app --reload      # run FastAPI backend (port 8000)

cd frontend && npm install         # install frontend deps
cd frontend && npm run dev         # run Vite dev server (port 5173)
cd frontend && npm run build       # build SPA → api/static/

python test_document_generation.py # test doc generation
```

---

## 3. Environment Variables (.env)

```env
# Azure OpenAI
AZURE_OPENAI_API_KEY=
AZURE_OPENAI_ENDPOINT=
AZURE_OPENAI_CHAT_DEPLOYMENT_SMART=     # gpt-4 (default: smart)
AZURE_OPENAI_CHAT_DEPLOYMENT_FAST=      # gpt-35-turbo
AZURE_OPENAI_EMBEDDING_DEPLOYMENT=      # text-embedding-3-large

# Azure AI Search
AZURE_SEARCH_ENDPOINT=
AZURE_SEARCH_KEY=
AZURE_SEARCH_INDEX_NAME=

# Azure Storage
AZURE_STORAGE_CONNECTION_STRING=
AZURE_STORAGE_CONTAINER=               # default: "landing"
AZURE_METADATA_TABLE_NAME=

# Azure Cosmos DB Gremlin (optional — enables knowledge graph)
COSMOS_GREMLIN_ENDPOINT=
COSMOS_GREMLIN_KEY=
COSMOS_GREMLIN_DATABASE=
COSMOS_GREMLIN_GRAPH=

# Advanced Retrieval (all optional — sensible defaults apply)
RETRIEVAL_HYBRID_SEARCH_ENABLED=true   # BM25+vector hybrid (default on)
RETRIEVAL_QUERY_REWRITING_ENABLED=false # LLM query variants (default off)
RETRIEVAL_RERANKING_ENABLED=false      # Re-rank candidate pool (default off)
RETRIEVAL_CANDIDATE_COUNT=50           # Candidates to fetch before re-ranking
RETRIEVAL_TOP_K=5                      # Final chunks returned to LLM
COHERE_API_KEY=                        # If set, uses CohereReranker instead of LLMReranker
COHERE_RERANK_MODEL=rerank-english-v3.0

# Logging
SIKICH_LOG_LEVEL=INFO                  # DEBUG | INFO | WARNING | ERROR
```

---

## 4. Directory Map ("Where do I find X?")

```
Project_v1/
├── api/                              # FastAPI layer
│   ├── main.py                       # App assembly, middleware, SPA serving
│   ├── config.py                     # API config
│   ├── dependencies.py               # get_orchestrator() DI function
│   ├── middleware/                   # cors.py, error_handler.py, logging.py
│   ├── routers/                      # Endpoint handlers (documents, query, graph)
│   │   ├── documents.py              # Upload, list, search, delete, tag, generate
│   │   ├── query.py                  # /query, /query/agent, /query/stream
│   │   └── graph.py                  # /graph/overview, /graph/node/{id}
│   └── schemas/                      # Pydantic request/response models
│       ├── responses.py              # APIResponse(.ok/.fail), SourceCard
│       ├── query.py                  # QueryRequest, QueryResult
│       └── documents.py              # Upload, tag, generate schemas
│
├── core/                             # Business logic
│   ├── orchestrator.py               # Facade — single entry point for all services
│   ├── config/
│   │   └── settings.py               # Settings class, all env vars, graph_enabled property
│   ├── models/
│   │   └── metadata.py               # FileMetadata — canonical data model
│   ├── llm/
│   │   └── provider.py               # LLMProvider — smart/fast/embedding models
│   ├── agent/
│   │   ├── agent_executor.py         # RAGAgent (LangGraph), AgentState, MAX_TOOL_CALLS=5
│   │   ├── tools.py                  # 13 @tool functions + Pydantic schemas + ALL_TOOLS
│   │   └── prompts.py                # AGENT_SYSTEM_PROMPT
│   ├── services/
│   │   ├── base_service.py           # BaseService — logging & error helpers
│   │   ├── ingest_service.py         # IngestService — upload/chunk/embed/enrich pipeline
│   │   ├── query_service.py          # QueryService — RAG ask(), ask_agent(), SAS URLs
│   │   ├── file_service.py           # FileService — list/delete/tag/search/bulk ops
│   │   ├── document_service.py       # DocumentService — template doc generation
│   │   └── reprocessing_service.py   # ReprocessingService — backfill enrichment
│   ├── repositories/
│   │   ├── base_repository.py        # Abstract: MetadataRepository, BlobRepository
│   │   ├── metadata_repository.py    # AzureTableMetadataRepository (wraps manager)
│   │   ├── metadata_manager.py       # FileMetadataManager — direct Table Storage ops
│   │   ├── blob_repository.py        # AzureBlobRepository — Blob Storage ops + SAS
│   │   └── graph_repository.py       # GraphRepository — Cosmos DB Gremlin ops
│   ├── retrieval/                        # Advanced retrieval pipeline (NEW)
│   │   ├── __init__.py
│   │   ├── advanced_retriever.py     # AdvancedRetriever — orchestrates full pipeline
│   │   ├── query_rewriter.py         # QueryRewriter — LLM multi-query expansion
│   │   └── reranker.py               # LLMReranker + CohereReranker
│   ├── processing/
│   │   ├── file_processor.py         # MultiFormatProcessor — unified markdown parsing (DI for pdf/docx/pptx/img, pandas for xlsx/csv), tiered fallback
│   │   ├── deduplication.py          # DeduplicationService (SHA-256 hash check)
│   │   ├── chunker.py                # SmartChunker — MarkdownHeader + RecursiveChar (NEW)
│   │   └── graph_extractor.py        # DynamicGraphExtractor — LLM entity/rel extraction (NEW)
│   ├── document_generation/
│   │   ├── document_generator.py     # Generate DOCX from template + variables
│   │   └── template_manager.py       # Load & parse templates from filesystem
│   └── utils/
│       └── logger.py                 # setup_logger() — rotating file + console
│
├── frontend/src/
│   ├── App.tsx                        # Routes: /chat, /files, /documents, /explorer
│   ├── components/
│   │   ├── chat/                      # MessageList, MessageBubble, SourceCard, ChatInput, AgentToggle
│   │   ├── files/                     # UploadDropzone, FileTable, FilterBar, InsightsCard, ReprocessPanel
│   │   ├── documents/                 # GenerateForm
│   │   ├── graph/                     # ExplorerPage (knowledge graph viz)
│   │   ├── layout/                    # Header
│   │   └── ui/                        # Shared: Button, Input, Modal, Badge, Dropdown
│   ├── stores/
│   │   ├── fileStore.ts               # Files, search, filter, pagination state; uploadSession (SSE upload progress)
│   │   └── chatStore.ts               # Messages, streaming state, abortController (stream cancellation)
│   ├── api/
│   │   └── graph.ts                   # GraphQL queries for graph operations
│   ├── types/                         # TypeScript definitions
│   └── hooks/                         # Custom React hooks (useAsk, useDocuments)
│
├── templates/
│   ├── schemas/*.json                 # Variable schemas for templates
│   └── docx/*.docx                    # DOCX template files
│
├── deployment/
│   ├── Dockerfile                     # Python 3.11 + build frontend → /static
│   ├── docker-compose.yml
│   └── azure/                         # Bicep IaC + deploy.sh
│
├── docs/image_documentation/          # Deep-dive docs (SEE SECTION 10)
├── logs/                              # sikich_rag_YYYYMMDD.log (auto-rotating)
└── Files/                             # Sample documents & POC files
```

---

## 5. Core Data Model

**`FileMetadata`** (`core/models/metadata.py`) — single source of truth for all file records.

| Field Category | Fields |
|----------------|--------|
| **Core** | `file_hash`, `original_filename`, `file_size`, `file_type`, `upload_timestamp`, `blob_name`, `status` |
| **Standard** | `tags`, `chunk_ids`, `uploader`, `error_message` |
| **Enrichment** | `short_summary`, `long_summary`, `extracted_entities`, `custom_fields`, `processing_versions` |
| **Generated Docs** | `document_id`, `template_id`, `generation_date`, `client_name`, `document_type`, `variables_used` |

**Serialization methods**:
- `.to_table_entity()` → dict for Azure Table Storage (JSON-encodes lists/dicts)
- `.from_table_entity(entity)` → FileMetadata (handles missing columns gracefully)
- `.to_dict()` → plain Python dict (no JSON encoding)

**`processing_versions`**: tracks enrichment steps applied. Current known keys and values:
- `"chunking"`: `"v2_smart_headers"` (SmartChunker — MarkdownHeader+RecursiveChar). Old docs have `"v1_markdown_headers"` (misnomer — was plain RecursiveChar).
- `"summarization"`: `"v1_gpt35_fast"`
- `"entity_extraction"`: `"v4_null_sanitized"` (category Pydantic schema + structured output + NullSanitizingBase placeholder cleanup, gpt-4). Old docs: `"v3_category_schema"`, `"v2_enriched"`, `"v1_gpt35_fast"`.
- `"classification"`: `"v3_contrastive_signals"` (full-text + gpt-4 + density-based advisory signals + contrastive blurbs + disambiguation rules). Old docs: `"v2_fulltext_smart"`, `"v1_gpt35_fast"`.
- `"graph_population"`: `"v1_initial"`
- `"dynamic_graph_extraction"`: `"v1"`

---

## 6. API Endpoints Reference

All endpoints are under `/api`. Responses wrapped in `APIResponse` (`.ok(data)` / `.fail(message)`).

| Method | Path | Handler | Service |
|--------|------|---------|---------|
| POST | `/documents/upload` | `documents.py` | IngestService |
| POST | `/documents/upload/stream` | `documents.py` | IngestService (SSE) |
| GET | `/documents` | `documents.py` | FileService |
| GET | `/documents/search` | `documents.py` | MetadataRepository |
| POST | `/documents/bulk-delete` | `documents.py` | FileService |
| POST | `/documents/bulk-tag` | `documents.py` | FileService |
| GET | `/documents/{file_hash}` | `documents.py` | QueryService |
| POST | `/documents/{file_hash}/tags` | `documents.py` | FileService |
| DELETE | `/documents/{file_hash}` | `documents.py` | FileService |
| POST | `/documents/generate` | `documents.py` | DocumentService |
| POST | `/query` | `query.py` | QueryService |
| POST | `/query/agent` | `query.py` | QueryService → RAGAgent |
| POST | `/query/stream` | `query.py` | QueryService (SSE) |
| POST | `/query/agent/stream` | `query.py` | QueryService → RAGAgent (SSE) |
| GET | `/graph/overview` | `graph.py` | GraphRepository |
| GET | `/graph/node/{node_id}` | `graph.py` | GraphRepository |
| POST | `/reprocess` | `documents.py` | ReprocessingService |
| GET | `/health` | `main.py` | — |

---

## 7. Services Quick Reference

All services inherit `BaseService` and are wired in `core/orchestrator.py`.

| Service | Key Methods | Azure Services |
|---------|-------------|----------------|
| **IngestService** | `ingest_and_index()`, `process_single_duplicate()`, `_generate_and_save_summary()`, `_extract_and_save_entities()`, `_populate_graph()`, `_extract_dynamic_graph()`, `_rechunk_and_reindex()`, `_delete_chunks_from_index()` | Blob, Search, Table, Cosmos (opt) |
| **QueryService** | `ask()`, `ask_agent()`, `ask_stream()`, `ask_agent_stream()`, `get_document_view_url()` | Search, OpenAI, Blob |
| **FileService** | `list_files()`, `delete_file()`, `update_file_tags()`, `search_files()`, `bulk_delete_files()`, `bulk_tag_files()` | Table, Blob, Search, Cosmos (opt) |
| **DocumentService** | `store_generated_document_metadata()`, `list_templates()` | Table |
| **ReprocessingService** | `submit_reprocessing_job(process_name, target_version, file_hashes)` | Table + all enrichment |

Enrichment method signature (IngestService): `_method(file_hash, version, metadata_obj: FileMetadata)` — always 3 args.

---

## 8. Repository Pattern

```
base_repository.py (Abstract: MetadataRepository, BlobRepository)
    ↓
metadata_repository.py (AzureTableMetadataRepository — adapter)
    ↓
metadata_manager.py (FileMetadataManager — direct Table Storage implementation)
```

Adding a new abstract method → change all 3 files.

**GraphRepository** (`graph_repository.py`): standalone, not in base_repository chain.
- Lazy connection: client created on first `run_gremlin_query()` call
- Vertices: Client, Project, Technology, Document (partition key = label)
- Edges: HAS_DOCUMENT, DESCRIBES_PROJECT, HAS_PROJECT, USES_TECHNOLOGY
- Gated by `settings.graph_enabled` (requires both endpoint + key)

---

## 9. Agent System

**RAGAgent** (`core/agent/agent_executor.py`):
- Built on LangGraph `StateGraph`
- Max 5 tool calls per query (`MAX_TOOL_CALLS = 5`)
- Receives last 10 chat messages as context
- State: `messages`, `tool_calls_count`, `sources`

**14 Tools** (`core/agent/tools.py`):
1. `search_documents` — semantic vector search. `exhaustive=True` overrides k→20 for "list all" coverage queries.
2. `list_files` — list docs, filter by tags
3. `get_file_info` — metadata for specific file
4. `compare_documents` — compare 2–5 docs
5. `summarize_document` — fresh LLM summary (slow)
6. `list_templates` — available doc templates
7. `generate_document` — create doc from template
8. `extract_sow_variables` — extract variables from a reference document. `focus_area` param selects extraction schema: `"billing and scope"` (default), `"project summary"`, `"financial terms"`, or any custom string.
9. `extract_document_structure` — reads H1/H2/H3 header metadata from SmartChunker chunks in Azure AI Search; returns deduplicated section outline. No LLM call, no blob download. Use before `extract_sow_variables` for "like X" doc generation requests.
10. `get_precomputed_summary` — cached summary (fast, no LLM call)
11. `run_graph_query` — raw Gremlin traversal
12. `get_client_overview` — all docs/projects/tech for a client
13. `find_similar_projects` — projects using specific technology
14. `get_collection_insights` — analyze collection for patterns & gaps

Tools use global `get_orchestrator()` / `set_orchestrator()` in `tools.py`.

**Agent prompt** (`core/agent/prompts.py`): generic, no hardcoded product/client names. Contains Completeness and Coverage Rules (multi-angle exhaustive search, frequency notation, explicit limit message) and a 9-step document generation workflow (structure → variables → generate).

**Adding a tool**:
1. Add Pydantic input schema class in `tools.py`
2. Add `@tool(args_schema=MySchema)` function
3. Add to `ALL_TOOLS` list
4. Document in `AGENT_SYSTEM_PROMPT` in `prompts.py`

---

## 10. Documentation Reference (`docs/image_documentation/`)

Use these docs instead of re-reading source files:

| Doc File | What it covers |
|----------|----------------|
| `architecture/system_architecture.md` | C4 diagram, full system overview |
| `core/directory_map.md` | Core layer file map |
| `core/internal_dependencies.md` | Which modules depend on which |
| `core/deep_dive_agent.md` | Agent executor & LangGraph graph |
| `core/deep_dive_config.md` | Settings class & env vars |
| `core/deep_dive_repositories.md` | Repository pattern & all repos |
| `core/deep_dive_services.md` | All services & their methods |
| `core/deep_dive_models.md` | FileMetadata model in full detail |
| `core/deep_dive_document_generation.md` | Template + doc generator |
| `core/deep_dive_llm.md` | LLMProvider, model strategy |
| `core/deep_dive_processing.md` | File processor & deduplication |
| `core/deep_dive_utils.md` | Logger setup |
| `core/logic_orchestrator.md` | Orchestrator init & delegation |
| `core/logic_ingest_service.md` | Full ingestion pipeline logic |
| `core/logic_query_service.md` | RAG query pipeline logic |
| `core/logic_file_service.md` | File management logic |
| `core/logic_rag_agent.md` | Agent loop & state machine |
| `core/logic_llm_provider.md` | LLM model selection logic |
| `api/directory_map.md` | API layer file map |
| `api/deep_dive_routers.md` | All router endpoints |
| `api/deep_dive_middleware.md` | CORS, error handler, logging |
| `api/deep_dive_schemas.md` | Request/response schema detail |
| `api/logic_upload_documents.md` | Upload endpoint flow |
| `api/logic_query_stream.md` | SSE streaming logic |
| `api/logic_get_orchestrator.md` | DI pattern for orchestrator |
| `api/internal_dependencies.md` | API internal dependency map |
| `frontend/directory_map.md` | Frontend file map |
| `frontend/deep_dive_components.md` | All React components |
| `frontend/deep_dive_stores.md` | State management (fileStore, chatStore) |
| `frontend/deep_dive_api.md` | Frontend API client |
| `frontend/deep_dive_hooks.md` | Custom hooks (useAsk, useDocuments) |
| `frontend/deep_dive_types.md` | TypeScript type definitions |
| `frontend/logic_use_ask.md` | Chat flow logic |
| `frontend/logic_use_documents.md` | Document generation flow |
| `frontend/internal_dependencies.md` | Frontend internal dependency map |
| `deployment/directory_map.md` | Deployment files |
| `deployment/deep_dive_azure.md` | Azure Bicep IaC detail |
| `deployment/logic_dockerfile.md` | Docker build steps |
| `deployment/logic_deploy_sh.md` | Deployment script logic |
| `use-cases/file_upload_flow.md` | End-to-end upload sequence |
| `use-cases/chat_flow.md` | End-to-end chat sequence |
| `use-cases/reprocessing_flow.md` | Reprocessing job flow |
| `use-cases/document_triggers_analysis.md` | Doc generation triggers |

---

## 11. Key Pipelines (Summary)

### Upload Pipeline
```
POST /api/documents/upload
→ IngestService.ingest_and_index()
  → SHA-256 hash (DeduplicationService)
  → Check duplicate (MetadataRepository)
  → Load & extract text (MultiFormatProcessor — unified markdown-with-tables)
  → Cache parsed markdown to blob {file_hash}_parsed.md (parse-once, reused by all enrichment)
  → Upload blob (BlobRepository)
  → Chunk & index (SmartChunker + AzureSearch)
  → Save metadata (MetadataRepository)
  → Optional: summarize, classify, extract entities, populate graph, dynamic graph extraction
```

**Unified parsing (MultiFormatProcessor):** every loader returns markdown-with-tables so chunking, entity extraction, and anonymization consume one consistent structure.
- DI-eligible (pdf, docx, pptx, html, images) → Azure Document Intelligence (`load()`, markdown + tables), tiered fallback DI → native structured (python-docx/python-pptx) → OCR → raise.
- Excel (xlsx/xls) → pandas/openpyxl → markdown table per sheet (sheet name = H2), DI fallback for merged/complex layout.
- csv → pandas → markdown table; txt/md → native text; legacy `.doc/.ppt` → flagged (re-save to ooxml).
- File type detected from upload filename extension, with magic-byte sniff fallback (`filetype` lib).

**Parse-once cache (D5):** `_load_full_document_text()` reads `{file_hash}_parsed.md` first (no re-parse); on miss it re-parses the original blob and backfills the cache. Classification + entity extraction + anonymization all reuse this one parse → 1 DI call per doc, identical text everywhere. `parsed_blob_name` stored on FileMetadata; deleted with the doc.

### Streaming Upload Pipeline (SSE)
```
POST /api/documents/upload/stream  (multipart/form-data — same fields as /upload)
→ Read all file bytes upfront (async, in the route handler)
→ Return StreamingResponse (text/event-stream)
  → Background threading.Thread processes files one at a time
  → step_callback puts events into a Queue
  → Sync generator reads Queue, yields SSE events:
      start → file_start → step_start/step_done × N → file_done → summary → [DONE]
  → Heartbeat sent every 120 s of queue inactivity
```
SSE step order per file: **hash → extract → upload → chunk → summary → classify → entities → graph**
(Classify runs BEFORE entities — entities are category-specific, so the category must be known first.)
Frontend: `uploadDocumentsStream()` in `api/documents.ts` → `useUploadStream()` hook → `useFileStore.uploadSession` → `UploadProgressPanel` in `UploadDropzone.tsx`

### Agent Query Pipeline
```
POST /api/query/agent
→ QueryService.ask_agent(query, chat_history)
  → RAGAgent.invoke()
    → LangGraph loop (max 5 iterations):
      agent node → tool calls → tool node → back to agent
    → Extract final AI message + sources from ToolMessages
```

### Reprocessing Pipeline
```
POST /api/reprocess {process_name, target_version, file_hashes}
→ ReprocessingService.submit_reprocessing_job()
  → find_files_without_version() → list targets
  → For each: reconstruct FileMetadata(**metadata)
  → Call IngestService enrichment method (3-arg signature)
  → Update processing_versions in metadata
```

Supported `process_name` values:
| Value | What it does |
|---|---|
| `"summarization"` | Re-generates short + long summary |
| `"classification"` | Re-classifies doc category (full-text, gpt-4) |
| `"entity_extraction"` | Re-extracts category-specific entities (Pydantic schema). Auto-classifies first if the doc has no category. |
| `"reclassify_and_extract"` | Combined backfill: classify then extract, in order (recommended for old corpus) |
| `"graph_population"` | Re-creates structured Client/Project/Tech/Doc vertices |
| `"dynamic_graph_extraction"` | Runs LLM entity/rel extraction on chunks → Gremlin |
| `"chunking"` | Re-downloads blob, re-chunks with SmartChunker, re-indexes |

### Advanced Retrieval Pipeline
```
QueryService._retrieve(query, k)
  → AdvancedRetriever.retrieve(query, k, file_filter)
    → QueryRewriter.rewrite(query)        [if RETRIEVAL_QUERY_REWRITING_ENABLED]
    → AzureSearch hybrid search           [RETRIEVAL_HYBRID_SEARCH_ENABLED, default ON]
    → Deduplicate by (file_hash, content[:100])
    → LLMReranker or CohereReranker       [if RETRIEVAL_RERANKING_ENABLED]
    → Return top-k
```

---

## 12. Common Gotchas

| Issue | Cause & Fix |
|-------|-------------|
| `APIResponse` has no `.error()` | Use `.fail(message)` not `.error()` |
| Enrichment method signature | Always `(file_hash, version, metadata_obj: FileMetadata)` — 3 args |
| ReprocessingService gets raw dicts | Must reconstruct `FileMetadata(**metadata)` from stored dicts before passing to enrichment |
| `save_metadata()` with dicts/lists | Must manually `json.dumps()` all dict/list fields before saving to Table Storage |
| Graph not initialized | Check `settings.graph_enabled` (requires both COSMOS_GREMLIN_ENDPOINT and COSMOS_GREMLIN_KEY) |
| Context loss in multi-turn chat | `chat_history` (last 10 messages) must be passed through to `RAGAgent.invoke()` |
| `_rechunk_and_reindex` raises on failure | Unlike other enrichment methods (which swallow errors), re-chunking raises — callers must wrap in try/except |
| `_delete_chunks_from_index` needs `search_client` | Raises `RuntimeError` if `search_client` not injected. Pass it from orchestrator. |
| Old docs have `"chunking": "v1_markdown_headers"` | Despite the name, these were chunked with plain `RecursiveCharacterTextSplitter`. Reprocess with `target_version="v2_smart_headers"` to upgrade. |
| `SmartChunker` falls back for non-markdown docs | If no `#` headers are found, it behaves identically to `RecursiveCharacterTextSplitter` — this is expected. |
| `step_callback` in `_process_single_file()` | Swallows its own exceptions internally — it will never crash the ingestion pipeline. It must be thread-safe (called from a `threading.Thread` in the SSE endpoint). |
| SSE upload endpoint reads files before the generator | `await f.read()` must happen in the `async` route function, not inside the sync `event_generator()`. The thread has no access to the async context. |
| `useFileStore.uploadSession` | Pre-populated with all file names as `"queued"` at `onStart` (before any file is processed). Files transition to `"active"` on `file_start`, then `"done"/"skipped"/"failed"` on `file_done`. `setUploadSession(null)` clears the panel. |
| `extract_document_structure` returns `has_structure=False` | Document was indexed before SmartChunker, or has no `#` headers. Reprocess with `process_name="chunking", target_version="v2_smart_headers"` to populate H1/H2/H3 metadata. |
| `search_documents` `exhaustive=True` ignores `k` | By design — overrides to `effective_k=20`. Do not pass `k` when using `exhaustive=True`; it will be ignored. |
| `extract_sow_variables` `focus_area` changes search query too | The vector search query used to retrieve chunks is also tailored per `focus_area`, not just the extraction prompt. A wrong `focus_area` may retrieve off-topic chunks before extraction even starts. |
| Agent prompt has no hardcoded product/client names | `prompts.py` is now fully generic. Do not add product names (Filevine, Litify, etc.) back — use generic placeholders in examples. |
| Stream not cancelled on "New Chat" / Escape | `clearMessages()` calls `abortStream()` internally. `useAsk` creates a fresh `AbortController` per mutation and passes `ctrl.signal` to `streamQuery()`. Escape triggers `abortStream()` via a `keydown` listener in `ChatPage` (guarded by `isLoading`). Abort errors are silently swallowed — no toast shown. |

---

## 13. Adding New Things (Recipes)

### New Agent Tool
1. `core/agent/tools.py`: Add Pydantic schema + `@tool` function + add to `ALL_TOOLS`
2. `core/agent/prompts.py`: Document in `AGENT_SYSTEM_PROMPT`

### New API Endpoint
1. `api/routers/<file>.py`: Add route function, call orchestrator
2. `api/main.py`: Include router if new file
3. Wrap response in `APIResponse.ok(data)` or `APIResponse.fail(message)`

### New Service
1. Create `core/services/my_service.py` inheriting `BaseService`
2. Wire in `core/orchestrator.py` `__init__()`
3. Expose public method(s) via orchestrator

### New Metadata Field
1. `core/models/metadata.py`: Add field to `FileMetadata`
2. `to_table_entity()`: Serialize if dict/list
3. `from_table_entity()`: Handle missing gracefully

### New Abstract Repository Method
1. `core/repositories/base_repository.py`: Add to abstract class
2. `core/repositories/metadata_repository.py`: Add delegation
3. `core/repositories/metadata_manager.py`: Add Azure implementation

---

## 14. Azure Services Cheat Sheet

| Service | Client Class | Key Config | Used In |
|---------|-------------|------------|---------|
| Azure OpenAI | `AzureChatOpenAI`, `AzureOpenAIEmbeddings` | `AZURE_OPENAI_*` | LLMProvider |
| Azure AI Search (LangChain) | `AzureSearch` | `AZURE_SEARCH_*` | IngestService, QueryService, FileService |
| Azure AI Search (SDK) | `SearchClient` | `AZURE_SEARCH_*` | orchestrator.search_client → IngestService (chunk deletion) |
| Azure Blob Storage | `BlobServiceClient` | `AZURE_STORAGE_CONNECTION_STRING` | BlobRepository |
| Azure Table Storage | `TableServiceClient` | `AZURE_STORAGE_CONNECTION_STRING` + `AZURE_METADATA_TABLE_NAME` | MetadataManager |
| Cosmos DB Gremlin | `gremlinpython` client | `COSMOS_GREMLIN_*` | GraphRepository |

---

## 15. Logging

Logs: `logs/sikich_rag_YYYYMMDD.log` (rotating daily)
Set level: `SIKICH_LOG_LEVEL=DEBUG` in `.env`
Add logger: `from core.utils.logger import setup_logger; logger = setup_logger(__name__)`
