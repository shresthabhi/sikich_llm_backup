[< Back to Documentation Hub](../../documentation_guide.md)
***

# Sequence Diagram: Data Reprocessing

This diagram illustrates the synchronous workflow for reprocessing existing documents to apply updated or new enrichment logic. The 2026-02-18 session added two new `process_name` values: `"chunking"` and `"dynamic_graph_extraction"`.

---

## Supported `process_name` Values

| `process_name` | Target version example | What it does |
| :--- | :--- | :--- |
| `"summarization"` | `"v1_gpt35_fast"` | Re-generates short + long summary via LLM. |
| `"entity_extraction"` | `"v1_gpt35_fast"` | Re-extracts 5 structured entity fields via LLM. |
| `"graph_population"` | `"v1_initial"` | Re-creates Client/Project/Tech/Doc vertices from extracted entities. Requires graph configured. |
| `"dynamic_graph_extraction"` | `"v1"` | **NEW** Runs `DynamicGraphExtractor` on all chunks → arbitrary entity/relationship vertices via LLM. Requires graph configured. |
| `"chunking"` | `"v2_smart_headers"` | **NEW** Re-downloads blob, deletes old index chunks, re-chunks with `SmartChunker`, re-indexes. Raises on failure. |

---

## Standard Enrichment Flow (`summarization`, `entity_extraction`, `graph_population`)

```mermaid
sequenceDiagram
    actor Admin
    participant API as API Layer (FastAPI)
    participant RS as ReprocessingService
    participant IS as IngestService
    participant MetaDB as Azure Table Storage
    participant LLM as Azure OpenAI (fast)

    Admin->>+API: POST /api/reprocess\n{process_name: "summarization", target_version: "v1_gpt35_fast"}

    API->>+RS: submit_reprocessing_job(process_name, target_version)

    RS->>+MetaDB: find_files_without_version("summarization", "v1_gpt35_fast")
    MetaDB-->>-RS: List of metadata dicts

    loop For each file
        RS->>RS: FileMetadata(**metadata) — reconstruct object
        RS->>+IS: _generate_and_save_summary(file_hash, version, metadata_obj)
        IS->>IS: _retrieve_chunks_for_file(file_hash, filename)
        IS->>+LLM: short summary prompt (3 sentences, 4000 chars)
        LLM-->>-IS: short_summary
        IS->>+LLM: long summary prompt (2-3 paragraphs, 6000 chars)
        LLM-->>-IS: long_summary
        IS->>IS: metadata_obj.processing_versions["summarization"] = version
        IS-->>-RS: (metadata_obj updated in place)

        Note over RS: Verify version stamp was written
        RS->>+MetaDB: update_metadata(file_hash, {short_summary, long_summary, processing_versions})
        MetaDB-->>-RS: Update confirmed
    end

    RS-->>-API: {job_id, succeeded: [...], failed: [...]}
    API-->>-Admin: 200 OK with job report
```

---

## `"chunking"` — Re-chunk with SmartChunker (NEW)

This process_name triggers `_rechunk_and_reindex()`, which is the only enrichment method that raises on failure (instead of swallowing exceptions).

```mermaid
sequenceDiagram
    actor Admin
    participant API as API Layer (FastAPI)
    participant RS as ReprocessingService
    participant IS as IngestService
    participant MetaDB as Azure Table Storage
    participant Blob as Azure Blob Storage
    participant SrchClient as SearchClient (raw Azure SDK)
    participant VDB as Azure AI Search (Vector Store)

    Admin->>+API: POST /api/reprocess\n{process_name: "chunking", target_version: "v2_smart_headers"}

    API->>+RS: submit_reprocessing_job("chunking", "v2_smart_headers")

    RS->>+MetaDB: find_files_without_version("chunking", "v2_smart_headers")
    MetaDB-->>-RS: List of metadata dicts (documents with old chunking or none)

    loop For each file
        RS->>RS: FileMetadata(**metadata)
        RS->>+IS: _rechunk_and_reindex(file_hash, "v2_smart_headers", metadata_obj)

        IS->>+MetaDB: get_by_hash(file_hash) → blob_name
        MetaDB-->>-IS: {blob_name: "abc123_doc.pdf"}

        IS->>+Blob: download(blob_name)
        Blob-->>-IS: raw bytes

        IS->>+SrchClient: search("*", select=["id","metadata"]) → scan all docs
        SrchClient-->>-IS: All index documents (paginated)
        IS->>SrchClient: delete_documents(ids_with_matching_file_hash) [batches of 1000]
        Note over IS: Old chunks removed from index

        IS->>IS: file_processor.load_document(tmp_path, file_type)
        IS->>IS: SmartChunker.split_documents(documents)\nProduces H1/H2/H3 metadata in chunks
        IS->>+VDB: add_documents(new_chunks)
        VDB-->>-IS: Re-indexed

        IS->>IS: metadata_obj.chunk_ids = new_chunk_ids
        IS->>IS: metadata_obj.processing_versions["chunking"] = "v2_smart_headers"
        IS-->>-RS: (raises on any failure)

        alt rechunk succeeded
            RS->>+MetaDB: update_metadata(file_hash, {chunk_ids, processing_versions})
            MetaDB-->>-RS: Updated
            RS->>RS: succeeded.append(file_hash)
        else rechunk raised exception
            RS->>RS: failed.append({file_hash, reason: str(e)})
        end
    end

    RS-->>-API: {job_id, succeeded: [...], failed: [...]}
    API-->>-Admin: 200 OK with job report
```

