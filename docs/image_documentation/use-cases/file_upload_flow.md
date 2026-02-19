[< Back to Documentation Hub](../../documentation_guide.md)
***

# Sequence Diagram: File Upload and Storage Process

This document covers both the classic synchronous upload endpoint and the new SSE streaming upload endpoint introduced in the 2026-02-18 session.

---

## Path A: Classic Upload (`POST /api/documents/upload`)

This is the original, unchanged upload path. It returns a single JSON response after all files are fully processed.

```mermaid
sequenceDiagram
    actor User
    participant FE as Frontend (React SPA)
    participant API as API Layer (FastAPI)
    participant Core as Core Logic (IngestService)
    participant MetaDB as Azure Table Storage
    participant Blob as Azure Blob Storage
    participant VDB as Azure AI Search (Vector Store)

    User->>+FE: Selects/drops file(s) and clicks "Upload"
    FE->>+API: POST /api/documents/upload (multipart/form-data)

    API->>+Core: ingest_and_index(files, tags)

    Core->>Core: 1. Calculate SHA-256 hash of file
    Core->>+MetaDB: 2. Check for duplicate hash
    MetaDB-->>-Core: Hash not found

    Core->>+Blob: 3. Upload original file
    Blob-->>-Core: Upload successful

    Core->>Core: 4. Load file with MultiFormatProcessor, extract text
    Core->>Core: 5. SmartChunker.split_documents() — produces H1/H2/H3 metadata

    Core->>+VDB: 6. add_documents (embeds & indexes chunks with header metadata)
    VDB-->>-Core: Indexing complete

    Core->>Core: 7a. _generate_and_save_summary() (uses fast LLM)
    Core->>Core: 7b. _extract_and_save_entities() (uses fast LLM)

    opt graph_repo configured
        Core->>Core: 7c. _populate_graph() — Client/Project/Tech/Doc vertices
        Core->>Core: 7d. _extract_dynamic_graph() — DynamicGraphExtractor per chunk
    end

    Core->>+MetaDB: 8. Save complete FileMetadata (processing_versions: {chunking: v2_smart_headers})
    MetaDB-->>-Core: Metadata saved

    Core-->>-API: Return result {processed: 1, ...}
    API-->>-FE: 200 OK with JSON payload
    FE-->>-User: Display "Upload Complete" notification
```

---

## Path B: SSE Streaming Upload (`POST /api/documents/upload/stream`)

This is the new upload path introduced in 2026-02-18. It returns an SSE stream that the frontend consumes to show real-time per-file, per-step progress.

```mermaid
sequenceDiagram
    actor User
    participant FE as Frontend (UploadDropzone)
    participant Hook as useUploadStream
    participant Store as fileStore (uploadSession)
    participant API as API Layer (documents.py)
    participant Queue as queue.Queue
    participant Thread as threading.Thread
    participant IS as IngestService._process_single_file()

    User->>FE: Drops files, clicks "Upload"
    FE->>Hook: useUploadStream.start(files, tags)
    Hook->>API: POST /upload/stream (multipart/form-data)

    Note over API: async route: await f.read() for ALL files
    Note over API: Returns StreamingResponse immediately (text/event-stream)
    API-->>Hook: 200 OK — SSE stream begins

    API->>Thread: Start daemon thread with pre-read file bytes
    Thread->>Queue: put({type: "start", total: N})
    Queue-->>Hook: data: {"type":"start","total":3}
    Hook->>Store: setUploadSession({files: all as 'queued', total: 3})

    loop For each file
        Thread->>IS: _process_single_file(file, tags, ..., step_callback=cb)

        IS->>Queue: cb(name, "hash", "start", ...)
        Queue-->>Hook: data: {"type":"step_start","step":"hash",...}
        Hook->>Store: updateUploadFile(name, step.state='active')

        IS->>Queue: cb(name, "hash", "done", "abc123ef...")
        Queue-->>Hook: data: {"type":"step_done","step":"hash","output":"abc123ef..."}
        Hook->>Store: updateUploadFile(name, step.state='done', output=...)

        Note over IS: [extract → upload → chunk → summary → entities → graph]
        Note over Queue: Each step fires step_start + step_done

        IS->>Queue: file_done event
        Queue-->>Hook: data: {"type":"file_done","status":"processed","chunks":47}
        Hook->>Store: updateUploadFile(name, stage='done', chunks=47)
    end

    Thread->>Queue: put({type: "summary", processed:2, skipped:1, failed:0})
    Thread->>Queue: SENTINEL
    Queue-->>Hook: data: {"type":"summary",...}
    Hook->>Store: setUploadSession({...session, done: true})
    Queue-->>Hook: data: [DONE]
    Note over Hook: queryClient.invalidateQueries(['documents'])

    opt No events for 120s
        Queue-->>Hook: data: {"type":"heartbeat"}
        Note over Hook: Silently ignored — keeps connection alive
    end
```

