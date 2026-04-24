# Deduplication

## TL;DR
Deduplication in the Sikich Assistant is the process of identifying and managing duplicate documents during upload. By creating a unique "fingerprint" for each file, the system prevents redundant storage, ensures data consistency, and allows users to choose how to handle new documents that match existing ones (skip, replace, or keep both).

## Why This Matters
Deduplication is vital for maintaining a clean, efficient, and reliable document repository. Without it, your system would quickly fill up with multiple copies of the same file, leading to:
-   **Wasted Storage:** Unnecessary costs for storing redundant data.
-   **Conflicting Information:** Users might encounter different versions of the same document, leading to confusion and unreliable answers from the AI.
-   **Reduced Search Accuracy:** Duplicate documents can skew search results, making it harder to find the most authoritative version.
-   **Slower Processing:** The system would spend valuable resources processing and enriching identical content multiple times.
By proactively identifying and managing duplicates, the Sikich Assistant ensures data integrity and optimizes system performance.

## What Can Go Wrong
-   **False Positives:** The system might incorrectly identify two different documents as duplicates (ee.g., if two documents have identical text but different formatting or metadata that needs preserving), leading to unintended overwrites or deletions.
-   **False Negatives:** The system might fail to recognize identical documents (e.g., if a slight, non-material change is made to a file, changing its fingerprint), leading to undetected duplicates.
-   **Version Control Confusion:** If users always "keep both" duplicates without a clear versioning strategy, it can still lead to confusion about which document is the most current or authoritative.
-   **Performance Overhead:** Generating fingerprints for very large files or an extremely high volume of incoming documents can temporarily consume significant processing power.
-   **User Misunderstanding:** Users might not fully understand the implications of choosing "skip," "replace," or "keep both," leading to unintended data loss or retention.

## Unique fingerprint per file, duplicate detection, business value

### Unique Fingerprint per File
-   **How it works:** When a document is uploaded, the Sikich Assistant doesn't just look at the file name or size. Instead, it generates a unique digital signature, often called a "fingerprint" or "hash," based on the actual content of the file. This fingerprint is a short string of characters that acts like a unique ID for that specific document content. Even a tiny change in the document content would result in a completely different fingerprint.
-   **Purpose:** To provide a highly reliable way to identify identical files, regardless of their name, location, or metadata.

### Duplicate Detection
-   **How it works:** Before a new document is fully processed, its generated fingerprint is compared against the fingerprints of all documents already stored in the system. If a match is found, the system immediately recognizes it as a potential duplicate.
-   **Purpose:** To flag redundant uploads early in the process, preventing unnecessary work and storage.

### Business Value
The business value of robust deduplication is significant:
-   **Cost Savings:** Reduces storage costs by preventing redundant copies of the same document.
-   **Improved Data Quality:** Ensures that only unique and authoritative versions of documents are present, leading to more reliable AI answers and search results.
-   **Enhanced User Experience:** Eliminates confusion caused by multiple versions of the same file appearing in search results or document lists.
-   **Increased Efficiency:** Reduces processing overhead since the system doesn't need to re-process and re-enrich identical content.
-   **Compliance:** Helps maintain data governance and compliance by managing data duplication effectively.

## Duplicate handling (skip, replace, keep both)

When the Sikich Assistant detects that an uploaded document is a duplicate of an existing file, it presents the user with clear options to decide how to proceed:

1.  **Skip Upload:**
    *   **Action:** The new document is not uploaded or processed further. The existing document remains untouched in the system.
    *   **When to use:** Ideal when you are certain the existing document is the correct version and the new upload is truly redundant. It prevents clutter and saves processing resources.

2.  **Replace Existing:**
    *   **Action:** The new document replaces the existing one. The old document is archived or permanently deleted, and the new document (with its content and potentially updated metadata) takes its place.
    *   **When to use:** Suitable when the new upload is an updated version or a correction of an existing document. This ensures that the system always holds the most current information. The AI-generated insights and search index for the old document will be updated based on the new content.

3.  **Keep Both:**
    *   **Action:** Both the newly uploaded document and the existing document are retained in the system. They are typically treated as separate, distinct files, though the system might tag them as "duplicate" or "versioned" for clarity.
    *   **When to use:** Useful when you need to maintain different versions of a document or if the "duplicate" is actually a slightly modified file that needs to be preserved (e.g., a draft vs. a final version, or two versions with different client-specific annotations).

By offering these choices, deduplication gives users control over their document library, allowing them to manage their information according to their specific needs and workflows.
*(See: [Document Upload](../processes/document_upload.md) for context on where this occurs in the upload process)*