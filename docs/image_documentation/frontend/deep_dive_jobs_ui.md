[< Back to Documentation Hub](../../documentation_guide.md) | [< Back to Frontend Overview](./directory_map.md)
***

# Frontend Layer: Background Jobs UI Deep Dive

This document details the user interface for tracking asynchronous background operations, including the global status indicator and task-specific progress modals.

## UI Architecture Overview

The system provides a non-intrusive global indicator and detailed polling logic to track long-running tasks.

```mermaid
graph TD
    Header[Header] --> JobsInd[JobsIndicator]
    JobsInd -->|polls every 2s| API[api/jobs]
    JobsInd -->|on click| Modal[JobsHistoryModal]
    
    API -->|list running| Store[fileStore / chatStore]
    Store -->|renders| Toast[JobStatusToast]
```

## Key Components

### JobsIndicator

Located in `frontend/src/components/layout/JobsIndicator.tsx`. This component resides in the application header.
- **Badge**: Displays the count of currently running tasks (e.g. `2`).
- **Dropdown**: Provides a quick view of active tasks with their individual progress percentages.
- **Spinner**: Animates only when at least one job is in the `running` status.

### JobStatusToast

The application uses a `ToastProvider` to notify users when a background task completes or fails, even if they aren't currently viewing the jobs list.
- **Success**: Displays a green toast with a "View Results" link.
- **Failure**: Displays a red toast with the error message returned by the `JobHistoryService`.

## Polling Logic

The `useJobs` hook manages the interval-based polling.

```mermaid
sequenceDiagram
    participant UI as JobsIndicator
    participant Hook as useJobs
    participant API as api/jobs
    participant DB as Azure Table Storage

    UI->>Hook: Mounts
    loop every 2000ms
        Hook->>API: GET /jobs/running
        API->>DB: Query PartitionKey/Status
        DB-->>API: [Job1, Job2]
        API-->>Hook: [Job1, Job2]
        Hook->>UI: Update Badge & List
    end
```

## Implementation Details

- **Conditional Polling**: To save bandwidth and server resources, the polling interval is increased (e.g. to 10 seconds) when no jobs are running, and decreased to 2 seconds as soon as a new job is initiated.
- **Local State Synchronization**: When a job completes, the UI automatically invalidates related data queries (e.g. refreshing the file list if a bulk delete job finished) using TanStack Query's `invalidateQueries`.
- **Error Recovery**: If a polling request fails, the hook implements an exponential backoff before retrying to prevent overwhelming a potentially struggling backend.

***
[< Back to Documentation Hub](../../documentation_guide.md) | [< Back to Frontend Overview](./directory_map.md)
