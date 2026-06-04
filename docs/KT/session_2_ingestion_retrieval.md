# Session 2 — Ingestion & Retrieval Pipeline

## Learning outcomes

After this session you should be able to:

1. **Trace** a file from `multipart/form-data` upload → indexed vectors → metadata row, naming each layer it touches.
2. **Explain** every enrichment step (summary, entities, classification, structured graph, dynamic graph) and what `processing_versions` records.
3. **Describe** the advanced retrieval pipeline (query rewriting → hybrid search → dedup → reranking) and why each stage is gated behind a flag.
4. **Read** an SSE event sequence and tell which `step_callback` fired it.
5. **Trigger** a reprocessing job and predict which method runs and what it stamps.
6. **Recognize** the half-dozen gotchas that bite when you're modifying ingestion or retrieval (3-arg signature, raises-vs-swallows, search_client requirement, …).

---

## 1. Framing — the question this session answers

> *How does a PDF become a searchable answer?*

The shortest version: SHA-256 hash → text extraction → blob upload → chunk → embed + index → save metadata → optional enrichments. Then at query time: rewrite query → hybrid search → dedup → optional rerank → return top-k.

That's a lot of moving parts. The goal of this session is not to memorize them — it's to know *where each step lives* and *why each is the way it is*.

---

## 2. The upload pipeline — end to end

Entry point: `IngestService.ingest_and_index()` in `core/services/ingest_service.py:84`.

For a single file, control flows through `_process_single_file()` at L172. Eight steps. Numbered to match the comments in the code.

```mermaid
sequenceDiagram
    actor User
    participant FE as Frontend
    participant API as POST /api/documents/upload[/stream]
    participant IS as IngestService._process_single_file
    participant Dedup as DeduplicationService
    participant Meta as MetadataRepository
    participant Proc as MultiFormatProcessor
    participant Blob as BlobRepository
    participant Chunk as SmartChunker
    participant VDB as Azure AI Search

    User->>FE: drops file
    FE->>API: multipart/form-data
    API->>IS: ingest_and_index(files, tags)

    IS->>Dedup: 1. calculate_hash(bytes) — SHA-256
    Dedup-->>IS: file_hash

    IS->>Meta: 2. check_duplicate(hash)
    alt is duplicate
        Meta-->>IS: existing metadata
        IS-->>FE: status='duplicate' (user must decide)
    else new file
        Meta-->>IS: None
        IS->>Proc: 3a. detect_file_type(name, bytes)
        IS->>Proc: 3b. load_document(tmp_path, type)
        Note over Proc: Doc Intelligence → Unstructured → PyPDF → OCR (PDF only)
        Proc-->>IS: List[Document]

        IS->>Blob: 4. upload(bytes, blob_name="{hash}_{filename}")
        Blob-->>IS: ok

        IS->>IS: 5. annotate each doc with file_hash, document_id, is_anonymized=false
        IS->>Chunk: 6. split_documents(documents)
        Note over Chunk: Stage 1: MarkdownHeaderTextSplitter (#, ##, ###)<br/>Stage 2: RecursiveCharacterTextSplitter<br/>Tables: extracted, never split mid-row

        IS->>VDB: 7. add_documents(chunks) — embeds & indexes
        VDB-->>IS: indexed_ids
        IS->>VDB: 7b. patch is_anonymized='false' on all chunks

        IS->>IS: 8a. _generate_and_save_summary (short + long, fast LLM)
        IS->>IS: 8b. _extract_and_save_entities (5 fields, fast LLM)
        IS->>IS: 8c. _classify_document_type (SOW/MSA/NDA/etc, fast LLM)
        opt graph_repo configured
            IS->>IS: 8d. _populate_graph (Client/Project/Tech vertices)
            IS->>IS: 8e. _extract_dynamic_graph (LLM entities/relations)
        end

        IS->>Meta: 9. save(file_metadata.to_dict())
    end
```

> Source diagram (more detail): [`docs/image_documentation/use-cases/file_upload_flow.md`](../image_documentation/use-cases/file_upload_flow.md).

### 2.1 SHA-256 deduplication

`DeduplicationService.calculate_hash()` (`core/processing/deduplication.py:19`) — straight `hashlib.sha256()` over raw bytes. The hash becomes the file's stable identity for the rest of its lifetime: it's the partition key in Table Storage, the prefix on the blob name, and the value stored on every chunk's metadata in Azure AI Search.

```python
# core/processing/deduplication.py L19-31
def calculate_hash(self, file_bytes: bytes) -> str:
    """Calculate SHA-256 hash of file contents."""
    hash_obj = hashlib.sha256()
    hash_obj.update(file_bytes)
    return hash_obj.hexdigest()
```

`check_duplicate(file_hash)` returns `(True, existing_metadata)` if the hash already exists. The router-level handler then asks the user whether to skip / update tags / force reupload.

### 2.2 Multi-format text extraction

`MultiFormatProcessor` (`core/processing/file_processor.py`) supports six categories: pdf, word, powerpoint, excel, text, image.

PDFs go through a fallback chain (L100-152):

1. **Azure Document Intelligence** (if configured) — markdown output, table-aware.
2. **UnstructuredFileLoader** — legacy, decent on many PDFs.
3. **PyPDFLoader** — last-resort text extraction.
4. **OCR** (pytesseract) — only fires if the prior loaders returned almost nothing AND the file is large enough that "no text" is suspicious.

