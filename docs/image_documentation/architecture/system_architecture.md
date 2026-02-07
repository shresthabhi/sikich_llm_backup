[< Back to Documentation Hub](../documentation_guide.md)
***
# System Architecture Diagram (C4-Style)

This diagram provides a high-level overview of the system architecture, illustrating the main containers and their interactions, in the spirit of a C4 model 'Container' diagram.

```mermaid
graph TD
    subgraph "User"
        direction LR
        user_actor("User")
    end

    subgraph "Frontend Layer"
        style FrontendLayer fill:#d1e8ff,stroke:#333,stroke-width:2px
        frontend_spa("React SPA (Vite)\n[frontend]")
    end

    subgraph "API Layer"
        style ApiLayer fill:#d1ffd6,stroke:#333,stroke-width:2px
        api_gateway("FastAPI Application\n[api]")
    end

    subgraph "Core Logic Layer"
        style CoreLayer fill:#ffe8d1,stroke:#333,stroke-width:2px
        core_orchestrator("Orchestrator & Services\n[core]")
    end

    subgraph "Deployment Environment"
        style DeploymentEnv fill:#f0f0f0,stroke:#333,stroke-width:2px
        docker_container("Docker Container")
    end

    subgraph "Azure Cloud Services"
        direction TB
        azure_openai("Azure OpenAI\n(Embeddings & Chat Models)")
        azure_ai_search("Azure AI Search\n(Vector Store)")
        azure_blob_storage("Azure Blob Storage\n(File Store)")
        azure_table_storage("Azure Table Storage\n(Metadata Store)")
        azure_cosmos_gremlin("Azure Cosmos DB\n(Gremlin API - Graph Data)")
    end

    %% Connections
    user_actor -- "Interacts with" --> frontend_spa
    frontend_spa -- "Makes HTTP API Calls to" --> api_gateway
    api_gateway -- "Delegates business logic to" --> core_orchestrator

    core_orchestrator -- "Uses for LLM & Embeddings" --> azure_openai
    core_orchestrator -- "Uses for Semantic Search" --> azure_ai_search
    core_orchestrator -- "Uses for File Persistence" --> azure_blob_storage
    core_orchestrator -- "Uses for Metadata CRUD" --> azure_table_storage
    core_orchestrator -- "Uses for Graph Operations" --> azure_cosmos_gremlin

    api_gateway -- "Is packaged into" --> docker_container
    core_orchestrator -- "Is packaged into" --> docker_container
    
    style user_actor fill:#fff,stroke:#000,stroke-width:2px

    classDef frontend fill:#d1e8ff,stroke:#333,stroke-width:2px;
    classDef api fill:#d1ffd6,stroke:#333,stroke-width:2px;
    classDef core fill:#ffe8d1,stroke:#333,stroke-width:2px;
    classDef deployment fill:#f0f0f0,stroke:#333,stroke-width:2px;

    class frontend_spa frontend;
    class api_gateway api;
    class core_orchestrator core;
    class docker_container deployment;

end
```

### Description

| Component | Layer | Description |
| :--- | :--- | :--- |
| **User** | - | The end-user interacting with the system through the web interface. |
| **React SPA** | `Frontend` | The client-side application built with React and Vite. It provides the user interface for chat, file uploads, and document management. |
| **FastAPI Application** | `API` | The backend server that exposes a RESTful API. It handles incoming HTTP requests from the frontend, validates them, and passes them to the core layer. |
| **Orchestrator & Services** | `Core` | The heart of the application. This layer contains all the business logic, including the RAG pipeline, agentic workflows, document processing, and services for interacting with Azure. |
| **Docker Container** | `Deployment` | The runtime environment for the application. The FastAPI backend and Core logic are packaged into a Docker image for consistent and scalable deployment. |
| **Azure Services** | - | External PaaS services that provide the persistence and AI capabilities for the system. |

```
***
[< Back to Documentation Hub](../documentation_guide.md)
