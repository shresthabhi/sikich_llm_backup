[< Back to Documentation Hub](../../documentation_guide.md) | [< Back to API Overview](./directory_map.md)
***

# API Layer: Internal Dependency Graph

This diagram shows how the components of the `api` layer are interconnected, and how they bridge the gap to the `core` business logic layer.

```mermaid
graph TD
    subgraph FastAPI_App
        M("main.py")
    end

    subgraph Routers
        direction LR
        DR("documents.py")
        QR("query.py")
        HR("health.py")
        RR("reprocessing.py")
    end

    subgraph Schemas
        direction LR
        DS("documents.py")
        QS("query.py")
        RS("responses.py")
    end
    
    subgraph Middleware
        direction LR
        MW("cors.py, error_handler.py, etc.")
    end

    subgraph Dependencies
        Dep("dependencies.py")
    end
    
    subgraph Core
        Orch("core.orchestrator")
    end

    %% Main assembly
    M -->|includes| DR
    M -->|includes| QR
    M -->|includes| HR
    M -->|includes| RR
    M -->|mounts| MW
    
    %% Routers to Dependencies and Schemas
    DR -->|uses| Dep
    DR -->|validates with| DS
    DR -->|responds with| RS
    
    QR -->|uses| Dep
    QR -->|validates with| QS
    QR -->|responds with| RS
    
    RR -->|uses| Dep
    
    %% Dependency to Core
    Dep -->|imports & caches| Orch
    
    %% Style definitions
    style FastAPI_App fill:#d1ffd6,stroke:#333,stroke-width:2px
    style Core fill:#ffe8d1,stroke:#333,stroke-width:2px
    
    classDef router fill:#d1ffd6,stroke:#1d7b34,stroke-width:1px,color:#000
    class DR,QR,HR,RR router

    classDef schema fill:#f5f5f5,stroke:#555,stroke-width:1px,stroke-dasharray: 5 5
    class DS,QS,RS schema
    
    classDef other fill:#e0e0e0,stroke:#333,stroke-width:1px
    class MW,Dep other
```

### Dependency Flow Description

1.  **Entry Point (`main.py`)**: The `main.py` file acts as the application's composition root. It creates the primary `FastAPI` instance, then imports and includes all the individual `APIRouter` objects from the `routers/` directory. It also applies any application-wide middleware from the `middleware/` directory.

2.  **Routers (The Controllers)**: Each file in the `routers/` directory defines a set of related API endpoints. These are the "Controllers" in an MVC analogy. Their primary dependencies are:
    -   **`dependencies.py`**: Every route that needs to perform a business logic operation calls `get_orchestrator()` to get a singleton instance of the `core` layer's orchestrator. This is the bridge between the API layer and the core logic.
    -   **`schemas/`**: For any endpoint that accepts request bodies (`POST`, `PATCH`) or has a structured response, the router imports Pydantic models from the `schemas/` directory. FastAPI uses these for automatic request validation, serialization, and OpenAPI documentation generation.

3.  **Dependencies (The Injector)**: The `dependencies.py` file is crucial. It contains the `get_orchestrator` function, which handles the lazy, thread-safe initialization of the `EnhancedAzureRAGOrchestrator`. This ensures that the heavy `core` object is created only once and shared across all API requests that need it, which is an efficient implementation of the singleton pattern.

4.  **Schemas (The Data Contracts)**: The `schemas/` directory defines the API's data contracts. These Pydantic models are distinct from the `core/models` and are specific to the API layer. They define exactly what a client must send in a request and what they can expect in a response.

5.  **Middleware**: The `middleware/` components are mounted by `main.py` to intercept the request/response lifecycle for cross-cutting concerns like logging, CORS policy enforcement, and global error handling.

***
[< Back to Documentation Hub](../../documentation_guide.md) | [< Back to API Overview](./directory_map.md)