Office formats use Unstructured loaders with one notable Word fallback (`_load_word`, L154-206): if `UnstructuredWordDocumentLoader` raises a specific table-parsing AttributeError, we fall back to direct `python-docx` extraction. This is a load-bearing workaround — older `.docx` files from Sikich's archive trip the Unstructured table parser regularly.

The output is always `List[Document]` (langchain `Document` objects with `page_content` and `metadata`).

### 2.3 Blob upload

```python
# core/services/ingest_service.py L223-228
# 3. Upload to Blob Storage
blob_name = f"{file_hash}_{file.name}"
file.seek(0)
_cb("upload", "start", "Uploading to storage")
self.blob_repo.upload(file.getvalue(), blob_name)
```

The blob name is `{file_hash}_{original_filename}` — guaranteed unique by the hash prefix, human-readable by the suffix. Stored in the container named by `AZURE_STORAGE_CONTAINER` (default `"landing"`).

### 2.4 SmartChunker — two stages plus table protection

The text splitter on `orchestrator.text_splitter` is a `SmartChunker`, not a plain `RecursiveCharacterTextSplitter`. Same interface (`split_documents()`), different behavior.

**Stage 1: MarkdownHeaderTextSplitter** splits on `#`, `##`, `###` boundaries. Header text is kept *and* propagated as metadata keys (`H1`, `H2`, `H3`) so downstream tools can filter or boost by section.

**Stage 2: RecursiveCharacterTextSplitter** runs on any chunk still larger than `chunk_size` (default 1000) after Stage 1. Chunks with no markdown headers pass directly through Stage 2.

**Table preservation:** before splitting, a regex (`_TABLE_RE`) extracts markdown tables (header row + separator + data rows), replaces them with placeholders, splits, then re-inserts. Tables are never cut mid-row.

```python
# core/processing/chunker.py L19-22
_TABLE_RE = re.compile(
    r'(\|[^\n]+\|\n\|[-:| ]+\|\n(?:\|[^\n]+\|\n?)+)',
    re.MULTILINE,
)
```

Why this matters at retrieval time: when the agent calls `extract_document_structure` (Session 3), it relies on those H1/H2/H3 metadata keys. If a doc was indexed before SmartChunker landed (`processing_versions["chunking"] == "v1_markdown_headers"`, which is misnamed — that version was actually plain `RecursiveCharacterTextSplitter`), the H-keys are missing and the tool returns `has_structure=False`. Reprocess with `target_version="v2_smart_headers"` to upgrade. (See §9 below.)

> Deep-dive: [`docs/image_documentation/core/deep_dive_chunker.md`](../image_documentation/core/deep_dive_chunker.md).

### 2.5 Embed + index

```python
# core/services/ingest_service.py L242-247
_cb("chunk", "start", "Chunking & indexing")
chunks = self.text_splitter.split_documents(documents)
for chunk in chunks:
    chunk.metadata['is_anonymized'] = 'false'
indexed_ids = self.vector_store.add_documents(chunks)
self._patch_anonymization_field(indexed_ids, 'false')
```

`vector_store` is the langchain `AzureSearch` wrapper. `add_documents(chunks)` does three things in one call: embed each chunk via `text-embedding-3-large`, write the chunk to the search index, and return the IDs.

The `_patch_anonymization_field()` call after is important. Azure AI Search's langchain integration writes chunk metadata into a JSON-encoded `metadata` field, but `is_anonymized` and `document_category` are also **top-level filterable fields** so we can use OData filters (`is_anonymized eq 'false'`) at retrieval time. The patch step copies metadata values to those top-level fields. The orchestrator's `_ensure_anonymization_index_field()` and `_ensure_document_category_index_field()` (Session 1) make sure those fields exist on the index schema.

### 2.6 FileMetadata save

```python
# core/services/ingest_service.py L251-262
file_metadata = FileMetadata(
    file_hash=file_hash,
    original_filename=file.name,
    file_size=len(file.getvalue()),
    file_type=file_type,
    tags=tags or [],
    blob_name=blob_name,
    chunk_ids=chunk_ids,
    status='indexed',
    upload_timestamp=datetime.utcnow().isoformat(),
    processing_versions={"chunking": "v2_smart_headers", "embedding": "v1_text-embedding-3-large"},
)
```

`FileMetadata` is the canonical model — see §3. The save itself happens at L307 after enrichments run, so the persisted row already contains summary, entities, classification, and graph stamps when it hits Table Storage.

> Full ingestion logic doc: [`docs/image_documentation/core/logic_ingest_service.md`](../image_documentation/core/logic_ingest_service.md).

---

## 3. The metadata model — `FileMetadata`

`core/models/metadata.py` defines a Pydantic model that's the single source of truth. It covers uploaded documents, generated documents, and anonymization fields all in one schema.

```python
# core/models/metadata.py L9-55 (excerpt)
class FileMetadata(BaseModel):
    # Core
    file_hash: str
    original_filename: str = ""
    file_size: int = 0
    file_type: str = ""
    upload_timestamp: str = ""
    blob_name: str = ""
    status: str = "pending"

    # Standard optional
    tags: List[str] = Field(default_factory=list)
    chunk_ids: List[str] = Field(default_factory=list)

    # Enrichment
    short_summary: str = ""
    long_summary: str = ""
    extracted_entities: Dict[str, Any] = Field(default_factory=dict)
    custom_fields: Dict[str, Any] = Field(default_factory=dict)
    processing_versions: Dict[str, str] = Field(default_factory=dict)

    # Anonymization
    anonymized_blob_name: str = ""
    anonymized_chunk_ids: List[str] = Field(default_factory=list)
    anonymization_stats: Dict[str, Any] = Field(default_factory=dict)

    # Document classification
    document_category: str = ""

    # Generated-document fields
    document_id: str = ""
    template_id: str = ""
    # ...
```

