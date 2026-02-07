[< Back to Documentation Hub](../../documentation_guide.md) | [< Back to Core Overview](./directory_map.md)
***

# Core Deep Dive: `repositories`

This document provides a detailed breakdown of the `core/repositories` directory.

### Tree Diagram

```mermaid
graph TD
    subgraph subgraph_0 ["core/repositories"]
        direction LR
        BR["base_repository.py"]
        BlR["blob_repository.py"]
        GR["graph_repository.py"]
        MR["metadata_repository.py"]
        MM["metadata_manager.py (Legacy)"]
    end;
    style subgraph_0 fill:#ffe8d1,stroke:#333
```

### Architectural Role

The `repositories` directory implements the Repository Pattern and acts as the application's **Data Access Layer (DAL)**. Its architectural function is to completely abstract the underlying data sources from the business logic (services). Whether data is stored in Azure Table Storage, Blob Storage, or Cosmos DB, the services don't need to know the specific SDKs or query languages. They simply call methods on the repositories, like `metadata_repo.save()` or `blob_repo.download()`. This decoupling is critical for maintainability and testing, as it allows the data source to be swapped without changing the business logic, and enables the use of mock repositories in unit tests.

---

### Technical Breakdown

| File | Role |
| :--- | :--- |
| **`base_repository.py`** | Defines a common interface or base class for other repositories. This encourages a consistent method-naming convention (e.g., `save`, `get_by_id`, `delete`) across different repository implementations, though its usage may be more for convention than strict enforcement in a dynamically-typed language. |
| **`blob_repository.py`** | This repository encapsulates all interactions with **Azure Blob Storage**. It provides methods for uploading, downloading, deleting, and generating temporary access URLs (SAS tokens) for the raw files stored in blob containers. |
| **`graph_repository.py`** | This repository is responsible for all communication with the **Azure Cosmos DB (Gremlin API)** graph database. It provides methods to `upsert` (create or update) nodes (vertices) and edges, and to delete them, abstracting away the Gremlin query language. |
| **`metadata_repository.py`** | This repository handles all CRUD (Create, Read, Update, Delete) operations for document metadata in **Azure Table Storage**. It provides methods to save new `FileMetadata` objects, retrieve them by hash, list them, and update them. It abstracts the specifics of the `azure-data-tables` SDK. |
| **`metadata_manager.py`** | This appears to be an older, legacy version of the metadata repository. The `EnhancedAzureRAGOrchestrator` initializes it, but the newer services seem to prefer the `AzureTableMetadataRepository`. It serves a similar purpose but may be in the process of being phased out in favor of the more cleanly-named `metadata_repository.py`. |

***
[< Back to Documentation Hub](../../documentation_guide.md) | [< Back to Core Overview](./directory_map.md)
