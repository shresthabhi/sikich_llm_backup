[< Back to Documentation Hub](../../documentation_guide.md) | [< Back to Core Overview](./directory_map.md)
***

# Core Deep Dive: `processing`

This document provides a detailed breakdown of the `core/processing` directory, which handles file transformation and enrichment.

### Tree Diagram

```mermaid
graph TD
    subgraph subgraph_0 ["core/processing"]
        direction LR
        D["deduplication.py"]
        FP["file_processor.py"]
        SC["chunker.py"]
        GE["graph_extractor.py"]
        DI["doc_intelligence.py\n(NEW)"]
        OCR["ocr.py\n(NEW)"]
        ED["entity_detector.py\n(NEW)"]
        Anon["anonymizer_v2.py\n(NEW)"]
        PPT["pptx_analyzer.py\n(NEW)"]
    end;
    style subgraph_0 fill:#ffe8d1,stroke:#333
```

### Architectural Role

The `processing` directory transforms unstructured files into structured, indexed, and enriched data. It handles deduplication, multi-format loading (including high-fidelity PDF parsing and OCR fallbacks), structure-aware chunking, knowledge graph extraction, and sensitive entity detection for anonymization.

---

### Technical Breakdown

| File | Role |
| :--- | :--- |
| **`deduplication.py`** | `DeduplicationService`: Calculates SHA-256 hashes to prevent processing duplicate files. |
| **`file_processor.py`** | `MultiFormatProcessor`: Unified interface for loading PDF, DOCX, and PPTX. Integrates `DocIntelligenceLoader` and `OCRProcessor`. |
| **`doc_intelligence.py`** | **NEW** — `DocIntelligenceLoader`: High-fidelity extraction using Azure AI Document Intelligence. Converts HTML tables to Markdown. |
| **`ocr.py`** | **NEW** — `OCRProcessor`: Fallback for scanned documents using `pytesseract` and `pdf2image`. |
| **`chunker.py`** | `SmartChunker`: Two-stage chunking (Header-based + Recursive character). Protects Markdown tables and propagates H1-H3 metadata. |
| **`graph_extractor.py`** | `DynamicGraphExtractor`: LLM-driven entity/relationship extraction from chunks into Cosmos Gremlin. |
| **`entity_detector.py`** | **NEW** — `EntityDetectionPipeline`: Multi-stage detection (Regex + NER + LLM) for PII and business entities. |
| **`anonymizer_v2.py`** | **NEW** — `AnonymizerV2`: Redacts documents by replacing approved entities with consistent opaque IDs (e.g. `[ENTITY_001]`). |
| **`pptx_analyzer.py`** | **NEW** — `PPTXAnalyzer`: Specialized logic for extracting slide structure and speaker notes from PowerPoint files. |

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
- The processing version stamp written by `IngestService` is `"v2_smart_headers"`. Documents processed with the old plain `RecursiveCharacterTextSplitter` carry `"v1_markdown_headers"`.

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

### Technical Notes

- Chunk text is capped at 1500 characters before being sent to the LLM to stay within token budget and control cost.
- Entity IDs follow the convention `{label_lowercase}_{normalized_name}` (e.g., `person_john_smith`), enabling cross-chunk deduplication.
- The extractor is gated by `self.graph_repo` — it is never called if the graph is not configured.

---

## Related Documentation

- [Core Directory Map](./directory_map.md)
- [Doc Intelligence & OCR](./deep_dive_doc_intelligence.md) — detail on PDF processing fallbacks.
- [Anonymization Pipeline](./deep_dive_anonymization.md) — detail on entity detection and redaction.
- [IngestService Logic](./logic_ingest_service.md) — where these processors are called in the pipeline.

***
[< Back to Documentation Hub](../../documentation_guide.md) | [< Back to Core Overview](./directory_map.md)