### 3.1 Three serialization paths

```
to_table_entity()    → Azure Table Storage entity dict
                       (lists/dicts JSON-encoded; PartitionKey=file_hash, RowKey=upload_timestamp)
from_table_entity()  → reverse, gracefully handles missing columns
to_dict()            → plain Python dict (no JSON encoding)
```

The Table-Storage path JSON-encodes lists and dicts because Table Storage doesn't support nested types. `from_table_entity()` calls a `_safe_json_loads` helper that returns the field's default on parse failure — this lets old rows (written before fields existed) load cleanly.

### 3.2 `processing_versions` — the bookkeeping that enables backfills

Every enrichment step writes a key into this dict on success. Today's known keys and values:

| Key | Current value | What's stamped on success |
|-----|---------------|---------------------------|
| `chunking` | `"v2_smart_headers"` | SmartChunker has run |
| `embedding` | `"v1_text-embedding-3-large"` | Default embedding model used |
| `summarization` | `"v1_gpt35_fast"` | Short + long summary generated |
| `entity_extraction` | `"v2_enriched"` | 5+ entity fields extracted |
| `classification` | `"v1_gpt35_fast"` | Document category assigned (SOW/MSA/etc) |
| `graph_population` | `"v1_initial"` | Structured Client/Project/Tech vertices created |
| `dynamic_graph_extraction` | `"v1"` | LLM-driven entity/relation extraction run |
| `anonymization` | `"v1"` (or job-specific) | V2 redaction applied with approved names |

Old documents have `chunking: "v1_markdown_headers"` — that label is misnamed; those rows were chunked with plain `RecursiveCharacterTextSplitter` before SmartChunker landed. Reprocess with `target_version="v2_smart_headers"` to upgrade.

> Deep-dive on the model: [`docs/image_documentation/core/deep_dive_models.md`](../image_documentation/core/deep_dive_models.md).

---

## 4. Repository pattern in practice

Session 1 introduced the abstract → adapter → impl chain. Here's where the abstraction earns its keep — the reprocessing flow.

```python
# core/repositories/base_repository.py L149-161
@abstractmethod
def find_files_without_version(self, process_name: str, target_version: str) -> List[Dict]:
    """
    Find files that do not have a specific processing version stamped.
    """
    pass
```

The adapter (`AzureTableMetadataRepository`) delegates to the manager (`FileMetadataManager`), which scans Table Storage and parses each row's `processing_versions` JSON to find rows lacking the requested version. Service code (`ReprocessingService`, §10) calls the abstract method without knowing or caring it's Table Storage underneath.

If Sikich migrates to Postgres, only the manager-layer query changes — a `WHERE processing_versions->>process_name IS DISTINCT FROM target_version`. The abstract contract is identical.

### 4.1 The three repos in current use

| Repo | Abstract | Adapter | Impl |
|------|----------|---------|------|
| Metadata | `MetadataRepository` (`base_repository.py:7`) | `AzureTableMetadataRepository` (`metadata_repository.py`) | `FileMetadataManager` (`metadata_manager.py`) |
| Blob | `BlobRepository` (`base_repository.py:179`) | `AzureBlobRepository` (`blob_repository.py`) | (same file — uses Azure SDK directly) |
| Graph | (none — standalone) | (none) | `GraphRepository` (`graph_repository.py`, lazy-connect) |
| Template | (none — standalone) | (none) | `TemplateRepository` (`template_repository.py`) |

Adding a new abstract method on `MetadataRepository` means editing all three of: `base_repository.py`, `metadata_repository.py`, `metadata_manager.py`. Always all three.

> Deep-dive: [`docs/image_documentation/core/deep_dive_repositories.md`](../image_documentation/core/deep_dive_repositories.md).

---

## 5. Enrichment hooks — the four (now five) optional steps

After the core ingest path, several enrichments run. Each is best-effort except chunking. All share the same 3-argument signature so they can be dispatched generically by `ReprocessingService`.

```
def _enrichment(self, file_hash: str, version: str, metadata_obj: FileMetadata) -> None
```

### 5.1 `_generate_and_save_summary` (`ingest_service.py:413`)

Pulls chunks for the file via `_retrieve_chunks_for_file()` (multi-strategy search), concatenates `page_content`, sends the first 8000 chars to the **fast** LLM for a 3-sentence short summary, and the first 16000 chars for a 2-3 paragraph long summary. Limits configurable via `SUMMARY_SHORT_CHARS` / `SUMMARY_LONG_CHARS`.

Sets `metadata_obj.short_summary`, `metadata_obj.long_summary`, and stamps `processing_versions["summarization"] = version`.

**Swallows exceptions** — failure logs an error and returns; the file is still indexed.

### 5.2 `_extract_and_save_entities` (`ingest_service.py:446`)

Asks the fast LLM to extract a JSON object with: `client_name`, `project_name`, `technologies`, `total_value`, `effective_date`, `billing_rates`, `billing_type`, `key_deliverables`, `project_duration`, `payment_terms`. Limit: `ENTITY_EXTRACTION_CHARS` (default 20000).

