[< Back to Documentation Hub](../../documentation_guide.md) | [< Back to Core Overview](./directory_map.md)
***

# Core Deep Dive: `processing`

This document provides a detailed breakdown of the `core/processing` directory.

### Tree Diagram

```mermaid
graph TD
    subgraph subgraph_0 ["core/processing"]
        direction LR
        D["deduplication.py"]
        FP["file_processor.py"]
        SC["chunker.py\n(NEW)"]
        GE["graph_extractor.py\n(NEW)"]
    end;
    style subgraph_0 fill:#ffe8d1,stroke:#333
```

### Architectural Role

The `processing` directory contains the logic for handling the initial, raw processing of incoming files. Its architectural role is to transform unstructured, user-provided files into a structured, enrichable format that the rest of the system can work with. It sits at the beginning of the ingestion pipeline and is responsible for four key functions: ensuring data uniqueness (deduplication), handling the complexity of multiple file formats (file processing), producing structure-aware document chunks (smart chunking), and extracting dynamic knowledge graph entities from chunk text (graph extraction). This isolates the "messy" work of file handling and NLP, providing a clean stream of text, metadata, and graph data to downstream services.

---

### Technical Breakdown

| File | Role |
| :--- | :--- |
| **`deduplication.py`** | Contains the `DeduplicationService`. Its sole responsibility is to prevent duplicate files from being processed. It calculates a SHA-256 hash of file contents and checks if that hash already exists in `MetadataRepository`. It provides a clear "is duplicate?" check before any expensive processing or storage operations are performed. |
| **`file_processor.py`** | Contains the `MultiFormatProcessor` class. This crucial component abstracts the complexity of handling different document types (PDF, DOCX, PPTX, etc.). It uses `unstructured` and other tools to detect a file's type, extract its text content, and potentially convert unsupported formats. It provides a single `load_document` method that `IngestService` can call without knowing the specifics of the file format. |
| **`chunker.py`** | **NEW** — Contains `SmartChunker`, a two-stage chunker that replaces the plain `RecursiveCharacterTextSplitter`. Stage 1 uses `MarkdownHeaderTextSplitter` to split on `#`, `##`, `###` boundaries, propagating header text as `H1`, `H2`, `H3` metadata keys on each chunk. Stage 2 applies `RecursiveCharacterTextSplitter` to any chunk that is still larger than `chunk_size`. If no headers are found, Stage 2 is applied to the full document. The interface is identical to `RecursiveCharacterTextSplitter.split_documents()` — a drop-in replacement. |
| **`graph_extractor.py`** | **NEW** — Contains `DynamicGraphExtractor`. For each document chunk it calls the fast LLM to extract a JSON list of named entities and relationships. It deduplicates entities across chunks using consistent node IDs, then upserts vertices and edges into the Cosmos DB Gremlin graph via `GraphRepository`. Each extracted entity gets a `MENTIONED_IN` edge to the Document vertex, linking the dynamic layer to the structured layer created by `_populate_graph()`. |

---

## `SmartChunker` — Deep Dive

### Class Diagram

```mermaid
classDiagram
    class SmartChunker {
        +int chunk_size
        +int chunk_overlap
        -MarkdownHeaderTextSplitter _header_splitter
        -RecursiveCharacterTextSplitter _char_splitter
        +split_documents(documents: List[Document]) List[Document]
        -_split_single(doc: Document) List[Document]
    }

    class MarkdownHeaderTextSplitter {
        +split_text(text: str) List[Document]
    }

    class RecursiveCharacterTextSplitter {
        +split_documents(docs: List[Document]) List[Document]
    }

    SmartChunker --> MarkdownHeaderTextSplitter : Stage 1
    SmartChunker --> RecursiveCharacterTextSplitter : Stage 2 fallback
```

### Processing Flow

```mermaid
flowchart TD
    A["split_documents(documents)"] --> B["For each Document"]
    B --> C["_split_single(doc)"]
    C --> D["Stage 1: MarkdownHeaderTextSplitter.split_text(doc.page_content)"]
    D --> E{Headers found?}
    E -- No --> F["Stage 2: char_splitter.split_documents([doc])"]
    E -- Yes --> G["For each header_chunk"]
    G --> H{Chunk > chunk_size?}
    H -- Yes --> I["Stage 2: char_splitter.split_documents([merged_doc])"]
    H -- No --> J["Append merged_doc"]
    I --> K["Merge doc.metadata + header_chunk.metadata"]
    J --> K
    K --> L["Collect results"]
    F --> L
    L --> M{Any results?}
    M -- No --> F
    M -- Yes --> N["Return chunks with H1/H2/H3 metadata"]
```

