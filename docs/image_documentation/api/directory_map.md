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
            subgraph routers
            D1 --> D1F1("documents.py")
            D1 --> D1F2("query.py")
            D1 --> D1F3("health.py")
            D1 --> D1F4("reprocessing.py")
            D1 --> D1F5("templates.py")
            D1 --> D1F6("anonymization.py")
            D1 --> D1F7("jobs.py")
            D1 --> D1F8("graph.py")
        end
        
        subgraph schemas
            D2 --> D2F1("documents.py")
            D2 --> D2F2("query.py")
            D2 --> D2F3("responses.py")
            D2 --> D2F4("templates.py")
            D2 --> D2F5("anonymization.py")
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
| `api/` | **config.py** | API-specific configuration, primarily for metadata and app settings. |
| `api/` | **routers/** | A directory containing modules that define the application's API endpoints, grouped by functionality. |
| `api/routers/` | documents.py | Defines all endpoints related to document management (`/documents`), such as upload, list, delete, and search. |
| `api/routers/` | query.py | Defines the endpoints for querying the RAG system (`/query`), including simple, agent, and streaming versions. |
| `api/routers/` | health.py | Defines the `/health` endpoint for monitoring the API's status. |
| `api/routers/` | reprocessing.py | Defines the endpoint for triggering data reprocessing jobs (`/reprocess`). |
| `api/routers/` | templates.py | Defines endpoints related to document generation templates, such as listing and generation. |
| `api/routers/` | anonymization.py | **NEW** Endpoints for entity discovery, approval, and redact list management. |
| `api/routers/` | jobs.py | **NEW** Polling endpoints for checking the status of background jobs. |
| `api/routers/` | graph.py | Endpoints for interacting with the knowledge graph (Cosmos Gremlin). |
| `api/` | **schemas/** | Contains Pydantic models used for API request/response validation and serialization. |
| `api/schemas/`| documents.py | Pydantic models for document-related API requests and responses. |
| `api/schemas/`| query.py | Pydantic models for the query endpoints. |
| `api/schemas/`| responses.py | Standard `APIResponse` envelope for all JSON responses. |
| `api/schemas/`| templates.py | **NEW** Models for template analysis and document generation requests. |
| `api/schemas/`| anonymization.py | **NEW** Models for entity discovery and approval lists. |
| `api/` | **middleware/** | Contains custom FastAPI middleware for handling cross-cutting concerns. |
| `api/middleware/`| cors.py | Configures and applies CORS (Cross-Origin Resource Sharing) middleware. |
| `api/middleware/`| error_handler.py | Global error handler for catching exceptions and returning standardized JSON errors. |
| `api/middleware/`| logging.py | Middleware to log incoming HTTP requests. |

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