Two important details:
1. The prompt explicitly anchors the LLM: *"Filevine, Litify, Actionstep, Neos, CasePeer are technology VENDORS, not clients. The client is usually the law firm or company the SOW is ultimately serving."* This is a real Sikich domain concern — early entity extraction kept labeling vendors as clients.
2. After parsing the JSON, the extracted `client_name` is **promoted to a top-level metadata field** (`metadata_obj.client_name = ...`) so it's queryable and shows up directly in file listings.

**Swallows exceptions.**

### 5.3 `_classify_document_type` (`ingest_service.py:494`)

A second fast-LLM call asks the model to pick exactly one of: SOW, MSA, Change Order, Meeting Notes, NDA, Proposal, Invoice, Data Map, Risk Register, Training Material, Other. The result lands in `metadata_obj.document_category` and gets **patched onto every already-indexed chunk** as a top-level filterable field — so retrieval can filter `document_category eq 'SOW'`.

Normalizes loose responses: tries exact match first, then prefix match, falls back to "Other".

**Swallows exceptions.**

### 5.4 `_populate_graph` (`ingest_service.py:546`)

Only fires if `self.graph_repo` is set. Builds:

- **Document** vertex (pk=`Document`, id=`file_hash`)
- **Client** vertex (pk=`Client`, id=`client_{slug}`) + edge `HAS_DOCUMENT` from Client → Document
- **Project** vertex (pk=`Project`) + edges `DESCRIBES_PROJECT` (Doc → Project) and `HAS_PROJECT` (Client → Project)
- **Technology** vertices (pk=`Technology`, one per tech) + edges `USES_TECHNOLOGY` (Doc → Tech)

Stamps `processing_versions["graph_population"]`. Caller wraps in try/except so a graph failure doesn't block ingestion.

### 5.5 `_extract_dynamic_graph` (`ingest_service.py:599`)

Runs **after** `_populate_graph` so the Document vertex already exists. Calls `DynamicGraphExtractor` (`core/processing/graph_extractor.py`), which iterates the document's chunks and asks the fast LLM to extract any entity/relationship from each. Results are upserted into Gremlin under whatever labels the LLM chose. Stamps `processing_versions["dynamic_graph_extraction"]`.

**Swallows exceptions** — explicit comment: *"Do not raise — enrichment methods must not break the ingestion pipeline."* Caller wraps in try/except too (belt and suspenders).

### 5.6 The exception that proves the rule: `_rechunk_and_reindex`

The only enrichment method that **raises on failure**. Covered in §9.

---

## 6. The advanced retrieval pipeline

Switch from "ingest" to "ask". Entry point: `QueryService._retrieve(query, k)` wraps `AdvancedRetriever.retrieve()` with a fallback to `vector_store.similarity_search()` if the pipeline fails entirely.

```mermaid
sequenceDiagram
    participant QS as QueryService / search_documents tool
    participant AR as AdvancedRetriever
    participant QR as QueryRewriter (optional)
    participant VS as Azure AI Search
    participant RR as Reranker (optional)

    QS->>AR: retrieve(query, k=5, filters=...)
    
    AR->>AR: build OData filter<br/>(is_anonymized + optional doc_category)
    
    alt query_rewriting_enabled
        AR->>QR: rewrite(query)
        QR-->>AR: [original, variant1, variant2, variant3]
    else
        Note over AR: queries = [original]
    end
    
    loop for each query variant
        alt hybrid_search_enabled
            AR->>VS: similarity_search(q, k=fetch_count, search_type="hybrid", filters=...)
        else
            AR->>VS: similarity_search(q, k=fetch_count, filters=...)
        end
        VS-->>AR: candidates
    end
    
    AR->>AR: deduplicate by (file_hash, content[:100])
    
    opt file_filter
        AR->>AR: filter by filename substring
    end
    
    alt reranking_enabled and len(deduped) > k
        AR->>RR: rerank(query, deduped, top_k=k)
        Note over RR: LLMReranker (default)<br/>or CohereReranker if COHERE_API_KEY set
        RR-->>AR: top-k re-ordered
    else
        Note over AR: return deduped[:k]
    end
    
    AR-->>QS: top-k Documents
```

> Source diagram: [`docs/image_documentation/use-cases/advanced_retrieval_flow.md`](../image_documentation/use-cases/advanced_retrieval_flow.md).

### 6.1 Defaults today

```python
# core/config/settings.py L71-75
self.retrieval_query_rewriting_enabled = os.getenv("RETRIEVAL_QUERY_REWRITING_ENABLED", "true") ...   # default ON
self.retrieval_hybrid_search_enabled   = os.getenv("RETRIEVAL_HYBRID_SEARCH_ENABLED",   "true") ...   # default ON
self.retrieval_reranking_enabled       = os.getenv("RETRIEVAL_RERANKING_ENABLED",       "false") ...  # default OFF
self.retrieval_candidate_count         = int(os.getenv("RETRIEVAL_CANDIDATE_COUNT",     "50"))
self.retrieval_top_k                   = int(os.getenv("RETRIEVAL_TOP_K",               "10"))
```

Hybrid + rewriting are essentially "free" at the search side — hybrid is a single Azure AI Search parameter, rewriting fans out one extra fast-LLM call per query. Reranking is gated because it adds an LLM-or-Cohere call per **post-search** request, with a real cost when you're in the agent loop and might hit retrieval multiple times.

### 6.2 Filter handling — `is_anonymized` and `document_category`

```python
# core/retrieval/advanced_retriever.py L63-71
filter_parts = []
filter_parts.append("is_anonymized eq 'true'" if anonymized_only else "is_anonymized eq 'false'")
if doc_category:
    filter_parts.append(
        f"(document_category eq '{doc_category}' or document_category eq '' or document_category eq null)"
    )
combined_filter = " and ".join(filter_parts)
```

