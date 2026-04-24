[< Back to Documentation Hub](../../documentation_guide.md) | [< Back to Frontend Overview](./directory_map.md)
***

# Frontend Layer: Anonymization UI Deep Dive

This document details the user interface for the V2 anonymization system, which provides a dedicated management page for approving entity candidates and blacklisting terms.

## UI Architecture Overview

The anonymization interface is built around three core lists: **Pending**, **Approved**, and **Do Not Redact (DNR)**.

```mermaid
graph TD
    Page[AnonymizationPage] --> Extractor[CandidateExtractor]
    Page --> Pending[PendingApprovalList]
    Page --> Approved[ApprovedNamesList]
    Page --> DNR[DoNotRedactList]
    Page --> Cleanup[CleanupPanel]

    subgraph "Data Actions"
        Extractor -->|extractCandidates| API[api/anonymization]
        Pending -->|approve| API
        Pending -->|dnr| API
        Pending -->|delete| API
        Approved -->|remove| API
        DNR -->|remove| API
        Cleanup -->|cleanup| API
    end
```

## Key Components

### AnonymizationPage

The main entry point (`frontend/src/components/anonymization/AnonymizationPage.tsx`). It coordinates the overall view and provides bulk selection state for the sub-lists.

### PendingApprovalList

This is the primary workspace for users. It displays entity candidates found during document ingestion or manual extraction.
- **Bulk Actions**: Users can select multiple candidates to approve them all at once or move them to the DNR list.
- **Label Editing**: Users can change the entity label (e.g., from ORG to PERSON) if the automated detection was incorrect.

### CandidateExtractor

A specialized tool that allows users to manually trigger entity discovery on a specific set of files. It includes a progress indicator that shows how many candidates are being found in real-time.

### CleanupPanel

A high-privilege utility that allows admins to completely "reset" the anonymization state, deleting all anonymized chunks and clearing the approved/DNR lists.

## State Management & API

The UI uses TanStack Query (via `useAnonymization` hooks) to synchronize with the backend `NameListService`.

| Method | API Endpoint | Description |
| :--- | :--- | :--- |
| `listPending()` | `GET /anonymization/names?status=pending` | Fetches candidates for the Pending list. |
| `approveNames()` | `POST /anonymization/approve` | Moves selected names from pending to approved. |
| `moveToDnr()` | `POST /anonymization/bulk-dnr` | Blacklists selected names (and removes them from the redact list). |
| `deleteNames()` | `POST /anonymization/bulk-delete` | Completely removes selected candidates from the database. |

## Data Table Logic

The lists use a shared `DataTable` component that provides:
- **Filtering**: Search for specific names or source file hashes.
- **Sorting**: Order by confidence score, source type, or timestamp.
- **Pagination**: Handle hundreds of candidates across multiple pages.

***
[< Back to Documentation Hub](../../documentation_guide.md) | [< Back to Frontend Overview](./directory_map.md)
