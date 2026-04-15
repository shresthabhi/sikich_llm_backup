[< Back to Documentation Hub](../../documentation_guide.md) | [< Back to Core Overview](./directory_map.md)
***

# Core Layer: Reprocessing Logic Flow

This document details the `ReprocessingService`, which provides a unified mechanism to backfill or update processing steps (summarization, enrichment, anonymization) for existing documents.

## Reprocessing Flow Overview

The service identifies documents that are missing a specific version of a process and executes the requested logic via the `IngestService`.

```mermaid
flowchart TD
    Start([Process Name + Target Version]) --> Find[Find Files without\nTarget Version]
    Find --> Loop{Next File?}
    
    Loop -->|"Yes"| Load[Load Metadata Object]
    Load --> ProcessType{Process Name?}
    
    ProcessType -->|"chunking"| Rechunk[Re-chunk and Re-index]
    ProcessType -->|"summarization"| Summary[Generate Summaries]
    ProcessType -->|"entity_extraction"| NER[Extract Entities]
    ProcessType -->|"graph_population"| Graph[Populate Graph]
    ProcessType -->|"anonymization"| Anon[Run Anonymization V2]
    ProcessType -->|"dynamic_graph_extraction"| DynGraph[Dynamic Graph Extraction]
    
    Rechunk --> SuccessCheck
    Summary --> SuccessCheck
    NER --> SuccessCheck
    Graph --> SuccessCheck
    Anon --> SuccessCheck
    DynGraph --> SuccessCheck
    
    SuccessCheck{Success?}
    SuccessCheck -->|"Yes"| Update[Update Metadata and\nVersion Stamp]
    SuccessCheck -->|"No"| LogError[Log Error and\nAdd to Failed List]
    
    Update --> Loop
    LogError --> Loop
    
    Loop -->|"No"| End([Job Result Summary])
```

## Key Process Handlers

The `ReprocessingService` primarily acts as an orchestrator, delegating the actual work to private methods in the `IngestService`.

| Process Name | Action | Version Stamp |
| :--- | :--- | :--- |
| `chunking` | Deletes old chunks from Azure Search and re-chunks using the current `SmartChunker` strategy. | `v1` or `v2` |
| `summarization` | Generates short and long summaries using an LLM. | `v1` |
| `entity_extraction` | Extracts core business entities (Client, Project). | `v1` |
| `dynamic_graph_extraction` | Runs the LLM-driven graph extraction (Person, Org, Relationship). | `v1` |
| `anonymization` | Runs the V2 redaction pipeline using the current approved list. | `anon_v1` |

## Anonymization V2 Reprocessing

Special logic for anonymizing existing documents using approved name lists:
1.  **Download**: Fetches the original file blob.
2.  **Redact**: Uses `AnonymizerV2` with `approved_names` to create an anonymized text document.
3.  **Upload**: Saves the new anonymized text as a separate blob (prefixed with `{hash}_anon_`).
4.  **Index**: Chunks the anonymized text and pushes it to the vector store with `is_anonymized = 'true'`.
5.  **Sync**: Copies the `document_category` and other key metadata to the new anonymized chunks.

## Error Handling

- **Partial Success**: The service tracks succeeded and failed file hashes separately. A single file failure does not stop the entire job.
- **Verification**: After a process runs, the service explicitly checks if the `processing_versions` dictionary was updated by the handler. If not, it is marked as a failure.

***
[< Back to Documentation Hub](../../documentation_guide.md) | [< Back to Core Overview](./directory_map.md)
