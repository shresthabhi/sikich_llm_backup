[< Back to Documentation Hub](../../documentation_guide.md) | [< Back to API Overview](./directory_map.md)
***

# API Logic Diagram: `upload_documents`

This flowchart details the logic within the `upload_documents` endpoint in `api/routers/documents.py`.

```mermaid
graph TD
    A[Start: POST /documents/upload] --> B{Receive files and optional tags};
    B --> C[Get Core Orchestrator];
    C --> D{Parse tags from string to list};
    D --> E[Initialize empty list for adapted files];
    E --> F{Loop through each uploaded file};
    F --> G[await file.read()];
    G --> H[Create UploadFileAdapter with filename and content];
    H --> I[Append adapter to list];
    I --> F;
    F -- "Loop finished" --> J[Call orchestrator.ingest_and_index(adapted_files, tags)];
    J --> K{Receive result dictionary};
    K --> L[Clean 'duplicates' list in result to make it serializable];
    L --> M[Wrap result in standard APIResponse];
    M --> N[End: Return 200 OK with JSON payload];

    style A fill:#d1ffd6,stroke:#333,stroke-width:2px
    style N fill:#d1ffd6,stroke:#333,stroke-width:2px
```

### Function Description

The `upload_documents` function is an `async` FastAPI endpoint responsible for handling file uploads. It acts as a translation layer between the HTTP `multipart/form-data` request and the `core` layer's `IngestService`.

1.  **Receive Data**: It accepts a list of `UploadFile` objects and an optional `tags` string from the form data.
2.  **Get Orchestrator**: It retrieves the singleton instance of the `EnhancedAzureRAGOrchestrator` using the `get_orchestrator` dependency.
3.  **Adapt Files**: The function iterates through each `UploadFile` from FastAPI. Because the `core` layer's `IngestService` was written to expect an object with a `.getvalue()` method (like Streamlit's old file object), this endpoint reads the bytes from the FastAPI file (`await f.read()`) and wraps them in a simple `UploadFileAdapter` class. This is a key step in the **Adapter Pattern**, preventing a change in the `core` layer just to accommodate a new interface from FastAPI.
4.  **Delegate to Core**: It calls the `ingest_and_index` method on the orchestrator, passing the list of adapted files and the parsed tags. This is where all the heavy lifting (processing, storage, indexing) happens.
5.  **Process Result**: After the `core` layer returns its result dictionary, the function performs a small cleanup step to remove non-serializable objects from the `duplicates` list.
6.  **Return Response**: Finally, it wraps the processed result in a standard `APIResponse` model and returns it as a JSON response to the client.

***
[< Back to Documentation Hub](../../documentation_guide.md) | [< Back to API Overview](./directory_map.md)