Two design decisions hide here:
1. **`is_anonymized` always filtered** — by default we return original chunks, never anonymized placeholders. Switching to anonymized-only is explicit (`anonymized_only=True`).
2. **`document_category` filter includes empty/null values** — so we don't miss un-classified chunks (or chunks indexed before classification was added). Conservative by default.

### 6.3 The two rerankers

Both implement the abstract `Reranker.rerank(query, documents, top_k)` interface (`core/retrieval/reranker.py:13`).

**`LLMReranker`** (default if reranking enabled): one LLM call. Sends all N candidates as numbered excerpts, asks for a JSON array of indices ordered most-to-least relevant. Falls back to `documents[:top_k]` on parse failure. No external dependency.

**`CohereReranker`**: uses Cohere's dedicated rerank API (`rerank-english-v3.0` by default). Strictly better quality than LLMReranker on most retrieval-evaluation benchmarks. Requires `COHERE_API_KEY`. The `import cohere` is inside `__init__` so missing the package doesn't crash at module import time.

The orchestrator's `_build_advanced_retriever()` picks Cohere if the key is set, LLMReranker otherwise.

### 6.4 The fallback

`QueryService._retrieve()` wraps the call in try/except. If `AdvancedRetriever.retrieve()` raises, it falls back to `vector_store.similarity_search(query, k=k)`. This is intentional: retrieval failure should degrade gracefully — a worse answer is better than no answer.

> Retrieval deep-dives: [`docs/image_documentation/core/deep_dive_retrieval.md`](../image_documentation/core/deep_dive_retrieval.md), [`docs/image_documentation/core/logic_advanced_retriever.md`](../image_documentation/core/logic_advanced_retriever.md).

---

## 7. SSE streaming upload — `POST /api/documents/upload/stream`

Why SSE here: a single multi-file upload can take minutes (Doc Intelligence parsing + LLM enrichments per file). Users want per-file, per-step progress.

### 7.1 The architecture — async route + sync generator + threading.Thread + Queue

The hard constraint: **the async route must read all file bytes before the generator starts**, because the background thread cannot `await`. So the structure is:

```
async def upload_documents_stream(files, tags):                # async route
    file_adapters = [UploadFileAdapter(f.filename, await f.read()) for f in files]
    return StreamingResponse(event_generator(), media_type="text/event-stream")

def event_generator():                                          # sync generator
    q = Queue()
    SENTINEL = object()
    
    def step_callback(name, step, state, message):              # called from thread
        q.put({"type": ..., ...})
    
    def processing_thread():                                    # daemon thread
        for adapter in file_adapters:
            ingest_service._process_single_file(
                adapter, ..., step_callback=step_callback
            )
        q.put(SENTINEL)
    
    Thread(target=processing_thread, daemon=True).start()
    
    while True:
        try:
            item = q.get(timeout=120)
            if item is SENTINEL: break
            yield f"data: {json.dumps(item)}\n\n"
        except Empty:
            yield 'data: {"type":"heartbeat"}\n\n'
    
    yield "data: [DONE]\n\n"
```

Source: `api/routers/documents.py:70-186`.

### 7.2 Step events fired per file

`_process_single_file` calls `step_callback` with `"start"` then `"done"` at each major step. Step IDs in order:

```
hash → extract → upload → chunk → summary → entities → classify → graph
```

Each becomes an SSE message of type `step_start` or `step_done`. The frontend's `useUploadStream` hook translates these into `fileStore.updateUploadFile()` calls that drive the `UploadProgressPanel`.

### 7.3 The full event sequence per session

```
start                       (with total file count)
  file_start                (file 1 begins)
    step_start: hash
    step_done:  hash
    step_start: extract
    step_done:  extract
    ... (upload, chunk, summary, entities, classify, graph) ...
  file_done                 (status: processed | skipped | failed)
  file_start                (file 2)
    ...
  file_done
summary                     (final counts)
[DONE]
```

If the queue is silent for 120 seconds, a `heartbeat` event keeps the connection alive.

### 7.4 Job History integration

If `JobHistoryService` is configured, the SSE endpoint creates a persistent job record at `start`, updates progress per file, and marks complete at `summary`. This is what powers the global "background jobs" UI in the frontend (Session 4).

> Detailed sequence with frontend wiring: [`docs/image_documentation/use-cases/file_upload_flow.md`](../image_documentation/use-cases/file_upload_flow.md). Frontend hook: [`docs/image_documentation/frontend/logic_upload_stream.md`](../image_documentation/frontend/logic_upload_stream.md).

---

## 8. The destructive operation — `_rechunk_and_reindex`

This is the only enrichment method that **raises on failure**. Worth understanding why and how it differs.

```python
# core/services/ingest_service.py L693-779 (excerpt)
def _rechunk_and_reindex(self, file_hash: str, version: str, metadata_obj: FileMetadata):
    """
    Pipeline:
      1. Download original file from blob storage
      2. Delete existing chunks from the vector index
      3. Load and re-chunk with SmartChunker
      4. Index new chunks
      5. Stamp processing_versions["chunking"] = version
    """
```

### 8.1 Why this one raises

Re-chunking is **destructive** — step 2 deletes the old chunks before step 4 indexes the new ones. If a silent failure left the deletion done but the re-indexing skipped, the file would be un-searchable, and we'd have no way to know without inspecting the index. Raising forces the caller to see the failure and respond.

