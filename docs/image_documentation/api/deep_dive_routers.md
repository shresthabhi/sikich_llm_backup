[< Back to Documentation Hub](../../documentation_guide.md) | [< Back to API Overview](./directory_map.md)
***

# API Deep Dive: `routers`

This document provides a detailed breakdown of the `api/routers` directory.

### Tree Diagram

```mermaid
graph TD
    subgraph api/routers
        direction LR
        H["health.py"]
        D["documents.py"]
        Q["query.py"]
        T["templates.py"]
        R["reprocessing.py"]
    end
    style api/routers fill:#d1ffd6,stroke:#333
```

### Architectural Role

The `routers` directory implements the "Controller" layer in the backend application. Its architectural purpose is to define the API's endpoints and handle incoming HTTP requests. Each file in this directory corresponds to a specific resource or functional domain (e.g., documents, queries). The routers are responsible for:
1. Parsing and validating path parameters and request bodies.
2. Calling the appropriate methods on the `core` layer's orchestrator to perform business logic.
3. Formatting the results from the `core` layer into a standard HTTP response.

They act as a thin translation layer, converting HTTP requests into Python function calls and the results back into JSON responses. All responses are wrapped in `APIResponse.ok(data)` or `APIResponse.fail(message)`.

---

### Technical Breakdown

| File | Role |
| :--- | :--- |
| **`health.py`** | Defines the `/api/health` endpoint. Returns a `200 OK` status to indicate that the API server is running and responsive. Essential for monitoring and load balancer health checks. |
| **`documents.py`** | Defines all endpoints related to the `document` resource, mounted under `/api/documents`. Includes routes for uploading new documents (`POST /upload`), **streaming upload with SSE progress** (`POST /upload/stream`), listing (`GET /`), search (`GET /search`), deletion (`DELETE /{hash}`), tag updates (`PATCH /{hash}/tags`), bulk-delete (`POST /bulk-delete`), bulk-tag (`POST /bulk-tag`), document view URL (`GET /{hash}`), and document generation (`POST /generate`). Also mounts the reprocessing endpoint `POST /reprocess`. |
| **`query.py`** | Defines the core RAG endpoints under `/api/query`. Includes routes for simple RAG (`POST /`), agent-based queries (`POST /agent`), and Server-Sent Events (SSE) endpoints (`POST /stream`, `POST /agent/stream`) for real-time streaming. |
| **`templates.py`** | Defines endpoints related to the document generation template feature, mounted under `/api/templates`. Includes a route to list all available templates (`GET /`). |
| **`reprocessing.py`** | Defines the endpoint for triggering a background reprocessing job, mounted at `/api/reprocess`. The `POST` endpoint allows an administrator to re-run parts of the ingestion pipeline on existing documents. |

---

## `POST /documents/upload/stream` — SSE Streaming Upload (NEW)

This endpoint was added in the 2026-02-18 session to provide real-time upload progress feedback. It mirrors the existing `POST /documents/upload` endpoint but returns a Server-Sent Events stream instead of a single JSON response.

### Architecture

```mermaid
sequenceDiagram
    participant Client as Browser / Frontend
    participant Router as documents.py route
    participant Queue as queue.Queue
    participant Thread as threading.Thread (daemon)
    participant IS as IngestService._process_single_file()

    Client->>Router: POST /upload/stream (multipart/form-data)
    Note over Router: Reads ALL file bytes upfront with await f.read()
    Note over Router: Returns StreamingResponse immediately
    Router-->>Client: 200 OK (text/event-stream)

    Router->>Thread: Start daemon thread with file_bytes_list
    Thread->>IS: _process_single_file(file, tags, ..., step_callback=cb)

    loop For each file
        IS->>Queue: cb("hash", "start", ...)
        Queue-->>Client: data: {"type":"step_start",...}\n\n
        IS->>Queue: cb("hash", "done", ...)
        Queue-->>Client: data: {"type":"step_done",...}\n\n
        Note over IS: ... (extract, upload, chunk, summary, entities, graph)
        IS->>Queue: file_done event
        Queue-->>Client: data: {"type":"file_done",...}\n\n
    end

    Thread->>Queue: SENTINEL (signals completion)
    Queue-->>Client: data: {"type":"summary",...}\n\n
    Queue-->>Client: data: [DONE]\n\n
```

### Critical Design Constraint

All file bytes MUST be read with `await f.read()` in the `async` route function before the sync generator starts. The `threading.Thread` has no access to FastAPI's async context and cannot `await` anything. File bytes are collected into a list of `(filename, bytes, content_type)` tuples upfront.

```python
# In the async route function — BEFORE returning StreamingResponse
file_data = []
for f in files:
    content = await f.read()  # Must happen here, not in the thread
    file_data.append((f.filename, content, f.content_type))

return StreamingResponse(event_generator(file_data, tags), media_type="text/event-stream")
```

### SSE Event Types

| Event `type` | Fields | When emitted |
| :--- | :--- | :--- |
| `start` | `total: int` | Before the first file begins |
| `file_start` | `index: int`, `total: int`, `name: str` | Before each file's first step |
| `step_start` | `name: str`, `step: str`, `label: str` | Before each processing step |
| `step_done` | `name: str`, `step: str`, `output: str` | After each processing step completes |
| `file_done` | `name: str`, `status: str`, `chunks?: int`, `reason?: str`, `error?: str` | After each file finishes |
| `summary` | `processed: int`, `skipped: int`, `failed: int` | After all files are done |
| `heartbeat` | _(none)_ | Every 120 s of queue inactivity |

Step order per file: `hash` → `extract` → `upload` → `chunk` → `summary` → `entities` → `graph`

### SSE Headers

The endpoint sets these headers to prevent buffering through reverse proxies:

```python
_SSE_HEADERS = {
    "Cache-Control": "no-cache",
    "X-Accel-Buffering": "no",
    "Connection": "keep-alive",
}
```

### Existing `POST /documents/upload` is Unchanged

The non-streaming upload endpoint is completely unaffected. It remains a standard synchronous JSON endpoint for clients that do not need real-time progress.

---

## Related Documentation

- [API Directory Map](./directory_map.md)
- [Upload Documents Logic](./logic_upload_documents.md) — SSE streaming architecture detail
- [IngestService Logic](../../core/logic_ingest_service.md) — `step_callback` and `_process_single_file()` details
- [File Upload Flow Use Case](../../use-cases/file_upload_flow.md) — end-to-end SSE upload sequence

***
[< Back to Documentation Hub](../../documentation_guide.md) | [< Back to API Overview](./directory_map.md)