---

## `"dynamic_graph_extraction"` — Backfill Dynamic Graph (NEW)

```mermaid
sequenceDiagram
    actor Admin
    participant API as API Layer (FastAPI)
    participant RS as ReprocessingService
    participant IS as IngestService
    participant GE as DynamicGraphExtractor
    participant MetaDB as Azure Table Storage
    participant LLM as Azure OpenAI (fast)
    participant GDB as Cosmos DB Gremlin

    Admin->>+API: POST /api/reprocess\n{process_name: "dynamic_graph_extraction", target_version: "v1"}

    API->>+RS: submit_reprocessing_job("dynamic_graph_extraction", "v1")

    RS->>+MetaDB: find_files_without_version("dynamic_graph_extraction", "v1")
    MetaDB-->>-RS: List of metadata dicts

    loop For each file
        RS->>RS: FileMetadata(**metadata)
        RS->>+IS: _extract_dynamic_graph(file_hash, "v1", metadata_obj)

        Note over IS: Requires graph_repo configured\n(skips silently if not)
        IS->>IS: _retrieve_chunks_for_file(file_hash, filename)
        IS->>GE: DynamicGraphExtractor(fast_llm, graph_repo)
        IS->>+GE: extract_and_upsert(chunks, file_hash)

        loop For each chunk
            GE->>+LLM: EXTRACTION_PROMPT (chunk text capped at 1500 chars)
            LLM-->>-GE: JSON {entities: [...], relationships: [...]}
            GE->>GE: Accumulate entities (dedup by ID)
        end

        GE->>+GDB: upsert_node per entity vertex
        GDB-->>-GE: OK
        GE->>+GDB: upsert_edge(entity → file_hash, MENTIONED_IN)
        GDB-->>-GE: OK
        GE->>+GDB: upsert inter-entity relationship edges
        GDB-->>-GE: OK
        GE-->>-IS: {entities_upserted, relationships_upserted, ...}

        IS->>IS: metadata_obj.processing_versions["dynamic_graph_extraction"] = "v1"
        IS-->>-RS: (swallows exceptions — does not raise)

        alt version stamp written
            RS->>+MetaDB: update_metadata(file_hash, {processing_versions})
            MetaDB-->>-RS: Updated
            RS->>RS: succeeded.append(file_hash)
        else stamp missing (internal failure)
            RS->>RS: failed.append({file_hash, reason: "failed internally"})
        end
    end

    RS-->>-API: {job_id, succeeded: [...], failed: [...]}
    API-->>-Admin: 200 OK with job report
```

---

## How `ReprocessingService` Verifies Success

Unlike most enrichment methods which swallow exceptions, the `ReprocessingService` verifies success by checking whether the enrichment method actually stamped the version string:

```python
if metadata_obj.processing_versions.get(process_name) == target_version:
    success = True
else:
    failed.append({"file_hash": ..., "reason": f"{process_name} failed internally (check logs)"})
```

This means even if an enrichment method silently fails (logs the error but does not raise), the reprocessing service detects the failure and reports it correctly.

**Exception to this rule**: `_rechunk_and_reindex()` raises on failure — it is wrapped directly in `try/except` in `submit_reprocessing_job()`. This is intentional because re-chunking leaves the index in an indeterminate state on failure and must be surfaced to the operator.

---

## Reprocessing Trigger Examples

```bash
# Migrate all documents to SmartChunker chunking
curl -X POST http://localhost:8000/api/reprocess \
  -H "Content-Type: application/json" \
  -d '{"process_name": "chunking", "target_version": "v2_smart_headers"}'

# Backfill dynamic graph entities for all documents
curl -X POST http://localhost:8000/api/reprocess \
  -H "Content-Type: application/json" \
  -d '{"process_name": "dynamic_graph_extraction", "target_version": "v1"}'

# Re-generate summaries for specific files only
curl -X POST http://localhost:8000/api/reprocess \
  -H "Content-Type: application/json" \
  -d '{"process_name": "summarization", "target_version": "v1_gpt35_fast", "file_hashes": ["abc123...", "def456..."]}'
```

---

### Relevant Code Files

- **API Endpoint**: `api/routers/documents.py` (reprocess route)
- **Core Service**: `core/services/reprocessing_service.py`
- **IngestService enrichment methods**: `core/services/ingest_service.py`
- **SmartChunker**: `core/processing/chunker.py`
- **DynamicGraphExtractor**: `core/processing/graph_extractor.py`

***
[< Back to Documentation Hub](../documentation_guide.md)