The other enrichments — summary, entities, classification, graph — are **additive**. A failed summary leaves the doc fully indexed; the next run can retry. A failed re-chunk does not.

### 8.2 `_delete_chunks_from_index` — needs the raw `search_client`

```python
# core/services/ingest_service.py L637-691 (excerpt)
def _delete_chunks_from_index(self, file_hash: str) -> int:
    if not self.search_client:
        raise RuntimeError(
            "search_client not configured — cannot delete chunks from index. "
            "Pass search_client= when constructing IngestService."
        )
    
    ids_to_delete = []
    for result in self.search_client.search(search_text="*", select=["id", "metadata"]):
        meta = json.loads(result.get("metadata") or "{}")
        if meta.get("file_hash") == file_hash:
            ids_to_delete.append(result["id"])
    
    # Delete in batches of 1000 (Azure Search limit per request)
    ...
```

The langchain `AzureSearch` wrapper doesn't expose the raw search/delete primitives we need (filtering by a value inside a JSON metadata field). So the orchestrator constructs a raw `azure.search.documents.SearchClient` and passes it to `IngestService` separately. If `search_client` is missing, this method raises at the start with a clear message.

### 8.3 The caller protocol

`_rechunk_and_reindex` raises on failure. `ReprocessingService` (§10) handles the exception. Every other enrichment swallows. **Callers must know which is which**, especially if you write something that calls these directly outside the reprocessing path.

---

## 9. Reprocessing — `POST /api/reprocess`

Body: `{"process_name": "...", "target_version": "...", "file_hashes": [...] (optional)}`

The endpoint dispatches to `ReprocessingService.submit_reprocessing_job()` (`core/services/reprocessing_service.py:23`).

### 9.1 The dispatch table

```python
# core/services/reprocessing_service.py L68-102 (excerpt)
if process_name == "chunking":
    self.ingest_service._rechunk_and_reindex(file_hash, target_version, metadata_obj)
elif process_name == "summarization":
    self.ingest_service._generate_and_save_summary(file_hash, target_version, metadata_obj)
elif process_name == "entity_extraction":
    self.ingest_service._extract_and_save_entities(file_hash, target_version, metadata_obj)
elif process_name == "graph_population":
    self.ingest_service._populate_graph(file_hash, target_version, metadata_obj)
elif process_name == "dynamic_graph_extraction":
    self.ingest_service._extract_dynamic_graph(file_hash, target_version, metadata_obj)
elif process_name == "classification":
    self.ingest_service._classify_document_type(file_hash, target_version, metadata_obj)
elif process_name == "anonymization":
    # delegates to NameListService — Session 4
    ...
```

### 9.2 The reconstruct-from-dict gotcha

`metadata_repo.find_files_without_version()` returns plain dicts. `ReprocessingService` reconstructs a `FileMetadata` instance before passing to enrichment methods:

```python
# core/services/reprocessing_service.py L66
metadata_obj = FileMetadata(**metadata)
```

Skip this and the enrichment will fail with attribute errors (the methods read `metadata_obj.original_filename`, `metadata_obj.processing_versions[...]`, etc.). This is a real footgun if you write your own dispatch code.

### 9.3 Verifying the stamp

```python
# core/services/reprocessing_service.py L106-110
if metadata_obj.processing_versions.get(process_name) == target_version:
    success = True
else:
    failed.append({"file_hash": file_hash, "reason": f"{process_name} failed internally (check logs)"})
```

Because the additive enrichments swallow exceptions, the dispatcher can't trust "it returned, so it succeeded." It re-checks the version stamp after the call. If it matches, persist the updates; if not, mark this file as failed.

### 9.4 What gets persisted back

```python
# core/services/reprocessing_service.py L113-129
updates = {
    "short_summary":      metadata_obj.short_summary,
    "long_summary":       metadata_obj.long_summary,
    "extracted_entities": metadata_obj.extracted_entities,
    "client_name":        metadata_obj.client_name,
    "document_category":  metadata_obj.document_category,
    "processing_versions": metadata_obj.processing_versions,
}
if process_name == "chunking":
    updates["chunk_ids"] = metadata_obj.chunk_ids   # re-chunking replaces these
if process_name == "anonymization":
    updates["anonymized_blob_name"] = metadata_obj.anonymized_blob_name
    updates["anonymized_chunk_ids"] = metadata_obj.anonymized_chunk_ids
    updates["anonymization_stats"]  = metadata_obj.anonymization_stats
self.metadata_repo.update_metadata(file_hash, updates)
```

`update_metadata()` is the abstract method that does a partial merge — only the listed fields are touched.

> Logic doc: [`docs/image_documentation/core/logic_reprocessing_service.md`](../image_documentation/core/logic_reprocessing_service.md). Use-case flow: [`docs/image_documentation/use-cases/reprocessing_flow.md`](../image_documentation/use-cases/reprocessing_flow.md).

---

## 10. Key design decisions and the "why"

### 10.1 SHA-256 as the file identity, not a separate UUID

**Decision:** `file_hash` is the partition key in Table Storage, the prefix on every blob name, and the value carried on every chunk's metadata.

**Why:** Deduplication and identity are the same property. Two uploads of the same bytes are guaranteed to collide on the hash, so a uniqueness constraint comes for free, and there's no chance of two records pointing at the same blob.

### 10.2 SmartChunker, not pure RecursiveCharacter

**Decision:** Two-stage chunker (`MarkdownHeaderTextSplitter` → `RecursiveCharacterTextSplitter`) with explicit table preservation.

