[< Back to Documentation Hub](../../documentation_guide.md) | [< Back to Core Overview](./directory_map.md)
***

# Core Layer: Dynamic Graph Extractor Deep Dive

This document details the `DynamicGraphExtractor`, which uses an LLM to perform automated knowledge graph extraction from document chunks, populating a Cosmos DB Gremlin database with entities and their relationships.

## Overview

The `DynamicGraphExtractor` complements the system's structured extraction by identifying "open-world" entities and relationships that aren't part of the core business schema (Client, Project, Technology). It runs as an enrichment step during document ingestion or reprocessing.

```mermaid
classDiagram
    class DynamicGraphExtractor {
        +llm AzureChatOpenAI
        +graph_repo GraphRepository
        +extract_and_upsert(chunks, file_hash) Dict
        -_extract_from_chunk(text) Optional~Dict~
        -_parse_response(raw) Dict
    }

    class GraphRepository {
        +upsert_node(label, node_id, properties) void
        +upsert_edge(from_id, to_id, label, ...) void
    }

    DynamicGraphExtractor --> GraphRepository : upserts to
```

## Extraction Schema

The extractor follows a strict schema for entity labels and relationship types to ensure the resulting graph is clean and traversable.

### Entity Labels
- `Person`, `Organization`, `Location`, `Project`, `Technology`, `Concept`, `Product`, `Date`, `Value`

### Relationship Types
- `WORKS_FOR`, `LOCATED_IN`, `PART_OF`, `USES`, `INVOLVES`, `RELATED_TO`, `REQUIRES`, `BELONGS_TO`, `MENTIONED_IN`

## Process Flow

```mermaid
flowchart TD
    Start([List of Chunks + File Hash]) --> Loop{Next Chunk?}
    
    Loop -->|"Yes"| LLM[LLM Extraction\nPrompt for JSON]
    LLM --> Accumulate[Accumulate unique entities\nand relationships]
    Accumulate --> Loop
    
    Loop -->|"No"| UpsertNode[Upsert Entity Vertices\nID = label_name]
    UpsertNode --> LinkDoc[Create MENTIONED_IN edge\nEntity -> Document]
    LinkDoc --> UpsertEdge[Upsert Inter-Entity Edges\ne.g. Person -> WORKS_FOR -> Org]
    
    UpsertEdge --> End([Extraction Stats])
```

## Key Features

- **Deduplication**: Entity IDs are generated using a consistent `label_normalized_name` format (e.g., `person_john_smith`). This ensures that if John Smith is mentioned in 10 different chunks, he is represented as a single vertex in the graph.
- **Source Attribution**: Every extracted entity vertex is automatically linked to the source document vertex via a `MENTIONED_IN` edge.
- **Fine Granularity**: By processing chunk-by-chunk (capped at 1500 characters per LLM call), the system can capture specific relationships that might be lost in a global document-level summary.
- **Fail-Safe Parsing**: The extractor uses a robust "brace-search" JSON parser to handle LLM responses that might include conversational filler or markdown fences.

## Example Graph Structure

If a chunk contains the text *"John Smith is the lead architect at Acme Corp in New York"*, the extractor will produce:
1.  **Vertex**: `Person (id: person_john_smith)`
2.  **Vertex**: `Organization (id: org_acme_corp)`
3.  **Vertex**: `Location (id: location_new_york)`
4.  **Edge**: `person_john_smith --[WORKS_FOR]--> org_acme_corp`
5.  **Edge**: `org_acme_corp --[LOCATED_IN]--> location_new_york`
6.  **Edge**: `person_john_smith --[MENTIONED_IN]--> {file_hash}`

***
[< Back to Documentation Hub](../../documentation_guide.md) | [< Back to Core Overview](./directory_map.md)
