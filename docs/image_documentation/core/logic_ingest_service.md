[< Back to Documentation Hub](../../documentation_guide.md) | [< Back to Core Overview](./directory_map.md)
***

# Core Logic Diagram: IngestService

This diagram details the structure of the `IngestService` class, which is responsible for the entire file ingestion and processing pipeline.

```mermaid
classDiagram
    direction TB

    class IngestService {
        <<Service>>
        -MetadataRepository metadata_repo
        -BlobRepository blob_repo
        -AzureSearch vector_store
        -RecursiveCharacterTextSplitter text_splitter
        -MultiFormatProcessor file_processor
        -DeduplicationService dedup_service
        -LLMProvider llm_provider
        -GraphRepository graph_repo
        
        +ingest_and_index(files, tags) dict
        #_process_single_file(file, tags) dict
        #_retrieve_chunks_for_file(file_hash) list
        #_generate_and_save_summary(file_hash, version, metadata) void
        #_extract_and_save_entities(file_hash, version, metadata) void
        #_populate_graph(file_hash, version, metadata) void
    }
    
    class FileMetadata {
        <<Model>>
        +file_hash
        +original_filename
        +...
        +short_summary
        +long_summary
        +extracted_entities
    }

    class MultiFormatProcessor {
        <<Helper>>
        +load_document(path, type)
    }

    class DeduplicationService {
        <<Helper>>
        +check_duplicate(hash)
    }

    IngestService --> FileMetadata : Creates
    IngestService --> MultiFormatProcessor : Uses
    IngestService --> DeduplicationService : Uses
```

### Class Description

The `IngestService` orchestrates the complex process of turning a raw user-uploaded file into a fully indexed and enriched entity in the system.

-   **Dependencies**: It is initialized with a comprehensive set of dependencies, including repositories for data access, the vector store for indexing, and helpers for processing. This is a clear example of Dependency Injection.

-   **Public Methods**:
    -   `ingest_and_index()`: The primary public method. It iterates through a list of uploaded files and calls the internal `_process_single_file` for each one, collecting the results.

-   **Internal (Protected) Methods**: The core logic is broken down into several protected methods:
    -   `_process_single_file()`: This is the main workflow for a single file. It sequentially calls other components to perform deduplication, file processing, blob upload, chunking, and indexing. After the core indexing is complete, it triggers the enrichment steps.
    -   `_generate_and_save_summary()`: Calls the LLM to generate short and long summaries of the document content.
    -   `_extract_and_save_entities()`: Calls the LLM to extract key entities (like client name, project name) from the document content.
    -   `_populate_graph()`: Uses the extracted entities to create nodes and relationships in the graph database.
    -   `_retrieve_chunks_for_file()`: A helper method used by the enrichment functions to get the text content for a file that has already been indexed.

***
[< Back to Documentation Hub](../../documentation_guide.md) | [< Back to Core Overview](./directory_map.md)