**Why:** Documents from Document Intelligence come back as markdown with structure. Chunking on character boundaries alone loses the H1/H2/H3 metadata that lets retrieval and the agent's `extract_document_structure` tool reason about sections. Tables in particular are unsplittable without losing meaning — the regex extraction guarantees they survive intact.

### 10.3 `processing_versions` as bookkeeping, not workflow state

**Decision:** Each enrichment writes a string into a dict on the metadata. There's no central workflow/state machine.

**Why:** Enrichments are independent. Adding a new one (say, "tone analysis v1") shouldn't require modifying a workflow definition. Stamping a version on success is enough — `find_files_without_version` finds backfill candidates by simple dict membership. Cost is no audit trail of *when* things ran (no `summarization_at` timestamp) — accepted; commits to git plus rotating logs cover the audit case.

### 10.4 Most enrichments swallow exceptions, `_rechunk_and_reindex` raises

**Decision:** Best-effort additive enrichments don't crash the pipeline; destructive operations do.

**Why:** A failed summary is a missing summary. A failed re-chunk with successful deletion is an un-searchable file. The asymmetric handling matches the asymmetric blast radius. Callers must know which is which.

### 10.5 Hybrid search ON by default; reranking OFF by default

**Decision:** Hybrid (BM25 + vector) is the default search type. Reranking is opt-in.

**Why:** Hybrid is essentially free server-side and improves recall on domain-specific or term-heavy queries (Sikich documents are full of those). Reranking adds an LLM call per retrieve, with real cost amplified by the agent's potential multi-call loop.

### 10.6 Query rewriting ON by default

**Decision:** Default `RETRIEVAL_QUERY_REWRITING_ENABLED=true`, fan out one query into four (original + 3 variants).

**Why:** Most user queries are short and underspecified. Three variants triple the recall surface for one fast-LLM call. The deduplicate step downstream collapses overlap. This is a tested empirical default — turn it off only if you're cost-bound.

### 10.7 Unified retrieval entry point with graceful fallback

**Decision:** `QueryService._retrieve` wraps `AdvancedRetriever.retrieve()` with a fallback to `vector_store.similarity_search()`.

**Why:** A retrieval failure (Cohere outage, LLM rate limit, parse failure) should degrade to a worse answer, not no answer. The fallback is the safety net.

### 10.8 SSE: async-route reads bytes, sync generator runs the thread

**Decision:** `await f.read()` happens in the async route function before `event_generator()` is returned. Threads can't `await`.

**Why:** It's tempting to read the bytes lazily inside the thread to start the response sooner. That approach breaks because FastAPI's `UploadFile` reading is async-only. The current pattern is the simplest one that works without a custom file-handle adapter.

### 10.9 Reconstruct `FileMetadata` from dict in reprocessing

**Decision:** `FileMetadata(**metadata)` at the start of every reprocessing iteration.

**Why:** Repository methods return dicts (Pydantic-agnostic). Enrichment methods take Pydantic objects. The reconstruction is the seam. If you write your own bulk-enrichment, mirror this — pass dicts straight in and you'll get attribute errors.

### 10.10 Patch top-level fields after indexing (`is_anonymized`, `document_category`)

**Decision:** After `vector_store.add_documents(chunks)` returns IDs, immediately patch `is_anonymized` (and later `document_category`) at the top level.

**Why:** OData filters in Azure AI Search can only target top-level fields, not values inside a JSON `metadata` blob. The langchain wrapper writes metadata into a JSON field. The patch step is the bridge so retrieval can filter `is_anonymized eq 'false'`.

---

## 11. Integration points, dependencies, and gotchas

### 11.1 Internal dependencies (Session-2 surface)

- `IngestService` ← injected at orchestrator init with: `metadata_repo`, `blob_repo`, `vector_store`, `text_splitter` (SmartChunker), `file_processor`, `dedup_service`, `llm_provider`, `graph_repo` (optional), `search_client` (raw, for chunk deletion), `name_list_service` (optional, for anonymization v2).
- `AdvancedRetriever` ← injected with: `vector_store`, `query_rewriter` (optional), `reranker` (optional), and config flags from `Settings`.
- `ReprocessingService` ← receives `metadata_repo` + `ingest_service`.

### 11.2 External dependencies

| Service | Required for ingest? | Required for retrieval? |
|---------|---------------------|--------------------------|
| Azure OpenAI (chat fast + embeddings) | Yes | Yes |
| Azure AI Search | Yes | Yes |
| Azure Blob Storage | Yes | Read-only (SAS URLs) |
| Azure Table Storage | Yes (metadata) | Yes (lookups) |
| Azure Document Intelligence | Optional (PDF quality) | No |
| Azure Cosmos Gremlin | Optional (graph enrichment) | No |
| Cohere | Optional (better rerank) | Optional |

### 11.3 Gotchas

