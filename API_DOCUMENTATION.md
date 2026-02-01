# Sikich Assistant API -- Developer Guide

## Assumptions

All assumptions listed below were verified against the source code:

- App entrypoint is `api/main.py` -- **Confirmed.**
- App object is named `app` -- **Confirmed.**
- API base path is `/api` -- **Confirmed.** All routes use the `/api` prefix.
- No authentication -- **Confirmed.** No auth middleware or dependencies exist.

---

## 1. Running the API

### Python version

Python 3.10 or later (required by `list[str]` type hints used in the codebase).

### Virtual environment setup

```bash
python -m venv .venv
source .venv/bin/activate
```

### Install dependencies

```bash
pip install -r requirements.txt
```

### Start the server

```bash
uvicorn api.main:app --host 0.0.0.0 --port 8000
```

Default: `http://localhost:8000`

### Dev mode with auto-reload

```bash
uvicorn api.main:app --host 0.0.0.0 --port 8000 --reload
```

### Enable debug logging

Set `API_DEBUG=true` in `.env` or as an environment variable. This switches the root logger to `DEBUG` level.

---

## 2. Environment Variables

| Variable | Required | Description |
|---|---|---|
| `AZURE_OPENAI_API_KEY` | Yes | Azure OpenAI service key |
| `AZURE_OPENAI_ENDPOINT` | Yes | Azure OpenAI endpoint URL |
| `AZURE_OPENAI_CHAT_DEPLOYMENT` | Yes | Chat model deployment name |
| `AZURE_OPENAI_EMBEDDING_DEPLOYMENT` | Yes | Embedding model deployment name |
| `AZURE_SEARCH_ENDPOINT` | Yes | Azure AI Search endpoint URL |
| `AZURE_SEARCH_KEY` | Yes | Azure AI Search admin key |
| `AZURE_SEARCH_INDEX_NAME` | Yes | Azure AI Search index name |
| `AZURE_STORAGE_CONNECTION_STRING` | Yes | Azure Blob Storage connection string |
| `AZURE_STORAGE_CONTAINER` | Yes | Blob container name |
| `AZURE_METADATA_TABLE_NAME` | Yes | Azure Table Storage table name (alphanumeric only) |
| `API_DEBUG` | No | Set to `true` to enable debug logging. Default: `false` |
| `API_CORS_ORIGINS` | No | Comma-separated allowed origins. Default: `*` (allow all) |
| `SIKICH_LOG_LEVEL` | No | Core library log level (`DEBUG`, `INFO`, `WARNING`, `ERROR`) |

All variables are read from a `.env` file in the project root (loaded via `python-dotenv`).

---

## 3. Verify It's Working

### Health check

```bash
curl http://localhost:8000/api/health
```

### Expected response

```json
{
  "success": true,
  "data": {
    "status": "ok",
    "version": "0.1.0"
  },
  "error": null
}
```

All endpoints return this envelope structure:

```json
{
  "success": true | false,
  "data": <payload or null>,
  "error": <string or null>
}
```

---

## 4. API Endpoint Reference

### 4.1 Health Check

**`GET /api/health`**

```bash
curl http://localhost:8000/api/health
```

Response:

```json
{
  "success": true,
  "data": {
    "status": "ok",
    "version": "0.1.0"
  },
  "error": null
}
```

---

### 4.2 Upload Documents

**`POST /api/documents/upload`**

Accepts `multipart/form-data`. Field `files` (one or more files) is required. Field `tags` (comma-separated string) is optional.

Single file:

```bash
curl -X POST http://localhost:8000/api/documents/upload \
  -F "files=@/path/to/document.pdf"
```

Multiple files with tags:

```bash
curl -X POST http://localhost:8000/api/documents/upload \
  -F "files=@/path/to/report.pdf" \
  -F "files=@/path/to/slides.pptx" \
  -F "tags=finance,Q4"
```

Response:

```json
{
  "success": true,
  "data": {
    "processed": 2,
    "skipped": 0,
    "failed": 0,
    "details": [
      "report.pdf: uploaded and indexed",
      "slides.pptx: uploaded and indexed"
    ],
    "duplicates": []
  },
  "error": null
}
```

---

### 4.3 List Documents

**`GET /api/documents`**