### Key Variables

| Name | Type | Default | Purpose |
| :--- | :--- | :--- | :--- |
| `chunk_size` | `int` | `1000` | Maximum character size of a single chunk after Stage 2. |
| `chunk_overlap` | `int` | `150` | Character overlap between consecutive chunks for context continuity. |
| `HEADER_SPLITS` | `list` | `[("#", "H1"), ("##", "H2"), ("###", "H3")]` | Mapping of markdown header levels to metadata key names. |

### Technical Notes

- `strip_headers=False` is passed to `MarkdownHeaderTextSplitter`, meaning header text is kept inside the chunk body as well as being written to metadata. This gives the LLM the header context inline.
- The processing version stamp written by `IngestService` is `"v2_smart_headers"`. Documents processed with the old plain `RecursiveCharacterTextSplitter` carry `"v1_markdown_headers"` (a historical misnomer). Reprocess with `target_version="v2_smart_headers"` to upgrade them.

---

## `DynamicGraphExtractor` — Deep Dive

### Class Diagram

```mermaid
classDiagram
    class DynamicGraphExtractor {
        -AzureChatOpenAI llm
        -GraphRepository graph_repo
        +extract_and_upsert(chunks: List[Document], file_hash: str) Dict
        -_extract_from_chunk(text: str) Optional[Dict]
        -_parse_response(raw: str) Dict
    }

    class GraphRepository {
        +upsert_node(label, node_id, properties)
        +upsert_edge(from_id, to_id, edge_label, from_pk, to_pk)
    }

    DynamicGraphExtractor --> GraphRepository : upserts entities and edges
```

### Processing Flow

```mermaid
flowchart TD
    A["extract_and_upsert(chunks, file_hash)"] --> B["For each chunk"]
    B --> C["_extract_from_chunk(chunk.page_content[:1500])"]
    C --> D["LLM call with EXTRACTION_PROMPT"]
    D --> E["_parse_response(raw)"]
    E --> F{Parse OK?}
    F -- No --> G["errors++, continue"]
    F -- Yes --> H["Accumulate entities by ID (last-write-wins)"]
    H --> I["Accumulate relationships"]
    B --> J["After all chunks"]
    J --> K["For each unique entity"]
    K --> L["graph_repo.upsert_node(label, eid, properties)"]
    L --> M["graph_repo.upsert_edge(eid → file_hash, MENTIONED_IN)"]
    M --> N["entities_upserted++"]
    J --> O["For each relationship"]
    O --> P{Both endpoints in all_entities?}
    P -- No --> Q["Skip"]
    P -- Yes --> R["graph_repo.upsert_edge(from_id, to_id, rel_type)"]
    R --> S["relationships_upserted++"]
    N --> T["Return stats dict"]
    S --> T
```

### Key Variables

| Name | Type | Default | Purpose |
| :--- | :--- | :--- | :--- |
| `EXTRACTION_PROMPT` | `str` | — | Instructs the LLM to return a JSON object with `entities` and `relationships` arrays. |
| Entity `label` values | `str` | — | `Person`, `Organization`, `Project`, `Technology`, `Location`, `Concept`, `Product`, `Date`, `Value` |
| Relationship `type` values | `str` | — | `WORKS_FOR`, `LOCATED_IN`, `PART_OF`, `USES`, `INVOLVES`, `RELATED_TO`, `REQUIRES`, `BELONGS_TO` |
| `MENTIONED_IN` | edge type | — | Links every extracted entity vertex back to the Document vertex for the source document. |

### Technical Notes

- Chunk text is capped at 1500 characters before being sent to the LLM to stay within token budget and control cost.
- Entity IDs follow the convention `{label_lowercase}_{normalized_name}` (e.g., `person_john_smith`), enabling cross-chunk deduplication.
- The extractor is gated by `self.graph_repo` — it is never called if the graph is not configured. `IngestService._extract_dynamic_graph()` wraps the call in `try/except` so failures never break the ingestion pipeline.

---

## Related Documentation

- [Core Directory Map](./directory_map.md)
- [IngestService Logic](./logic_ingest_service.md) — shows where `SmartChunker` and `DynamicGraphExtractor` are called in the pipeline
- [Orchestrator Logic](./logic_orchestrator.md) — shows how `SmartChunker` is wired as `self.text_splitter`
- [Reprocessing Flow](../use-cases/reprocessing_flow.md) — how to trigger re-chunking or dynamic graph extraction on existing documents

***
[< Back to Documentation Hub](../../documentation_guide.md) | [< Back to Core Overview](./directory_map.md)
