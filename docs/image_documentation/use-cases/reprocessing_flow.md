[< Back to Documentation Hub](../../documentation_guide.md)
***

# Sequence Diagram: Data Reprocessing

This diagram illustrates the synchronous workflow for reprocessing existing documents to apply updated or new enrichment logic, such as generating summaries with a new model version.

```mermaid
sequenceDiagram
    actor Admin
    participant API as API Layer (FastAPI)
    participant Core as Core Logic (ReprocessingService)
    participant Ingest as Core Logic (IngestService)
    participant MetaDB as Azure Table Storage
    participant LLM as Azure OpenAI
    
    style API fill:#d1ffd6,stroke:#333
    style Core fill:#ffe8d1,stroke:#333
    style Ingest fill:#ffe8d1,stroke:#333,stroke-dasharray: 5 5

    Admin->>+API: POST /api/reprocess <br> {process: "summarization", version: "v2"}

    API->>+Core: submit_reprocessing_job(...)

    Core->>+MetaDB: 1. Find documents without version 'v2' for 'summarization'
    MetaDB-->>-Core: Returns list of metadata for files to process

    loop For each document
        Core->>+Ingest: 2. Call internal enrichment method <br> _generate_and_save_summary(meta, "v2")
        
        Ingest->>Ingest: 2a. Retrieve chunks for file (from Vector DB or Blob)
        Ingest->>+LLM: 2b. Call LLM with new prompt/model for summary
        LLM-->>-Ingest: Returns new summary
        
        Ingest-->>-Core: Returns updated metadata object
        
        Core->>+MetaDB: 3. Update metadata in DB with new summary and version stamp
        MetaDB-->>-Core: Update confirmed
    end
    
    Core-->>-API: Return job report {succeeded: [...], failed: [...]}
    API-->>-Admin: 200 OK with JSON report
```

### Workflow Description

The reprocessing workflow is a **long-running, synchronous operation** designed to backfill or update enrichments (like summaries or extracted entities) on already-ingested documents.

1.  **Initiation**: An administrator or a scheduled process sends a `POST` request to the `/api/reprocess` endpoint. The request body specifies the `process_name` to execute (e.g., "summarization") and the `target_version` to apply.
2.  **API Delegation**: The FastAPI router receives the request and calls the `submit_reprocessing_job` method on the `ReprocessingService` within the `Core` layer.
3.  **Core Reprocessing Logic**:
    1.  **Candidate Discovery**: The `ReprocessingService` queries the `Azure Table Storage` (Metadata DB) to find all document records where the `processing_versions` field does not match the `target_version` for the given `process_name`.
    2.  **Iterative Enrichment**: The service loops through each candidate document:
        - It calls the corresponding internal enrichment method on the `IngestService` (e.g., `_generate_and_save_summary`). This reuses the core enrichment logic but bypasses the upload and chunking steps.
        - The `IngestService` method typically retrieves the necessary content (either from the vector store or blob storage) and makes a call to an external service like `Azure OpenAI` to generate the new data.
    3.  **Metadata Update**: After a successful enrichment, the `ReprocessingService` updates the document's record in `Azure Table Storage` with the new data and stamps it with the `target_version` to prevent it from being included in future runs for the same job.
4.  **Final Report**: Once all documents in the batch have been processed, the `ReprocessingService` compiles a report of succeeded and failed operations. This report is returned to the `API` layer.
5.  **Response**: The API sends the final report back to the client as a `200 OK` JSON response. The connection is held open until the entire synchronous process is complete.

---

### Relevant Code Files

- **API Endpoint**: `api/routers/reprocessing.py`
- **Core Service**: `core/services/reprocessing_service.py`

***
[< Back to Documentation Hub](../documentation_guide.md)

