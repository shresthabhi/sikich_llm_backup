# Backend Operations Guide

This section provides a **non-technical explanation** of what happens behind the scenes when you use the Sikich Assistant. Designed for business stakeholders who want to understand the system's operations without getting into technical implementation details.

## Overview

The Sikich Assistant works like a team of specialized workers:
- **Intake Worker**: Receives and checks your documents
- **Preparation Team**: Breaks documents into manageable pieces and stores them
- **Indexing Team**: Creates a searchable index (like a card catalog in a library)
- **Enrichment Team**: Adds valuable context and insights
- **Knowledge Architect**: Builds connections between documents
- **Search Expert**: Helps find the right information when you ask
- **Document Crafter**: Creates new documents based on templates

---

## Quick Navigation

- [**File Upload Operations**](file_upload_operations.md) — What happens from the moment you upload a file until it's ready for search
- [**Chunking & Indexing**](chunking_and_indexing.md) — How the system breaks documents apart and makes them searchable
- [**Metadata & Tagging**](metadata_and_tagging.md) — What information the system collects and how it's organized
- [**Data Enrichment**](data_enrichment.md) — How the system adds AI-generated insights
- [**Search & Retrieval**](search_and_retrieval.md) — How the system finds the right information when you ask questions
- [**Anonymization Pipeline**](anonymization_pipeline.md) — How sensitive information is protected
- [**Document Generation**](document_generation_operations.md) — How the system creates documents from templates
- [**System Workflow Timeline**](workflow_timeline.md) — When everything happens and in what order

---

## How Everything Fits Together

```mermaid
graph LR
    A["📄 File Upload"] --> B["✅ Duplicate Check"]
    B --> C["📖 Text Extraction"]
    C --> D["🔪 Smart Chunking"]
    D --> E["🔒 Secure Storage"]
    E --> F["🎓 AI Enrichment"]
    F --> G["🔍 Indexing"]
    G --> H["📚 Ready for Search"]
    
    H --> I{"User Action"}
    I -->|Ask Question| J["🤖 AI Agent"]
    I -->|Generate Document| K["📝 Document Generator"]
    I -->|Browse Knowledge| L["🗺️ Knowledge Graph"]
    
    J --> M["📤 Answer with Sources"]
    K --> N["📄 New Document"]
    L --> O["🔗 Document Connections"]
    
    style A fill:#e1f5ff
    style H fill:#c8e6c9
    style M fill:#fff9c4
    style N fill:#fff9c4
    style O fill:#fff9c4