```bash
curl http://localhost:8000/api/documents
```

With tag filter:

```bash
curl "http://localhost:8000/api/documents?tags=finance,Q4"
```

Response:

```json
{
  "success": true,
  "data": [
    {
      "file_hash": "abc123...",
      "original_filename": "report.pdf",
      "file_type": "pdf",
      "file_size": 204800,
      "tags": ["finance", "Q4"],
      "status": "indexed",
      "upload_timestamp": "2025-01-15T10:30:00Z"
    }
  ],
  "error": null
}
```

---

### 4.4 Get Document by Hash

**`GET /api/documents/{file_hash}`**

```bash
curl http://localhost:8000/api/documents/abc123def456
```

Response (200):

```json
{
  "success": true,
  "data": {
    "file_hash": "abc123def456",
    "original_filename": "report.pdf",
    "file_type": "pdf",
    "file_size": 204800,
    "tags": ["finance"],
    "status": "indexed",
    "upload_timestamp": "2025-01-15T10:30:00Z"
  },
  "error": null
}
```

Response (404):

```json
{
  "success": false,
  "data": null,
  "error": "Document not found"
}
```

---

### 4.5 Delete Document

**`DELETE /api/documents/{file_hash}`**

Removes the blob, vector index chunks, and metadata.

```bash
curl -X DELETE http://localhost:8000/api/documents/abc123def456
```

Response (200):

```json
{
  "success": true,
  "data": {
    "deleted": true
  },
  "error": null
}
```

Response (404):

```json
{
  "success": false,
  "data": null,
  "error": "Document not found"
}
```

---

### 4.6 Update Document Tags

**`PATCH /api/documents/{file_hash}/tags`**

Full replacement -- the provided list becomes the entire tag set.

```bash
curl -X PATCH http://localhost:8000/api/documents/abc123def456/tags \
  -H "Content-Type: application/json" \
  -d '{"tags": ["finance", "Q4", "reviewed"]}'
```

Response (200):

```json
{
  "success": true,
  "data": {
    "file_hash": "abc123def456",
    "original_filename": "report.pdf",
    "tags": ["finance", "Q4", "reviewed"],
    "status": "indexed"
  },
  "error": null
}
```

To clear all tags:

```bash
curl -X PATCH http://localhost:8000/api/documents/abc123def456/tags \
  -H "Content-Type: application/json" \
  -d '{"tags": []}'
```

---

### 4.7 Generate Document

**`POST /api/documents/generate`**

Generates a document from a registered template.

```bash
curl -X POST http://localhost:8000/api/documents/generate \
  -H "Content-Type: application/json" \
  -d '{
    "template_id": "sow",
    "variables": {
      "client_name": "Acme Corp",
      "project_name": "Cloud Migration",
      "start_date": "2025-02-01",
      "end_date": "2025-06-30"
    },
    "output_format": "docx"
  }'
```

Response (200):

```json
{
  "success": true,
  "data": {
    "filename": "sow_acme_corp.docx",
    "download_url": "...",
    "template_id": "sow"
  },
  "error": null
}
```

Response (501) -- template system not initialised:

```json
{
  "success": false,
  "data": null,
  "error": "Document generation is not available (template system not initialised)"
}
```

The `output_format` field defaults to `"docx"` if omitted.

---

### 4.8 Query (Simple RAG)

**`POST /api/query`**

```bash
curl -X POST http://localhost:8000/api/query \
  -H "Content-Type: application/json" \
  -d '{
    "question": "What are the key deliverables in the project?"
  }'
```

With optional filters:

```bash
curl -X POST http://localhost:8000/api/query \
  -H "Content-Type: application/json" \
  -d '{
    "question": "What are the key deliverables?",
    "tags": ["finance"],
    "top_k": 5
  }'
```

Response:

```json
{
  "success": true,
  "data": {
    "answer": "The key deliverables include...",
    "sources": [
      {
        "filename": "report.pdf",
        "page": 3,
        "snippet": "...relevant text excerpt...",
        "file_hash": "abc123...",
        "view_url": null
      }
    ]
  },
  "error": null
}
```

---

### 4.9 Agent Query (Multi-step RAG)

**`POST /api/query/agent`**

Uses the LangGraph agent with tool use for multi-step reasoning.

