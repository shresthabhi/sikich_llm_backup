[< Back to Documentation Hub](../../documentation_guide.md) | [< Back to Core Overview](./directory_map.md)
***

# Core Logic Diagram: IngestService

This diagram details the structure of the `IngestService` class, which is responsible for the entire file ingestion and processing pipeline.

```mermaid
classDiagram
    direction TB

    class IngestService {
        <<Service>>
        -MetadataRepository metadata_repo
        -BlobRepository blob_repo
        -AzureSearch vector_store
        -SmartChunker text_splitter
        -MultiFormatProcessor file_processor
        -DeduplicationService dedup_service
        -LLMProvider llm_provider
        -GraphRepository graph_repo
        -SearchClient search_client

        +ingest_and_index(files, tags, progress_callback) dict
        #_process_single_file(file, tags, idx, total, progress_cb, step_callback) dict
        #_retrieve_chunks_for_file(file_hash, filename, min_chunks) list
        #_generate_and_save_summary(file_hash, version, metadata_obj) void
        #_extract_and_save_entities(file_hash, version, metadata_obj) void
        #_populate_graph(file_hash, version, metadata_obj) void
        #_extract_dynamic_graph(file_hash, version, metadata_obj) void
        #_delete_chunks_from_index(file_hash) int
        #_rechunk_and_reindex(file_hash, version, metadata_obj) void
        +process_single_duplicate(file, file_hash, action, new_tags) dict
    }

    class FileMetadata {
        <<Model>>
        +file_hash
        +original_filename
        +processing_versions
        +short_summary
        +long_summary
        +extracted_entities
        +chunk_ids
    }

    class MultiFormatProcessor {
        <<Helper>>
        +load_document(path, type)
    }

    class DeduplicationService {
        <<Helper>>
        +calculate_hash(bytes) str
        +check_duplicate(hash) tuple
    }

    class SmartChunker {
        <<Helper>>
        +split_documents(docs) List[Document]
    }

    class DynamicGraphExtractor {
        <<Helper>>
        +extract_and_upsert(chunks, file_hash) dict
    }

    IngestService --> FileMetadata : Creates and updates
    IngestService --> MultiFormatProcessor : Uses
    IngestService --> DeduplicationService : Uses
    IngestService --> SmartChunker : Uses (text_splitter)
    IngestService --> DynamicGraphExtractor : Creates lazily
```

### Class Description

The `IngestService` orchestrates the complex process of turning a raw user-uploaded file into a fully indexed and enriched entity in the system.

- **Dependencies**: Initialized with repositories, vector store, text splitter (`SmartChunker`), file processor, dedup service, LLM provider, optional graph repo, and the raw `SearchClient` (needed for chunk deletion during re-chunking).

- **Public Methods**:
    - `ingest_and_index()`: The primary public method. Iterates through uploaded files and calls `_process_single_file()` for each, collecting results. Supports a `progress_callback` for legacy UI progress updates.

- **Internal (Protected) Methods**:
    - `_process_single_file()`: Main workflow for a single file. Now accepts an optional `step_callback(filename, step_id, state, message)` parameter for SSE streaming. Fires callbacks at 7 steps: `hash`, `extract`, `upload`, `chunk`, `summary`, `entities`, `graph`.
    - `_generate_and_save_summary()`: Calls the fast LLM to generate short (3 sentences) and long (2-3 paragraphs) summaries. Stamps `processing_versions["summarization"]`.
    - `_extract_and_save_entities()`: Calls the fast LLM to extract 5 structured entity fields: `client_name`, `project_name`, `technologies`, `total_value`, `effective_date`. Stamps `processing_versions["entity_extraction"]`.
    - `_populate_graph()`: Creates structured graph vertices (Client, Project, Technology, Document) and edges from extracted entities. Stamps `processing_versions["graph_population"]`.
    - `_extract_dynamic_graph()`: **NEW** Runs `DynamicGraphExtractor` on all chunks for a file, writing arbitrary entities and `MENTIONED_IN` edges to the graph. Stamps `processing_versions["dynamic_graph_extraction"]`. Wraps errors in `try/except` — never breaks the pipeline.
    - `_retrieve_chunks_for_file()`: Retrieves indexed chunks using multiple search strategies. Falls back to blob download if the vector store yields nothing.
    - `_delete_chunks_from_index()`: **NEW** Scans all Azure AI Search documents, finds those whose JSON `metadata` field contains the given `file_hash`, and deletes them in batches of 1000. Raises `RuntimeError` if `search_client` is not configured.
    - `_rechunk_and_reindex()`: **NEW** Full re-chunk pipeline: download blob → delete old index chunks → load document → annotate metadata → re-chunk with `SmartChunker` → re-index → stamp version. Raises on failure (unlike other enrichment methods which swallow errors). Called by `ReprocessingService` for `process_name="chunking"`.

---

## `_process_single_file()` Pipeline — with SSE Step Callbacks