### SSE Architecture: Threading + Queue

The SSE endpoint uses the same `threading.Thread + queue.Queue` architecture as the query streaming endpoint:

```
async route function (FastAPI event loop):
    1. await f.read() for all files  ← must happen here, thread cannot await
    2. return StreamingResponse(event_generator(), media_type="text/event-stream")

sync event_generator() (generator function):
    1. q = Queue()
    2. sentinel = object()
    3. Thread(target=_process_files, args=(q, sentinel, file_data)).start()
    4. loop:
          item = q.get(timeout=120)
          if item is sentinel → yield summary event + "[DONE]" → return
          yield f"data: {json.dumps(item)}\n\n"
       except Empty:
          yield 'data: {"type":"heartbeat"}\n\n'

_process_files() (runs in daemon thread):
    for each file:
        ingest_service._process_single_file(..., step_callback=cb)
    q.put(sentinel)
```

---

## `uploadSession` State in the Frontend

The `UploadProgressPanel` component inside `UploadDropzone.tsx` renders based on `fileStore.uploadSession`:

```mermaid
stateDiagram-v2
    [*] --> DropzoneVisible: uploadSession is null
    DropzoneVisible --> ProgressPanelVisible: start() called — uploadSession set
    ProgressPanelVisible --> ProgressPanelDone: session.done = true\n(summary event received)
    ProgressPanelDone --> DropzoneVisible: User clicks "Close"\nsetUploadSession(null)
```

Per-file stage transitions driven by SSE events:

```
queued → active (file_start event)
active → done    (file_done with status='processed')
active → skipped (file_done with status='duplicate')
active → failed  (file_done with status='failed')
```

---

### Workflow Description (Path B)

1. **User Action**: The user selects files and clicks "Upload" in `UploadDropzone.tsx`.
2. **Frontend Initiates Stream**: `useUploadStream.start()` calls `uploadDocumentsStream()` which sends a `multipart/form-data` POST to `/api/documents/upload/stream` and begins consuming the SSE stream.
3. **API reads files upfront**: The `async` route function reads all file bytes with `await f.read()` before returning the `StreamingResponse`. This is mandatory — the background thread cannot access the async context.
4. **Background thread processes files**: A `daemon=True` thread calls `_process_single_file()` for each file with a `step_callback` that puts events into a `Queue`.
5. **SSE generator yields events**: The sync `event_generator()` reads from the `Queue` and yields `data: {JSON}\n\n` lines. A 120-second timeout yields a heartbeat.
6. **Frontend updates state**: `useUploadStream` handlers translate SSE events into `fileStore.updateUploadFile()` calls, which drive the `UploadProgressPanel` UI.
7. **Completion**: After all files, the thread puts a `summary` event and a sentinel. The generator yields the summary, then `[DONE]`, and returns. `useUploadStream` invalidates the React Query `"documents"` cache.

---

### Relevant Code Files

- **Frontend API**: `frontend/src/api/documents.ts` — `uploadDocumentsStream()`
- **Frontend Hook**: `frontend/src/hooks/useDocuments.ts` — `useUploadStream()`
- **Frontend Component**: `frontend/src/components/files/UploadDropzone.tsx` — `UploadProgressPanel`
- **Frontend Store**: `frontend/src/stores/fileStore.ts` — `uploadSession`
- **API Endpoint**: `api/routers/documents.py` — `upload_documents_stream()`
- **Core Service**: `core/services/ingest_service.py` — `_process_single_file()` with `step_callback`

***
[< Back to Documentation Hub](../documentation_guide.md)

