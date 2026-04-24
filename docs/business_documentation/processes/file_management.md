# File Management

## TL;DR
The Sikich Assistant provides a comprehensive set of tools for managing your documents, allowing you to easily list, browse, search, tag, and delete files. This includes both individual and bulk operations, ensuring that your document library remains organized, discoverable, and free from unnecessary data.

## Business Value at a Glance
- **A clean library means better answers.** Removing outdated or duplicate files keeps the system focused on what matters now.
- **Find any document fast.** Filter by client, project, type, or date — no more clicking through nested folders.
- **Bulk actions save hours.** Tag, delete, or organize hundreds of files in one click instead of one by one.
- **Tags reflect how the firm thinks.** Group documents by client, engagement, status — whatever makes sense for your work.
- **Lifecycle control.** Easy to archive what is old, keep what is current — supports retention and compliance policies.

## Why This Matters
Effective file management is crucial for maintaining an organized, efficient, and clean document repository. It allows users to quickly locate specific information, group related documents, and remove obsolete data. Proper management prevents digital clutter, improves search accuracy, and ensures compliance by providing clear control over the lifecycle of each document.

## What Can Go Wrong
-   **Accidental Deletion:** Users might accidentally delete important documents, leading to data loss if not properly backed up or recoverable.
-   **Mis-tagging/Mis-categorization:** Incorrect tagging or categorization can make documents hard to find or associate them with the wrong context.
-   **Poor Search Results:** If documents are not properly indexed or have incorrect metadata, search queries might not return relevant results.
-   **Permission Issues:** Users might encounter errors if they try to access, modify, or delete files without the appropriate permissions.
-   **Bulk Operation Errors:** Errors during bulk deletion or tagging can affect a large number of documents simultaneously, potentially causing widespread data issues.
-   **Data Retention Policy Violations:** Ineffective deletion policies might lead to retention of data beyond its legal or business requirement, or premature deletion.

## Listing, Browsing, Searching, Tagging, Deleting

The Sikich Assistant offers several key functionalities for managing your files:

1.  **Listing and Browsing:**
    *   **How it works:** Provides a clear interface (e.g., a dashboard or file explorer view) where all uploaded documents are listed. Users can browse through their document library, often organized by folders, categories, or recent activity.
    *   **Purpose:** To give users an overview of their documents and enable intuitive navigation.

2.  **Searching:**
    *   **How it works:** A powerful search bar allows users to find documents based on keywords, phrases, or specific metadata. This search capability leverages the AI enrichment process, meaning it can find information even within the content of documents.
    *   **Purpose:** To quickly locate specific documents or information buried within a large dataset, acting as the primary method for information retrieval.
    *(See: [Advanced Search](../processes/advanced_search.md) for more details)*

3.  **Tagging:**
    *   **How it works:** Users can assign custom tags or categories to documents. These tags can be simple keywords (e.g., "Contract," "Invoice," "Project X") or more structured metadata.
    *   **Purpose:** To organize documents, enable filtering, and group related files that might not share a common folder structure. Tags significantly improve discoverability and classification.

4.  **Deleting (Single + Bulk):**
    *   **How it works:** Users can select individual documents or multiple documents at once (bulk deletion) to remove them from the system.
    *   **Purpose:** To maintain data hygiene, remove obsolete or irrelevant information, and comply with data retention policies. Confirmation steps are typically in place to prevent accidental deletions.

## What gets cleaned up on delete

When a document is deleted from the Sikich Assistant, the system ensures a comprehensive cleanup to remove all associated data and free up resources. This typically includes:

-   **Original Document File:** The primary document file (e.g., PDF, DOCX) stored in cloud storage is permanently removed.
-   **Extracted Text and Chunks:** All text content, including OCR results and the smaller "chunks" created during processing, are deleted.
-   **Metadata:** All associated metadata (e.g., upload date, tags, extracted entities, summaries) is purged from the system's database.
-   **Search Index Entries:** The document's entries are removed from the search engine's index, ensuring it no longer appears in search results.
-   **Knowledge Graph Connections:** Any relationships or nodes created in the knowledge graph that were solely dependent on the deleted document are removed or updated.
-   **Cached Data:** Any temporary or cached versions of the document's content are cleared.

This thorough cleanup ensures that once a document is deleted, it is completely removed from the system and all its associated data trails, maintaining data privacy and system efficiency.