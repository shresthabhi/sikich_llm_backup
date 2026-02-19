[< Back to Documentation Hub](../../documentation_guide.md) | [< Back to Frontend Overview](./directory_map.md)
***

# Frontend Deep Dive: `components`

This document provides a detailed breakdown of the `frontend/src/components` directory.

### Tree Diagram

```mermaid
graph TD
    subgraph src/components
        direction TB
        Chat["chat/"]
        Docs["documents/"]
        Files["files/"]
        Layout["layout/"]
        UI["ui/"]
    end

    subgraph "chat/"
        direction LR
        CP["ChatPage.tsx"]
        CI["ChatInput.tsx"]
        ML["MessageList.tsx"]
        MB["MessageBubble.tsx"]
        AG["AgentToggle.tsx"]
        SC["SourceCard.tsx"]
    end

    subgraph "files/"
        direction LR
        FP["FilesPage.tsx"]
        FT["FileTable.tsx"]
        UD["UploadDropzone.tsx\n(+ UploadProgressPanel\n   FileRow\n   StepPip)"]
        FB["FilterBar.tsx"]
        RP["ReprocessPanel.tsx"]
        IC["InsightsCard.tsx"]
    end

    subgraph "documents/"
        direction LR
        GF["GenerateForm.tsx"]
    end

    subgraph "ui/"
        direction LR
        B["Button.tsx"]
        M["Modal.tsx"]
        I["Input.tsx"]
        Bd["Badge.tsx"]
        Dd["Dropdown.tsx"]
    end

    style src/components fill:#d1e8ff,stroke:#333
```

### Architectural Role

The `components` directory is the **View Layer** of the application. It contains all reusable React components that make up the user interface. The directory is structured by feature or domain (chat, files, documents, layout, ui). Components are primarily presentational — they receive data and callbacks via props (usually from hooks) and are responsible for rendering the UI and attaching event handlers.

---

### Technical Breakdown

| Subfolder | Role |
| :--- | :--- |
| **`chat/`** | Contains all components related to the core chat experience. `ChatPage.tsx` assembles the parts and handles the Escape-key abort listener. `ChatInput.tsx` provides the text input and send button. `MessageList.tsx` renders the list of `MessageBubble.tsx` components. `AgentToggle.tsx` switches between simple RAG and agent mode. `SourceCard.tsx` renders source attribution cards. |
| **`documents/`** | Components for the document generation feature. `GenerateForm.tsx` is the form for selecting a template and entering variables. |
| **`files/`** | Components for the file management section. `FilesPage.tsx` is the top-level component. `FileTable.tsx` displays the list of uploaded documents with sorting and pagination. `UploadDropzone.tsx` handles file selection and now contains the full SSE upload progress UI (see below). `FilterBar.tsx` handles search/filter controls. `ReprocessPanel.tsx` allows admins to trigger reprocessing jobs. `InsightsCard.tsx` shows collection statistics. |
| **`layout/`** | High-level structural components shared across pages. Includes `Header.tsx` with navigation links. |
| **`ui/`** | Generic, "dumb" UI primitives: `Button.tsx`, `Modal.tsx`, `Input.tsx`, `Badge.tsx`, `Dropdown.tsx`. These have no business logic and are highly reusable throughout the entire application. |

---

## `UploadDropzone.tsx` — Updated with SSE Upload Progress (NEW)

This component was significantly updated in the 2026-02-18 session. It now uses `useUploadStream().start()` instead of the old `useUploadDocuments` mutation. It also contains three inline sub-components for the real-time upload progress UI.

### What Changed

- **Upload trigger**: Replaced `useUploadDocuments().mutateAsync()` with `useUploadStream().start(files, tags)`.
- **UI reset on submit**: File list and tag editor are cleared immediately on submit (before the stream starts), so the dropzone is clean while the progress panel shows.
- **Dropzone visibility**: The dropzone is hidden while streaming is active. A fallback micro-spinner is shown if streaming has started but the first `onStart` event has not yet fired.

### Inline Sub-Components

#### `UploadProgressPanel`

The top-level progress container, rendered while `uploadSession !== null`. Contains:
- **Overall progress bar**: Blue while running, green when done. Shows `X / Y` file counter.
- **`FileRow` per file**: One row per file in the session.
- **Green summary banner**: `"22 ready · 3 skipped · 1 failed"` when `session.done === true`.
- **"Close" button**: Calls `setUploadSession(null)` to dismiss the panel.

#### `FileRow`

Renders the status for a single file within `UploadProgressPanel`:

| `stage` | Status icon | Right-side display |
| :--- | :--- | :--- |
| `queued` | `○` (circle) | `"Queued"` |
| `active` | Spinning indicator | Step pills (see `StepPip`) |
| `done` | `✓` (check, green) | `"47 chunks"` (from `chunks` field) |
| `skipped` | `–` (dash) | `"Duplicate"` (from `reason` field) |
| `failed` | `✗` (cross, red) | Error preview (from `error` field) |

When `stage === "active"`, the active file expands to show step pills using `StepPip`. The last completed step's `output` string is shown as a small subtitle under the step pills.

#### `StepPip`

A single step indicator pill within the active `FileRow`:

| Step `state` | Icon | Label text |
| :--- | :--- | :--- |
| `pending` | `○` | Step label |
| `active` | Spinner | Step label `"..."` appended |
| `done` | `✓` | Step label |

Steps displayed (in order): Hash, Extract, Upload, Chunk, Summary, Entities, Graph.

---

## `ChatPage.tsx` — Escape Key Abort (NEW)

`ChatPage.tsx` was updated to add an Escape-key handler that aborts an in-flight stream:

```typescript
useEffect(() => {
    const handleKeyDown = (e: KeyboardEvent) => {
        if (e.key === "Escape" && isLoading) {
            abortStream();
        }
    };
    window.addEventListener("keydown", handleKeyDown);
    return () => window.removeEventListener("keydown", handleKeyDown);
}, [isLoading]);  // Re-registers when isLoading changes
```

Guard: `abortStream()` is only called when `isLoading === true`. This prevents spurious aborts when the chat is idle. The `NewChatButton` is unchanged — it calls `clearMessages()`, which now internally calls `abortStream()` first.

---

## Related Documentation

- [Frontend Directory Map](./directory_map.md)
- [Hooks Deep Dive](./deep_dive_hooks.md) — `useUploadStream` and `useAsk` that power these components
- [Stores Deep Dive](./deep_dive_stores.md) — `uploadSession` and `abortController` state consumed by these components
- [Types Deep Dive](./deep_dive_types.md) — `UploadSessionState`, `UploadFileState`, `UploadStep` TypeScript types
- [File Upload Flow](../../use-cases/file_upload_flow.md)

***
[< Back to Documentation Hub](../../documentation_guide.md) | [< Back to Frontend Overview](./directory_map.md)
