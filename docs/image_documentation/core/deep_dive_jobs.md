[< Back to Documentation Hub](../../documentation_guide.md) | [< Back to Core Overview](./directory_map.md)
***

# Core Layer: Background Jobs Deep Dive

This document details the persistent background job tracking system, which allows the application to perform long-running operations (like bulk anonymization or large uploads) asynchronously while providing real-time progress updates to the frontend.

## Architecture Overview

The system uses Azure Table Storage as a persistent task registry, enabling state recovery and multi-session polling.

```mermaid
classDiagram
    class JobHistoryService {
        +table_client TableClient
        +create_job(job_type, description, total_items) str
        +update_progress(job_type, job_id, ...) void
        +complete_job(job_type, job_id, result_summary) void
        +fail_job(job_type, job_id, error_message) void
        +list_jobs(job_type, status) List~Dict~
        +get_job(job_type, job_id) Optional~Dict~
    }

    note for JobHistoryService "PartitionKey = job_type\nRowKey = job_id (UUID)"
```

## Key Components

### JobHistoryService

Located in `core/services/job_history_service.py`. It provides a simple API for lifecycle management of a background task.

| Method | Description |
| :--- | :--- |
| `create_job()` | Generates a new 8-character UUID `job_id` and sets status to `running`. |
| `update_progress()` | Updates counters (processed, failed, skipped) and the `current_item` label (e.g., filename). |
| `complete_job()` | Sets status to `completed` and stores a JSON `result_summary` (e.g., stats, list of successes). |
| `fail_job()` | Sets status to `failed` and stores an `error_message`. |

## Job Lifecycle Flow

```mermaid
flowchart TD
    Start([Trigger Bulk Operation]) --> Create[Create Job Entry\nStatus: running]
    Create --> Loop{Items Remaining?}
    
    Loop -->|"Yes"| Process[Process Next Item]
    Process --> Update[Update Progress\nitems_processed++]
    Update --> Loop
    
    Loop -->|"No"| Complete[Complete Job\nStatus: completed]
    
    Process --"Error"--> Fail{Fatal?}
    Fail -->|"Yes"| MarkFailed[Fail Job\nStatus: failed]
    Fail -->|"No"| Skip[Update Progress\nitems_failed++]
    Skip --> Loop
```

## Job Schema (Azure Table)

| Field | Type | Description |
| :--- | :--- | :--- |
| **PartitionKey** | String | The category of job (e.g., `extraction`, `anonymization`, `upload`). |
| **RowKey** | String | The unique 8-character ID of the job. |
| **status** | String | `running`, `completed`, `failed`, or `cancelled`. |
| **progress_current** | Int | The current index or number of items processed. |
| **progress_total** | Int | The total number of items to process. |
| **current_item** | String | A descriptive label of the current item being handled (e.g. "SOW_2024.pdf"). |
| **result_summary** | String | JSON-encoded object containing final stats and output details. |

## Implementation Details

- **Concurrency**: The service is designed for a single-writer pattern per `job_id`. Multiple workers can create different jobs, but a specific `job_id` should only be updated by the process that started it.
- **Polling vs. Webhooks**: The system currently uses a polling strategy. The frontend requests job status every 1-3 seconds via the `/jobs/{type}/{id}` endpoint.
- **Persistence**: Unlike in-memory task queues, using Table Storage ensures that if the API server restarts, the "running" state of the job is preserved (though the worker process itself may need to be resumed or restarted).

***
[< Back to Documentation Hub](../../documentation_guide.md) | [< Back to Core Overview](./directory_map.md)
