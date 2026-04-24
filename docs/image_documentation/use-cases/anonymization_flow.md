[< Back to Documentation Hub](../../documentation_guide.md) | [< Back to Use Cases Overview](./directory_map.md)
***

# Use Case: Human-in-the-Loop Anonymization

This flow details the end-to-end process of discovering sensitive entities, manual review by a user, and the final application of opaque placeholders to create an anonymized document.

## Sequence Diagram

```mermaid
sequenceDiagram
    participant User
    participant Frontend as AnonymizationPage
    participant API as Anonymization API
    participant NLS as NameListService
    participant AS as AnonymizationServiceV2
    participant RS as ReprocessingService

    User->>Frontend: Clicks "Scan Files for Entities"
    Frontend->>API: POST /anonymization/extract (file_hashes)
    API->>NLS: extract_candidates_from_files(file_hashes)
    NLS->>AS: discover_entities(text)
    AS-->>NLS: [Entity{text: "Acme Corp", label: "ORG"}]
    NLS->>NLS: Add "Acme Corp" to Pending List (Table Storage)
    NLS-->>API: Extraction Complete
    API-->>Frontend: 200 OK
    
    User->>Frontend: Reviews Pending List
    User->>Frontend: Clicks "Approve" for "Acme Corp"
    Frontend->>API: POST /anonymization/approve ["Acme Corp"]
    API->>NLS: approve_redact_names(["Acme Corp"])
    NLS-->>Frontend: 200 OK

    User->>Frontend: Clicks "Anonymize Selected Files"
    Frontend->>API: POST /reprocess (anonymization)
    API->>RS: submit_reprocessing_job(anonymization)
    RS->>RS: _run_anonymization_reprocessing_v2()
    RS->>NLS: get_approved_names()
    NLS-->>RS: ["Acme Corp"]
    RS->>AS: redact_documents(approved_list)
    AS-->>RS: Anonymized Text: "[ENTITY_001]"
    RS->>RS: Upload {hash}_anon_ blob
    RS->>RS: Index chunks with is_anonymized: true
    RS-->>Frontend: 200 OK {job_id}
```

## Step Details

### 1. Candidate Discovery (Discovery Mode)
The system scans documents for PII (emails, phone numbers) and business entities (organizations, people). This uses a combination of NER, Regex, and LLM-driven discovery. These candidates are saved to the `redactnames` table with `status: pending`.

### 2. Manual Review & Blacklisting
Users review the candidates in the UI. They can:
- **Approve**: Move the name to the redaction list.
- **Ignore (DNR)**: Move the name to the `donotredactnames` table. This is critical for preventing common industry terms from being flagged as sensitive.
- **Delete**: Simply remove the candidate if it's a false positive.

### 3. Redaction (Anonymization Mode)
Once a list of approved names exists, the user can trigger the actual redaction. This is a background job that:
- Downloads the original document.
- Replaces every instance of an approved name with a unique, consistent placeholder (e.g., `[ENTITY_001]`).
- Creates a separate "Anonymized" version of the document in search and storage.

### 4. Anonymized Retrieval
Once a file has an anonymized version, users can toggle "Anonymized Mode" in the chat interface. The `AdvancedRetriever` will then use the `is_anonymized eq 'true'` OData filter to ensure only redacted content is visible.

***
[< Back to Documentation Hub](../../documentation_guide.md) | [< Back to Use Cases Overview](./directory_map.md)
