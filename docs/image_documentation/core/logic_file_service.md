[< Back to Documentation Hub](../../documentation_guide.md) | [< Back to Core Overview](./directory_map.md)
***

# Core Logic Diagram: FileService

This diagram details the structure of the `FileService` class, which manages the lifecycle of existing documents in the system.

```mermaid
classDiagram
    direction TB

    class FileService {
        <<Service>>
        -MetadataRepository metadata_repo
        -BlobRepository blob_repo
        -AzureSearch vector_store
        -GraphRepository graph_repo
        
        +list_files(tags) list
        +delete_file(file_hash) bool
        +update_file_tags(file_hash, tags) bool
        +search_files(...) dict
        +bulk_delete_files(hashes) dict
        +bulk_tag_files(hashes, tags) dict
    }
    
    class MetadataRepository {
        <<Repository>>
    }
    class BlobRepository {
        <<Repository>>
    }
    class GraphRepository {
        <<Repository>>
    }
    class AzureSearch {
        <<Vector Store>>
    }

    FileService --> MetadataRepository : Uses
    FileService --> BlobRepository : Uses
    FileService --> GraphRepository : Uses
    FileService --> AzureSearch : Uses
```

### Class Description

The `FileService` is responsible for all management operations on documents that have already been ingested. While the `IngestService` is for adding new documents, the `FileService` is for listing, searching, and deleting them.

-   **Dependencies**: It requires access to all data repositories (`Metadata`, `Blob`, `Graph`) and the `vector_store` to perform a complete cleanup of a file.

-   **Public Methods**:
    -   `list_files()`: Retrieves a list of all document metadata from the `MetadataRepository`, with optional filtering by tags.
    -   `search_files()`: Provides advanced search capabilities with pagination, sorting, and filtering on multiple fields by calling the corresponding search method on the `MetadataRepository`.
    -   `delete_file()`: This is a critical method that performs a full-system deletion of a single file. It's a multi-step process:
        1.  Deletes the document's chunks from the `AzureSearch` vector store.
        2.  Deletes the raw file from `Azure Blob Storage`.
        3.  Deletes the corresponding node and edges from the `GraphRepository`.
        4.  Deletes the final metadata record from the `MetadataRepository` (Table Storage).
    -   `update_file_tags()`: Updates the list of tags for a given document in the `MetadataRepository`.
    -   `bulk_delete_files()` / `bulk_tag_files()`: Methods that iterate through a list of file hashes to perform delete or tag operations on multiple documents at once.

***
[< Back to Documentation Hub](../../documentation_guide.md) | [< Back to Core Overview](./directory_map.md)
