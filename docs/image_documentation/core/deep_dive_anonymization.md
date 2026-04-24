[< Back to Documentation Hub](../../documentation_guide.md) | [< Back to Core Overview](./directory_map.md)
***

# Core Layer: Anonymization Pipeline Deep Dive

This document details the V2 anonymization system, which implements a "Human-in-the-Loop" workflow for detecting and redacting sensitive entities (PII, client names, etc.) using unique opaque placeholders.

## Architecture Overview

The system is split into **Discovery** (finding candidates) and **Redaction** (applying approved mappings).

```mermaid
classDiagram
    class AnonymizationServiceV2 {
        +pipeline EntityDetectionPipeline
        +discover_entities(text, llm, ...) List~Dict~
        +redact_text(text, approved_list) Tuple~str, dict~
    }

    class EntityDetectionPipeline {
        +spacy_model str
        +detect(text, llm) List~Entity~
        -_verify_with_llm(entities, llm) List~Entity~
    }

    class NameListService {
        +table_client TableClient
        +redact_table str
        +dnr_table str
        +add_redact_name(name, status) Dict
        +approve_redact_names(names) Dict
        +extract_candidates_from_files(hashes) Dict
    }

    class EntityMapper {
        +get_placeholder(original, label) str
        +get_mapping() Dict
    }

    AnonymizationServiceV2 --> EntityDetectionPipeline : uses for discovery
    NameListService --> AnonymizationServiceV2 : uses for bulk extraction
    AnonymizationServiceV2 ..> EntityMapper : uses for consistent IDs
```

## Key Components

### EntityDetectionPipeline

Located in `core/processing/entity_detector.py`. It uses a multi-stage approach to find sensitive data:
1.  **Structured Detection**: Regex-based detection for Emails, Phone Numbers, and IP Addresses.
2.  **NER (Named Entity Recognition)**: Uses SpaCy (`en_core_web_lg`) to find Organizations (ORG) and People (PERSON).
3.  **Span Repair**: Custom logic to fix NER errors (e.g., ensuring honorifics like "Dr." or suffixes like "LLC" are included in the span).
4.  **LLM Verification**: Optionally sends candidates to an LLM to prune false positives (e.g., generic nouns incorrectly labeled as organizations).
5.  **LLM Discovery**: A "smart" extraction step that specifically looks for disguised names (e.g., "Client 1", "Vendor X") which traditional NER often misses.

### AnonymizationServiceV2

Located in `core/processing/anonymizer_v2.py`.
- **Discovery Mode**: Returns metadata about found entities (name, label, confidence, source).
- **Redaction Mode**: Uses the `EntityMapper` to replace every occurrence of an approved name with a consistent ID like `[ENTITY_001]` or `[EMAIL_001]`.

### NameListService

Located in `core/services/name_list_service.py`. It manages the persistence layer in Azure Table Storage.
- **Redact List**: Stores pending and approved entities.
- **DNR (Do Not Redact) List**: A blacklist of terms that should never be flagged (e.g., the company's own name). Adding a name to DNR automatically removes it from the Redact list.
- **Mapping Table**: Persists the `placeholder -> original_value` mapping for every version, allowing admins to "de-anonymize" for auditing if necessary.

## The Entity Mapper

The `EntityMapper` ensures consistency across a batch of documents. If "Acme Corp" appears in 10 different files, it will always be replaced by the same ID (e.g., `[ENTITY_005]`) within that anonymization version.

| Label | Placeholder Prefix | Example |
| :--- | :--- | :--- |
| ORG / PERSON | ENTITY | `[ENTITY_001]` |
| EMAIL | EMAIL | `[EMAIL_001]` |
| PHONE | PHONE | `[PHONE_002]` |
| DATE | DATE | `[DATE_001]` |
| ADDRESS | ADDRESS | `[ADDRESS_005]` |

***
[< Back to Documentation Hub](../../documentation_guide.md) | [< Back to Core Overview](./directory_map.md)
