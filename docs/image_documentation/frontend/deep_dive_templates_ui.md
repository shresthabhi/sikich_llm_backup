[< Back to Documentation Hub](../../documentation_guide.md) | [< Back to Frontend Overview](./directory_map.md)
***

# Frontend Layer: Templates UI Deep Dive

This document details the user interface for managing document templates, including the library view, interactive preview, and variable generation page.

## UI Architecture Overview

The templates system provides a structured workflow for uploading a DOCX template and then populating it with values via an AI-assisted chat interface.

```mermaid
graph TD
    Page[TemplatesPage] --> Library[TemplateLibrary]
    Page --> Upload[TemplateUploadModal]
    
    Library --> Card[TemplateCard]
    Card -->|select| Preview[TemplatePreview]
    
    Preview -->|generate| Gen[TemplateGeneratePage]
    Gen --> Chat[AssistantChat]
    Gen --> Sidebar[VariableStatusPanel]
```

## Key Components

### TemplatesPage

The entry point for template management (`frontend/src/components/templates/TemplatesPage.tsx`). It lists all available templates and provides the "Upload New" button.

### TemplatePreview

Located in `frontend/src/components/templates/TemplatePreview.tsx`.
- **Interactive HTML**: Displays the template content with all `{{...}}` placeholders highlighted as clickable buttons.
- **Sidebar Integration**: Clicking a placeholder in the document scrolls the variable list to the corresponding entry.

### TemplateGeneratePage

The main workspace for document creation.
- **VariableStatusPanel**: A sidebar that lists every variable required by the template, categorized by type (string, date, table, conditional). It provides a real-time "progress count" of filled vs. empty fields.
- **AI Assistant**: A chat interface where users can ask the system to "fill in the blanks" by searching the existing document corpus.

## Data Schema & Types

The frontend mirrors the backend `AnalysisResult` for each template.

| Type | UI Representation |
| :--- | :--- |
| `conditional` | A toggle switch or "Include/Exclude" dropdown. |
| `table` | An editable data grid where rows can be added or removed. |
| `date` | A standard date picker component. |
| `choice` | A select/dropdown component populated with `options` from the schema. |

## Implementation Details

- **Variable Syncing**: The `useTemplates` hook synchronizes the state between the chat (where values are extracted) and the manual entry fields in the `VariableStatusPanel`.
- **Validation**: The "Generate" button remains disabled until all variables marked as `required: true` in the schema have been provided.
- **Preview Generation**: The HTML preview uses a custom CSS-in-JS style that mimics the look of a printed Word document (including page margins and text boxes).

***
[< Back to Documentation Hub](../../documentation_guide.md) | [< Back to Frontend Overview](./directory_map.md)