- **3-arg signature on every enrichment method**: `(file_hash, version, metadata_obj: FileMetadata)`. Always Pydantic, not dict. Reconstruct via `FileMetadata(**metadata)` if you have a dict.
- **`_rechunk_and_reindex` raises**; every other enrichment swallows. Asymmetric error handling.
- **`_delete_chunks_from_index` needs `search_client` injected.** Raises `RuntimeError` on missing. Pass `search_client=` when constructing `IngestService`.
- **Old docs have `chunking: "v1_markdown_headers"`** — that name is misleading; those rows were chunked with plain `RecursiveCharacterTextSplitter`. Reprocess to `v2_smart_headers` to get H1/H2/H3 metadata.
- **`extract_document_structure` agent tool needs SmartChunker output.** Without H-keys it returns `has_structure=False`. Reprocess upstream to fix it.
- **`SmartChunker` falls back to `RecursiveCharacterTextSplitter` for non-markdown docs** with no `#` headers. This is by design; just know that for plain-text PDFs there's no H-metadata.
- **The SSE async route MUST `await f.read()` before the generator starts.** Threads have no async context.
- **`step_callback` swallows its own exceptions internally.** It will not crash ingestion. It must also be thread-safe (called from a daemon thread).
- **`processing_versions.get(process_name)` is the success signal in reprocessing.** The dispatcher re-checks the stamp because enrichments swallow.
- **Reranking off by default.** If you turn it on without setting `COHERE_API_KEY`, you'll get `LLMReranker` — fine, but it's a fast-LLM call per query. Watch your bill.
- **Query rewriting ON by default** — surprising if you read CLAUDE.md, which says off. Real code is `RETRIEVAL_QUERY_REWRITING_ENABLED` defaults to `"true"`. Disable explicitly if you don't want it.
- **Default `top_k` is 10.** CLAUDE.md says 5 — wrong. The agent's `search_documents` tool default is also 5 internally, but the retrieval pipeline returns up to 10.
- **`_quick_extract_client_name`** (`ingest_service.py:327`) is a separate fast-LLM call that runs *before* full entity extraction in some flows (e.g., anonymization seeding). Don't conflate it with `_extract_and_save_entities`.

---

## 12. References

### From `docs/image_documentation/`

- [File Upload Flow (sequence)](../image_documentation/use-cases/file_upload_flow.md)
- [Advanced Retrieval Flow (sequence)](../image_documentation/use-cases/advanced_retrieval_flow.md)
- [Reprocessing Flow (sequence)](../image_documentation/use-cases/reprocessing_flow.md)
- [Ingest Service Logic](../image_documentation/core/logic_ingest_service.md)
- [Advanced Retriever Logic](../image_documentation/core/logic_advanced_retriever.md)
- [Reprocessing Service Logic](../image_documentation/core/logic_reprocessing_service.md)
- [Processing Deep-Dive (chunker, dedup, doc intelligence, OCR)](../image_documentation/core/deep_dive_processing.md)
- [SmartChunker Deep-Dive](../image_documentation/core/deep_dive_chunker.md)
- [Doc Intelligence Deep-Dive](../image_documentation/core/deep_dive_doc_intelligence.md)
- [Retrieval Deep-Dive](../image_documentation/core/deep_dive_retrieval.md)
- [Repositories Deep-Dive](../image_documentation/core/deep_dive_repositories.md)
- [Models Deep-Dive (FileMetadata)](../image_documentation/core/deep_dive_models.md)
- [Frontend Upload Stream Logic](../image_documentation/frontend/logic_upload_stream.md)

### Code anchors cited in this session

- `core/services/ingest_service.py` — `ingest_and_index` L84, `_process_single_file` L172, enrichments L413-635, `_delete_chunks_from_index` L637, `_rechunk_and_reindex` L693
- `core/processing/deduplication.py` — full file
- `core/processing/file_processor.py` — `_load_pdf` L100, `_load_word` L154
- `core/processing/chunker.py` — `SmartChunker` L25-160
- `core/models/metadata.py` — full file
- `core/repositories/base_repository.py` — `find_files_without_version` L149
- `core/retrieval/advanced_retriever.py` — `retrieve` L42
- `core/retrieval/query_rewriter.py` — full file
- `core/retrieval/reranker.py` — `LLMReranker` L42, `CohereReranker` L19
- `core/services/reprocessing_service.py` — `submit_reprocessing_job` L23
- `api/routers/documents.py` — `upload_documents_stream` L70

---

## Glossary (additions to Session 1)

| Term | Meaning |
|------|---------|
| **Chunk** | A passage of a document indexed as a unit (~1000 chars, 150 overlap by default) |
| **Embedding** | High-dimensional vector representation of text (3072 dim from `text-embedding-3-large`) |
| **OData filter** | Microsoft's query-filter syntax used by Azure AI Search (e.g., `is_anonymized eq 'false'`) |
| **BM25** | Best Matching 25 — keyword-relevance scoring; the keyword half of hybrid search |
| **Hybrid search** | BM25 + vector cosine, fused by Azure AI Search natively |
| **Reranker** | Post-retrieval model that re-orders candidates for higher precision |
| **Cohere Rerank** | Cohere's specialized reranking API (`rerank-english-v3.0`) |
| **Azure Document Intelligence** | Azure's table-aware document parser, outputs markdown |
| **OCR** | Optical Character Recognition — pytesseract fallback for scanned PDFs |
| **`processing_versions`** | Dict on `FileMetadata` recording which enrichment ran at which version |
| **Backfill / Reprocess** | Re-running an enrichment on existing documents to upgrade versions |
| **SSE** | Server-Sent Events — one-way HTTP streaming, `text/event-stream` |
| **Daemon thread** | Background thread that doesn't block process exit (Python `threading.Thread(daemon=True)`) |
| **SAS URL** | Shared Access Signature URL — time-limited, signed Blob Storage URL |
| **Anonymized chunk** | A chunk indexed with `is_anonymized='true'` — placeholder text replacing detected PII (Session 4) |

---

[← Session 1: Foundation](./session_1_foundation.md) | **Session 2 of 4** | [Session 3 → Agent, Knowledge Graph & Generation *(forthcoming)*](./session_3_agent_graph_generation.md)