```bash
curl -X POST http://localhost:8000/api/query/agent \
  -H "Content-Type: application/json" \
  -d '{
    "question": "Compare the budgets across all uploaded proposals"
  }'
```

With chat history for context continuity:

```bash
curl -X POST http://localhost:8000/api/query/agent \
  -H "Content-Type: application/json" \
  -d '{
    "question": "What about the timeline?",
    "chat_history": [
      {"role": "user", "content": "Compare the budgets across all uploaded proposals"},
      {"role": "assistant", "content": "Based on the documents, the budgets are..."}
    ]
  }'
```

Response format is identical to the simple query endpoint.

---

### 4.10 List Templates

**`GET /api/templates`**

```bash
curl http://localhost:8000/api/templates
```

Response:

```json
{
  "success": true,
  "data": {
    "templates": [
      {
        "template_id": "sow",
        "name": "Statement of Work",
        "variables": ["client_name", "project_name", "start_date", "end_date"]
      }
    ],
    "count": 1
  },
  "error": null
}
```

If no templates are configured:

```json
{
  "success": true,
  "data": {
    "templates": [],
    "count": 0
  },
  "error": null
}
```

---

## 5. Swagger / OpenAPI

### Interactive docs

Open in a browser:

```
http://localhost:8000/docs
```

This is the Swagger UI. All endpoints are listed, grouped by tag (`health`, `documents`, `query`, `templates`).

### Alternative (ReDoc)

```
http://localhost:8000/redoc
```

### OpenAPI JSON schema

```
http://localhost:8000/openapi.json
```

### Auth

No authentication is required. All endpoints are open.

### File upload testing via Swagger

1. Navigate to `http://localhost:8000/docs`.
2. Expand **POST /api/documents/upload**.
3. Click **Try it out**.
4. Click **Choose File** under the `files` field. You can add multiple files.
5. Optionally fill in the `tags` field (e.g., `finance,Q4`).
6. Click **Execute**.

---

## 6. Common Errors and Troubleshooting

### Port already in use

```
ERROR:    [Errno 48] Address already in use
```

Find and kill the process using port 8000:

```bash
lsof -ti :8000 | xargs kill -9
```

Or start on a different port:

```bash
uvicorn api.main:app --port 8001
```

### Missing environment variables

If required Azure variables are missing, the orchestrator will fail on first request (not at startup). The health check at `/api/health` will still respond, but document/query endpoints will return a 500 error:

```json
{
  "success": false,
  "data": null,
  "error": "Internal server error"
}
```

Check logs for the specific missing variable. Ensure all required variables from the table in Section 2 are set in your `.env` file.

### Import / module errors

```
ModuleNotFoundError: No module named 'core'
```

The server must be started from the project root directory so that `core/` is importable:

```bash
cd /path/to/sikich_llm
uvicorn api.main:app --host 0.0.0.0 --port 8000
```

If using `--reload`, add the project root to `PYTHONPATH` if needed:

```bash
PYTHONPATH=. uvicorn api.main:app --reload
```

### CORS issues

By default, CORS allows all origins (`*`). If you see CORS errors in the browser:

1. Check `API_CORS_ORIGINS` in `.env`. It must include your frontend's origin.
2. For local development with credentials, set it explicitly:
   ```
   API_CORS_ORIGINS=http://localhost:3000,http://localhost:5173
   ```
3. When `API_CORS_ORIGINS=*` (the default), `allow_credentials` is set to `false`. If your frontend sends cookies or auth headers, you must list specific origins.

### 422 Validation errors

A 422 response means the request body or parameters failed Pydantic validation.

```json
{
  "success": false,
  "data": null,
  "error": "1 validation error for QueryRequest\nquestion\n  String should have at least 1 character [type=string_too_short, ...]"
}
```

Common causes:

- **Missing required field**: `question` is required for query endpoints; `files` is required for upload; `tags` is required for the PATCH tags endpoint.
- **Wrong Content-Type**: JSON endpoints require `Content-Type: application/json`. The upload endpoint requires `multipart/form-data` (curl `-F` sets this automatically).
- **Empty question string**: The `question` field has a `min_length=1` constraint.
- **`top_k` out of range**: Must be between 1 and 20 inclusive.
