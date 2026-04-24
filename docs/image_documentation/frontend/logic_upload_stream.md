[< Back to Documentation Hub](../../documentation_guide.md) | [< Back to Frontend Overview](./directory_map.md)
***

# Frontend Layer: Upload Stream Logic Flow

This document details the Server-Sent Events (SSE) based upload pipeline, which provides real-time, step-by-step progress updates for multi-file document ingestion.

## Upload State Machine

The upload process is managed by the `useUploadStream` hook and the global `fileStore`.

```mermaid
stateDiagram-v2
    [*] --> Idle
    Idle --> Uploading: user selects files
    
    state Uploading {
        direction TB
        Init[Initialize Session\nSet total count] --> FileStart[File 1 Start]
        FileStart --> StepStart[Step: extract_text]
        StepStart --> StepDone[Step: extract_text done]
        StepDone --> FileDone[File 1 Complete]
        FileDone --> FileStart: next file
        FileDone --> Summary: all files done
    }
    
    Uploading --> Done: [DONE] received
    Uploading --> Error: fetch fails
    Done --> Idle: timeout (4s)
```

## Component Architecture

```mermaid
graph TD
    UI[Upload Component] -->|calls start| Hook[useUploadStream]
    Hook -->|calls| API[uploadDocumentsStream]
    API -->|SSE Event| Hook
    Hook -->|updates| Store[fileStore]
    Store -->|renders| Progress[UploadProgressModal]
```

## Key Events in the SSE Stream

The `uploadDocumentsStream` function in `frontend/src/api/documents.ts` parses the following data events from the server:

| Event Type | Handler Method | UI Impact |
| :--- | :--- | :--- |
| `start` | `onStart` | Resets the upload session and pre-populates the file list as `queued`. |
| `file_start` | `onFileStart` | Marks a specific file as `active`. |
| `step_start` | `onStepStart` | Adds a new entry to the file's `steps` array (e.g., "Chunking", "Summarization"). |
| `step_done` | `onStepDone` | Marks the step as `done` and captures any output/stats. |
| `file_done` | `onFileDone` | Sets the file's final status (`succeeded`, `failed`, or `skipped`). |
| `summary` | `onSummary` | Finalizes the session, invalidates document queries, and marks the session as `done`. |

## Implementation Details

- **Chunked Decoding**: The stream reader uses `TextDecoder` and a buffer to handle partial lines, ensuring that `data: ` chunks spanning multiple network packets are correctly reconstructed before JSON parsing.
- **Global Store**: The `fileStore` (Zustand) is used so that the upload progress remains visible even if the user navigates away from the upload page.
- **Auto-Cleanup**: On a successful summary, the progress indicator remains visible for 4 seconds before automatically resetting to `idle`.

***
[< Back to Documentation Hub](../../documentation_guide.md) | [< Back to Frontend Overview](./directory_map.md)
