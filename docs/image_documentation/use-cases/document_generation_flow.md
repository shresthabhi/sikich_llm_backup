[< Back to Documentation Hub](../../documentation_guide.md) | [< Back to Use Cases Overview](./directory_map.md)
***

# Use Case: AI-Assisted Document Generation

This flow details the end-to-end process of selecting a template and using the RAG assistant to fill in the required variables based on existing documents.

## Sequence Diagram

```mermaid
sequenceDiagram
    participant User
    participant Frontend as TemplateGeneratePage
    participant Chat as RAG Agent
    participant API as Templates API
    participant DS as DocumentService
    participant DG as DocumentGenerator

    User->>Frontend: Selects "SOW Template"
    Frontend->>API: GET /templates/{id}
    API-->>Frontend: Returns Variable Schema
    Frontend->>User: Renders sidebar with empty fields

    User->>Chat: "Extract project details for Client X from SOW 2023"
    Chat->>Chat: Retrieve relevant chunks
    Chat->>Chat: Extracts values (dates, pricing, scope)
    Chat-->>User: "I've extracted the following values..."
    Chat->>Frontend: Updates local variable state (via Zustand)
    Frontend->>User: Displays extracted values in sidebar

    User->>Frontend: Clicks "Generate Document"
    Frontend->>API: POST /templates/{id}/generate (values)
    API->>DS: generate_docx(values)
    DS->>DG: populate_placeholders(docx, values)
    DG->>DG: Replace simple strings
    DG->>DG: Process conditional sections
    DG->>DG: Build dynamic tables
    DG-->>DS: Returns modified .docx bytes
    DS-->>API: returns blob_url
    API-->>Frontend: 200 OK {download_url}
    Frontend->>User: Triggers file download
```

## Step Details

### 1. Template Schema Loading
The frontend loads the structured schema (variable IDs, types, prompts) discovered during the template's initial upload. This schema drives the sidebar UI.

### 2. AI-Assisted Extraction
The user interacts with the chat assistant. The assistant is specially prompted to output a JSON block of variable values when it detects a document generation context. These values are automatically mapped to the template fields.

### 3. Server-Side Generation
The `DocumentGenerator` in the backend uses the `python-docx` library to manipulate the OpenXML structure of the Word file.
- **Conditional Logic**: For blocks like `{{optional_section ...}}`, the generator identifies the paragraph range and deletes it if the user chose "Exclude".
- **Table Population**: For placeholders like `{{pricing_table}}`, the generator creates new rows and cells, matching the styling of the template's header row.

### 4. Result Delivery
The finalized document is uploaded to a temporary "output" container in Azure Blob Storage, and a pre-signed SAS URL is returned to the user for direct download.

***
[< Back to Documentation Hub](../../documentation_guide.md) | [< Back to Use Cases Overview](./directory_map.md)
