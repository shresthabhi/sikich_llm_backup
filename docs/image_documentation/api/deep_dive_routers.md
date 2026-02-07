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
1.  Parsing and validating path parameters and request bodies.
2.  Calling the appropriate methods on the `core` layer's orchestrator to perform business logic.
3.  Formatting the results from the `core` layer into a standard HTTP response.

They act as a thin translation layer, converting HTTP requests into Python function calls and the results back into JSON responses.

---

### Technical Breakdown

| File | Role |
| :--- | :--- |
| **`health.py`** | Defines the `/api/health` endpoint. This is a simple endpoint that returns a `200 OK` status to indicate that the API server is running and responsive. It is essential for monitoring and service health checks. |
| **`documents.py`** | Defines all endpoints related to the `document` resource, mounted under `/api/documents`. This includes routes for uploading new documents (`POST /upload`), listing existing documents (`GET /`), deleting documents (`DELETE /{hash}`), updating tags (`PATCH /{hash}/tags`), and advanced search (`GET /search`). |
| **`query.py`** | Defines the core RAG endpoints under `/api/query`. This includes routes for both simple RAG (`POST /`) and the more complex agent-based queries (`POST /agent`). It also provides the crucial Server-Sent Events (SSE) endpoints (`POST /stream`, `POST /agent/stream`) that enable real-time streaming of responses to the frontend. |
| **`templates.py`** | Defines endpoints related to the document generation feature, mounted under `/api/templates`. This typically includes a route to list all available templates (`GET /`) so the frontend can present them as options to the user. The actual document generation is handled by an endpoint in `documents.py`. |
| **`reprocessing.py`** | Defines the endpoint for triggering a background reprocessing job, mounted at `/api/reprocess`. This `POST` endpoint allows an administrator to re-run parts of the ingestion pipeline (like summarization) on existing documents. |

***
[< Back to Documentation Hub](../../documentation_guide.md) | [< Back to API Overview](./directory_map.md)
