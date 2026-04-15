[< Back to Documentation Hub](../../documentation_guide.md) | [< Back to Core Overview](./directory_map.md)
***

# Core Layer: Template Service Deep Dive

This document details the template management system, which handles the upload, automated analysis, and generation of documents (SOWs, reports) based on Word (`.docx`) and Excel (`.xlsx`) templates.

## Architecture Overview

The system uses an LLM-powered analyzer to automatically detect variables, conditionals, and tables within templates.

```mermaid
classDiagram
    class TemplateService {
        +template_repo TemplateRepository
        +analyzer TemplateAnalyzer
        +blob_repo AzureBlobRepository
        +llm AzureChatOpenAI
        +upload_template(file_bytes, filename, name) Dict
        +get_template_preview(template_id) Dict
        +generate_document(template_id, values) Dict
    }

    class TemplateAnalyzer {
        +llm AzureChatOpenAI
        +analyze_bytes(file_bytes) AnalysisResult
        -_scan_document(doc) List~RawPlaceholder~
        -_interpret_with_llm(raw_placeholders) Tuple
    }

    class TemplateRepository {
        +table_client TableClient
        +save(template_id, data) void
        +get(template_id) Optional~Dict~
        +list_all(status) List~Dict~
    }

    class RawPlaceholder {
        +raw_text str
        +location_type str
        +is_multiline bool
        +nested_placeholders List~str~
    }

    class DetectedVariable {
        +variable_id str
        +type str
        +prompt str
        +raw_placeholders List~str~
    }

    TemplateService --> TemplateAnalyzer : uses
    TemplateService --> TemplateRepository : uses
    TemplateAnalyzer ..> RawPlaceholder : detects
    TemplateAnalyzer ..> DetectedVariable : interprets
```

## Key Components

### TemplateAnalyzer

Located in `core/document_generation/template_analyzer.py`. It performs a two-stage analysis:

1.  **Brace-Counting Scanner**: Scans the DOCX XML structure (paragraphs, tables, textboxes, headers, footers) for `{{...}}` blocks. It uses a custom brace-counting algorithm to correctly handle nested placeholders (e.g., `{{Optional Section {{nested_var}} }}`).
2.  **LLM Interpretation**: Sends the detected raw placeholder strings and their surrounding context to a "smart" LLM. The LLM classifies them into types (`string`, `date`, `currency`, `conditional`, `table`) and generates human-friendly display names and prompts.

### TemplateService

Located in `core/services/template_service.py`. It orchestrates the end-to-end workflow.

| Method | Description |
| :--- | :--- |
| `upload_template()` | Triggers analysis, uploads the original file to Blob Storage, and saves the variable schema to Table Storage. |
| `get_template_preview()` | Generates a specialized HTML version of the DOCX. It wraps detected placeholders in `<span>` tags with metadata, allowing the frontend to provide an interactive "click-to-fill" experience. |
| `generate_document()` | Downloads the template, performs text replacement for simple variables, and handles complex logic for `conditional` blocks and `table` generation. |

### TemplateRepository

Located in `core/repositories/template_repository.py`. It manages template metadata in Azure Table Storage.

- **PartitionKey**: `"template"`
- **RowKey**: `template_id` (UUID)
- **Stored Fields**: Includes `variables_schema` (JSON) and `placeholder_map` (mapping variable IDs to multiple raw occurrences in the doc).

## Variable Types & Handling

| Type | Replacement Logic |
| :--- | :--- |
| `string`, `date`, `number` | Simple text replacement of `{{raw_text}}` with the user-provided value. |
| `conditional` | If the value is "Exclude" or empty, the entire block (including all paragraphs between the opening and closing braces) is removed. If "Include", the braces are stripped but the content remains. |
| `table` | Specialized logic that can either populate an existing Word table or create a new one based on a JSON array of rows. |

## Sequence: Template Upload

```mermaid
sequenceDiagram
    participant User
    participant API as Templates Router
    participant TS as Template Service
    participant TA as Template Analyzer
    participant LLM as Azure OpenAI
    participant TR as Template Repository

    User->>API: POST /templates (file + name)
    API->>TS: upload_template(bytes, name)
    TS->>TA: analyze_bytes(bytes)
    TA->>TA: scan XML for {{...}}
    TA->>LLM: interpret raw placeholders
    LLM-->>TA: JSON variable schema
    TA-->>TS: AnalysisResult
    TS->>TR: save(metadata + schema)
    TS-->>API: {template_id, variables}
    API-->>User: 201 Created
```

***
[< Back to Documentation Hub](../../documentation_guide.md) | [< Back to Core Overview](./directory_map.md)
