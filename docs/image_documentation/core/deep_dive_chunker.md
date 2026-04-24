[< Back to Documentation Hub](../../documentation_guide.md) | [< Back to Core Overview](./directory_map.md)
***

# Core Layer: Smart Chunker Deep Dive

This document details the `SmartChunker`, a two-stage document splitting pipeline designed to preserve hierarchical structure and ensure that markdown tables are never split mid-row.

## Architecture Overview

The chunker prioritizes markdown structure (H1, H2, H3 headers) and uses character-based splitting as a fallback for oversized sections.

```mermaid
classDiagram
    class SmartChunker {
        +chunk_size int
        +chunk_overlap int
        +split_documents(documents) List~Document~
        -_extract_tables(text) Tuple
        -_split_text_only(doc) List~Document~
    }

    class MarkdownHeaderTextSplitter {
        +headers_to_split_on list
        +split_text(text) List~Document~
    }

    class RecursiveCharacterTextSplitter {
        +chunk_size int
        +chunk_overlap int
        +split_documents(docs) List~Document~
    }

    SmartChunker --> MarkdownHeaderTextSplitter : Stage 1
    SmartChunker --> RecursiveCharacterTextSplitter : Stage 2
```

## Two-Stage Splitting Process

### Stage 1: Markdown Header Splitting
The chunker first attempts to split the text based on `#`, `##`, and `###` headers.
- **Benefit**: Keeps logical sections (e.g., "Scope of Work", "Pricing") together in a single chunk if they are smaller than `chunk_size`.
- **Metadata Propagation**: The header text is added to the chunk's metadata as `H1`, `H2`, or `H3`. This allows the search index to filter or boost results based on section titles.

### Stage 2: Recursive Character Splitting
If a section produced by Stage 1 is still larger than `chunk_size`, it is passed to the `RecursiveCharacterTextSplitter`.
- **Benefit**: Ensures that no individual chunk exceeds the token limits of the embedding model while maintaining as much semantic context as possible through overlapping text.

## Table Preservation Logic

The `SmartChunker` includes a specialized regex-based pre-processor that protects markdown tables from being split.

```mermaid
flowchart TD
    Start([Raw Text]) --> TableExt[Extract Markdown Tables\nReplace with __TABLE_N__]
    TableExt --> Stage1[Stage 1: Header Split\nPropagate H1/H2/H3]
    Stage1 --> Stage2[Stage 2: Char Split\nRespect chunk_size]
    
    Stage2 --> Check{Contains Placeholder?}
    Check -->|"Yes"| Reinsert[Re-insert Table Text\nAtomic Unit]
    Check -->|"No"| Final[Final Chunks]
    Reinsert --> Final
```

## Key Details

| Component | Logic |
| :--- | :--- |
| **Header Splits** | `[("#", "H1"), ("##", "H2"), ("###", "H3")]` |
| **Table Regex** | Detects header row, separator (`|---|`), and data rows as one unit. |
| **Metadata Merging** | Chunks inherit metadata from the parent file (e.g., `file_hash`, `tags`) AND the section headers (e.g., `H1`). |
| **Fallback** | If `MarkdownHeaderTextSplitter` fails (e.g., non-markdown text), the system gracefully falls back to a standard `RecursiveCharacterTextSplitter`. |

## Implementation Notes

- **Strip Headers**: Set to `False` in `MarkdownHeaderTextSplitter` so that the actual header text remains *inside* the chunk body for the embedding model to see, in addition to being in the metadata.
- **Standalone Tables**: If a table is so large that it isn't "claimed" by a surrounding text chunk during Stage 2, it is emitted as its own standalone chunk with `chunk_type: "table"`.

***
[< Back to Documentation Hub](../../documentation_guide.md) | [< Back to Core Overview](./directory_map.md)