```mermaid
sequenceDiagram
    participant C as Caller
    participant PSF as _process_single_file()
    participant CB as step_callback (optional)
    participant DS as DeduplicationService
    participant FP as MultiFormatProcessor
    participant BR as BlobRepository
    participant SC as SmartChunker
    participant LLM as LLMProvider (fast)
    participant GR as GraphRepository

    C->>PSF: (file, tags, idx, total, progress_cb, step_callback?)

    PSF->>CB: ("hash", "start", "Computing file hash")
    PSF->>DS: calculate_hash(file.getvalue())
    DS-->>PSF: file_hash
    PSF->>DS: check_duplicate(file_hash)
    DS-->>PSF: (is_dup=False, existing=None)
    PSF->>CB: ("hash", "done", "abc123ef4...")

    PSF->>CB: ("extract", "start", "Extracting text")
    PSF->>FP: load_document(tmp_path, file_type)
    FP-->>PSF: documents
    PSF->>CB: ("extract", "done", "24 page(s) extracted")

    PSF->>CB: ("upload", "start", "Uploading to storage")
    PSF->>BR: upload(file_bytes, blob_name)
    BR-->>PSF: OK
    PSF->>CB: ("upload", "done", "1024 KB uploaded")

    PSF->>CB: ("chunk", "start", "Chunking & indexing")
    PSF->>SC: split_documents(documents)
    SC-->>PSF: chunks (with H1/H2/H3 metadata)
    Note over PSF: vector_store.add_documents(chunks)
    PSF->>CB: ("chunk", "done", "47 chunks indexed")

    PSF->>CB: ("summary", "start", "Generating summary")
    PSF->>LLM: _generate_and_save_summary(...)
    LLM-->>PSF: short_summary, long_summary
    PSF->>CB: ("summary", "done", "Summary first 100 chars...")

    PSF->>CB: ("entities", "start", "Extracting entities")
    PSF->>LLM: _extract_and_save_entities(...)
    LLM-->>PSF: extracted_entities
    PSF->>CB: ("entities", "done", "Client: Acme Corp")

    opt graph_repo configured
        PSF->>CB: ("graph", "start", "Populating knowledge graph")
        PSF->>GR: _populate_graph(...)
        GR-->>PSF: OK
        PSF->>CB: ("graph", "done", "Graph updated")
        PSF->>GR: _extract_dynamic_graph(...)
        GR-->>PSF: stats
    end

    Note over PSF: metadata_repo.save(file_metadata.to_dict())
    PSF-->>C: {status: 'processed', message: ..., chunks: N}
```

---

## `_rechunk_and_reindex()` Pipeline

```mermaid
flowchart TD
    A["_rechunk_and_reindex(file_hash, version, metadata_obj)"] --> B["metadata_repo.get_by_hash(file_hash)"]
    B --> C{blob_name found?}
    C -- No --> ERR1["raise ValueError"]
    C -- Yes --> D["blob_repo.download(blob_name)"]
    D --> E{blob data downloaded?}
    E -- No --> ERR2["raise ValueError"]
    E -- Yes --> F["_delete_chunks_from_index(file_hash)"]
    F --> G["Write blob to temp file"]
    G --> H["file_processor.load_document(tmp_path, file_type)"]
    H --> I["Annotate each doc with file-level metadata"]
    I --> J["SmartChunker.split_documents(documents)"]
    J --> K["vector_store.add_documents(chunks)"]
    K --> L["metadata_obj.chunk_ids = new_chunk_ids"]
    L --> M["metadata_obj.processing_versions['chunking'] = version"]
    M --> N["Return — caller persists metadata"]
    F --> FE{delete fails?}
    FE -- Yes --> G

    style ERR1 fill:#ff4444,color:#fff
    style ERR2 fill:#ff4444,color:#fff
```

**Important**: `_rechunk_and_reindex()` raises on failure (it does NOT swallow exceptions). The `ReprocessingService` catches the exception and records the file in the `failed` list. This is intentional — a failed re-chunk should not silently leave the index in an inconsistent state.

---

## `step_callback` Contract

The `step_callback` parameter added to `_process_single_file()` has this signature:

```python
step_callback(filename: str, step_id: str, state: str, message: str) -> None
```

| `step_id` | Order | `state="start"` message | `state="done"` message (example) |
| :--- | :--- | :--- | :--- |
| `hash` | 1 | `"Computing file hash"` | `"abc123ef4..."` |
| `extract` | 2 | `"Extracting text"` | `"24 page(s) extracted"` |
| `upload` | 3 | `"Uploading to storage"` | `"1024 KB uploaded"` |
| `chunk` | 4 | `"Chunking & indexing"` | `"47 chunks indexed"` |
| `summary` | 5 | `"Generating summary"` | First 100 chars of short summary |
| `entities` | 6 | `"Extracting entities"` | `"Client: Acme Corp"` |
| `graph` | 7 | `"Populating knowledge graph"` | `"Graph updated"` |

The internal `_cb()` helper wraps every `step_callback` call in a `try/except Exception: pass`, so a crashing callback can never break the ingestion pipeline. The callback must be thread-safe (it is called from a `threading.Thread` in the SSE upload endpoint).

---

## Related Documentation

- [Core Directory Map](./directory_map.md)
- [Orchestrator Logic](./logic_orchestrator.md) — how `search_client` and `SmartChunker` are passed to `IngestService`
- [Processing Deep Dive](./deep_dive_processing.md) — `SmartChunker` and `DynamicGraphExtractor` internals
- [File Upload Flow (SSE)](../use-cases/file_upload_flow.md) — how `step_callback` powers the real-time upload progress panel
- [Reprocessing Flow](../use-cases/reprocessing_flow.md) — how `_rechunk_and_reindex` and `_extract_dynamic_graph` are triggered

***
[< Back to Documentation Hub](../../documentation_guide.md) | [< Back to Core Overview](./directory_map.md)
