[< Back to Documentation Hub](../../documentation_guide.md)
***

# Sequence Diagram: File Upload and Storage Process

This diagram shows the end-to-end process of a user uploading a new file, from the frontend interaction to its processing and storage across multiple Azure services.

```mermaid
sequenceDiagram
    actor User
    participant FE as Frontend (React SPA)
    participant API as API Layer (FastAPI)
    participant Core as Core Logic (IngestService)
    participant MetaDB as Azure Table Storage
    participant Blob as Azure Blob Storage
    participant VDB as Azure AI Search (Vector Store)

    style FE fill:#d1e8ff,stroke:#333
    style API fill:#d1ffd6,stroke:#333
    style Core fill:#ffe8d1,stroke:#333

    User->>+FE: Selects/drops file(s) and clicks "Upload"
    FE->>+API: POST /api/documents/upload (multipart/form-data)
    
    API->>+Core: ingest_and_index(files, tags)
    
    Core->>Core: 1. Calculate SHA-256 hash of file
    Core->>+MetaDB: 2. Check for duplicate hash
    MetaDB-->>-Core: Hash not found
    
    Core->>+Blob: 3. Upload original file
    Blob-->>-Core: Upload successful
    
    Core->>Core: 4. Process file, extract text, split into chunks
    
    Core->>+VDB: 5. Add documents (embeds & indexes chunks)
    VDB-->>-Core: Indexing complete
    
    par Enrichment Steps
        Core->>Core: 6a. Generate Summary (uses LLM)
    and
        Core->>Core: 6b. Extract Entities (uses LLM)
    and
        Core->>Core: 6c. Populate Graph DB (optional)
    end
    
    Core->>+MetaDB: 7. Save complete file metadata
    MetaDB-->>-Core: Metadata saved
    
    Core-->>-API: Return result {processed: 1, ...}
    API-->>-FE: 200 OK with JSON payload
    FE-->>-User: Display "Upload Complete" notification
```

### Workflow Description

1.  **User Action**: The user selects one or more files in the frontend's upload zone and initiates the upload.
2.  **Frontend Request**: The React SPA sends a `multipart/form-data` `POST` request to the `/api/documents/upload` endpoint, containing the file data and any associated tags.
3.  **API Delegation**: The FastAPI backend receives the request and passes the file objects and tags to the `IngestService` within the `Core` logic layer by calling `ingest_and_index`.
4.  **Core Ingestion Process**:
    1.  **Deduplication Check**: The `IngestService` calculates a SHA-256 hash of the file's content and queries the `Azure Table Storage` (Metadata DB) to check if a file with the same hash already exists.
    2.  **Blob Storage**: For a new file, the original file is uploaded to `Azure Blob Storage` for persistence.
    3.  **Processing and Chunking**: The service uses the `MultiFormatProcessor` to extract text content from the file. This text is then broken down into smaller, overlapping chunks by the `TextSplitter`.
    4.  **Vector Indexing**: The `add_documents` method is called on the `Azure AI Search` vector store. This process implicitly uses an `Azure OpenAI` embedding model to convert each text chunk into a vector, which is then indexed for semantic search.
    5.  **Enrichment**: The service performs several optional, best-effort enrichment tasks in parallel, such as generating summaries and extracting key entities using an LLM, and populating a graph database if configured.
    6.  **Metadata Persistence**: A comprehensive metadata record—including the file hash, name, size, type, tags, blob location, chunk IDs, and any enriched data—is saved to `Azure Table Storage`.
5.  **Response**: The `Core` layer returns a summary of the operation to the `API` layer, which then sends a `200 OK` JSON response to the frontend.
6.  **UI Feedback**: The frontend receives the successful response and displays a confirmation message to the user.

---

### Relevant Code Files

- **Frontend Logic**: [frontend/src/hooks/useDocuments.ts](../../frontend/logic_use_documents.md)
- **API Endpoint**: [api/routers/documents.py](../../api/logic_upload_documents.md)
- **Core Service**: [core/services/ingest_service.py](../../core/logic_ingest_service.md)

***
[< Back to Documentation Hub](../documentation_guide.md)

