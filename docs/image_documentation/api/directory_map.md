[< Back to Documentation Hub](../../documentation_guide.md) | [< Back to API Overview](./directory_map.md)
***

# API Layer: Directory Map

This document provides a visual map and functional description of the `api` directory, which serves as the web-facing entry point to the application's backend logic.

```mermaid
graph TD
    subgraph api
        direction TB
        
        %% Top-level files
        F1("main.py")
        F2("dependencies.py")
        F3("config.py")
        
        %% Directories
        D1("routers/")
        D2("schemas/")
        D3("middleware/")
        
        %% Connections from api
        api --> F1 & F2 & F3
        api --> D1 & D2 & D3
        
        subgraph routers
            D1 --> D1F1("documents.py")
            D1 --> D1F2("query.py")
            D1 --> D1F3("health.py")
            D1 --> D1F4("reprocessing.py")
            D1 --> D1F5("templates.py")
        end
        
        subgraph schemas
            D2 --> D2F1("documents.py")
            D2 --> D2F2("query.py")
            D2 --> D2F3("responses.py")
        end
        
        subgraph middleware
            D3 --> D3F1("cors.py")
            D3 --> D3F2("error_handler.py")
            D3 --> D3F3("logging.py")
        end
    end

    style api fill:#d1ffd6,stroke:#333,stroke-width:2px
```

### Functional Descriptions

| Path | Item | Description |
| :--- | :--- | :--- |
| `api/` | **main.py** | The main entry point for the FastAPI application. It initializes the `FastAPI` app, includes the routers, and mounts middleware. |
| `api/` | **dependencies.py** | Defines FastAPI dependencies, such as the `get_orchestrator` function, which provides a singleton instance of the core orchestrator to API routes. |
| `api/` | **config.py** | **(Potentially legacy)** May contain API-specific configuration, but most config is likely handled by `core/config/settings.py`. |
| `api/` | **routers/** | A directory containing modules that define the application's API endpoints, grouped by functionality. |
| `api/routers/` | documents.py | Defines all endpoints related to document management (`/documents`), such as upload, list, delete, and search. |
| `api/routers/` | query.py | Defines the endpoints for querying the RAG system (`/query`), including simple, agent, and streaming versions. |
| `api/routers/` | health.py | Defines the `/health` endpoint for monitoring the API's status. |
| `api/routers/` | reprocessing.py | Defines the endpoint for triggering data reprocessing jobs (`/reprocess`). |
| `api/routers/` | templates.py | Defines endpoints related to document generation templates, such as listing available templates. |
| `api/` | **schemas/** | Contains Pydantic models used for API request/response validation and serialization. These are distinct from the core data models. |
| `api/schemas/`| documents.py | Defines Pydantic models for document-related API requests and responses (e.g., `UploadResult`, `TagsUpdate`). |
| `api/schemas/`| query.py | Defines Pydantic models for the query endpoints (e.g., `QueryRequest`, `QueryResult`). |
| `api/schemas/`| responses.py | Defines the standard `APIResponse` envelope used for all JSON responses from the API. |
| `api/` | **middleware/** | Contains custom FastAPI middleware for handling cross-cutting concerns. |
| `api/middleware/`| cors.py | Configures and applies CORS (Cross-Origin Resource Sharing) middleware to allow requests from the frontend. |
| `api/middleware/`| error_handler.py | Implements a global error handler to catch unhandled exceptions and return a standardized JSON error response. |
| `api/middleware/`| logging.py | Implements middleware to log incoming HTTP requests, providing visibility into API traffic. |

---

### Deep Dive & Logic Flows

- **[Internal Dependency Graph](./internal_dependencies.md)**: See how the routers, schemas, and dependencies connect.
- **Sub-folder Analysis**:
    - [Middleware](./deep_dive_middleware.md)
    - [Routers](./deep_dive_routers.md)
    - [Schemas](./deep_dive_schemas.md)
- **Key Function Flowcharts**:
    - [get_orchestrator (Dependency)](./logic_get_orchestrator.md)
    - [query_stream (Router)](./logic_query_stream.md)
    - [upload_documents (Router)](./logic_upload_documents.md)

***
[< Back to Documentation Hub](../../documentation_guide.md) | [< Back to API Overview](./directory_map.md)

