# Anonymization Pipeline: Behind the Scenes

When you anonymize documents, the system runs a coordinated set of operations that transforms your library into a **second, parallel knowledge base** with sensitive identifiers replaced by stable placeholders. This guide explains every stage in non-technical terms.

For the user-facing workflow, see [Anonymization](../processes/anonymization.md). For the env-var settings, see [Anonymization Configuration](../configuration_and_settings/anonymization_configuration.md).

---

## The Big Picture: Two Libraries, One System

```mermaid
flowchart LR
    A["📄 Original document"] --> B["📚 Original library<br/>(Full Access mode)"]
    A --> C["🔒 Anonymization pipeline"]
    C --> D["📚 Anonymized library<br/>(Anonymized mode)"]

    style A fill:#e1f5ff
    style B fill:#c8e6c9
    style D fill:#fff9c4
```

**Business value of running both side-by-side:**

- Internal teams keep full access to client-specific knowledge for delivery work
- The same source documents power external-safe content (case studies, sales decks, training)
- One ingestion event produces both views — no duplicate data entry
- Original documents are never destroyed; cleanup is reversible up until the point you delete the originals

---

## The Complete Anonymization Journey

```mermaid
sequenceDiagram
    actor User
    participant System
    participant SpaCy
    participant LLM as Smart LLM (optional)
    participant NameLists as Name Tables
    participant SearchIndex
    participant BlobStorage

    User->>System: 1. Upload sample documents
    System->>System: Standard ingestion (chunk, embed, index)

    User->>System: 2. Click "Extract Names" on selected files
    activate System
    loop For each selected file
        System->>SpaCy: Extract entities from text
        SpaCy-->>System: Candidates (PERSON, ORG, GPE, ...)
        opt LLM extraction enabled
            System->>LLM: Find names SpaCy missed
            LLM-->>System: Additional candidates
        end
        System->>NameLists: Save to Pending Approval table
    end
    deactivate System
    System-->>User: Show pending candidates grouped by type

    User->>System: 3. Approve / DNR / delete each candidate
    System->>NameLists: Update Approved / DNR lists

    User->>System: 4. Click "Run Anonymization"
    activate System
    loop For each file
        System->>SearchIndex: Pull original chunks
        loop For each detected name in chunk
            alt Name is in DNR list
                System->>System: Preserve unchanged
            else Name is in Approved list
                System->>NameLists: Look up or create [ENTITY_xxx] placeholder
                System->>System: Replace name with placeholder
            else Name is unreviewed
                System->>System: Skip (no redaction without approval)
            end
        end
        System->>BlobStorage: Save anonymized text blob
        System->>SearchIndex: Index anonymized chunks (parallel index)
        System->>NameLists: Save mapping [ENTITY_xxx] → original name
    end
    deactivate System
    System-->>User: Done — anonymized library ready
```

---

## Stage 1: Candidate Extraction

**What happens:** The system reads each document and proposes a list of names that *might* need redacting. Nothing is redacted yet.

| Detector | What it finds | Speed | Cost |
|---|---|---|---|
| **SpaCy NER** (built-in, always on) | People, organizations, locations, money, dates, percentages | Fast (CPU-only) | Free |
| **LLM extraction** (optional) | Context-dependent names SpaCy misses (titles, unusual formats) | Slower (API call per chunk) | Tokens per document |

```mermaid
flowchart LR
    A["📄 Document text"] --> B["✂️ Split into chunks"]
    B --> C["🔍 SpaCy NER pass"]
    C --> D{"LLM extraction<br/>enabled?"}
    D -->|"Yes"| E["🤖 LLM scan"]
    D -->|"No"| F["📋 Candidate list"]
    E --> F
    F --> G["💾 Save to Pending<br/>Approval table"]

    style A fill:#e1f5ff
    style F fill:#fff9c4
    style G fill:#c8e6c9
```

**Why two detectors?**

- **SpaCy alone** — Fast and free, but misses ~10–20% of names in domain-specific text (legal titles, hyphenated names, foreign formats)
- **SpaCy + LLM** — Catches more, costs more. Recommended once a quarter on a sample to find missed names from the SpaCy-only runs

**Business value of the candidate-first model:**
- Surfaces names in bulk so reviewers can decide policy in minutes instead of one-at-a-time during anonymization
- Lets you sanity-check the detector's quality before any data is altered
- Builds an institutional memory of "what counts as a name" across the firm

---

## Stage 2: Human Review and Categorization

**What happens:** Candidate names sit in the **Pending Approval** table until a human decides what to do with each.

Three lists work together:

| List | Effect when running anonymization |
|---|---|
| **Approved** | Replaced with `[ENTITY_xxx]` placeholders |
| **Do Not Redact (DNR)** | Always preserved verbatim, even if a detector flags them again |
| **Pending** | Skipped entirely (waiting for human review) |

```mermaid
flowchart TD
    A["Candidate name"] --> B{"Reviewer decides"}
    B -->|"Sensitive"| C["Approved table"]
    B -->|"Not sensitive<br/>(place, product, common term)"| D["DNR table"]
    B -->|"Spam / mis-detection"| E["Delete"]
    B -->|"Unsure"| F["Leave in Pending"]

    style C fill:#ffcdd2
    style D fill:#c8e6c9
    style E fill:#eeeeee
    style F fill:#fff9c4
```

**Business value of explicit human approval:**
- **Compliance defensibility** — every redaction (and every preservation) is the result of a documented human decision, not an opaque algorithm
- **Prevents over-redaction** — terms like "Washington" or "Salesforce" stay readable in case studies
- **Builds reusable policy** — the lists themselves become the firm's data-sharing standard, transferable to future tools and processes

---

## Stage 3: Mapping Generation

**What happens:** Before any text is rewritten, the system builds (or reuses) the mapping table that says *"this real name → that placeholder."*

```
Mapping table example:
─────────────────────────────────────
"ACME Corp"          →  [ENTITY_001]
"john@acme.com"      →  [EMAIL_002]
"555-123-4567"       →  [PHONE_003]
"Jane Smith"         →  [ENTITY_004]
"$450,000"           →  [MONEY_005]
─────────────────────────────────────
```

Key properties:

| Property | Why it matters |
|---|---|
| **Stable** — same real name always becomes the same placeholder | A reader can follow `[ENTITY_001]` consistently across many documents and infer it's "the same client" without learning who |
| **Reusable across runs** — existing mappings are kept on re-anonymization | New documents extend the mapping; previously-anonymized content stays consistent |
| **Reversible (with authorization)** — mapping is stored for lookup | Audit teams can verify what was redacted without keeping shadow originals |

**Business value:**
- Anonymized analytics remain meaningful (you can count how many engagements involved `[ENTITY_001]` across years)
- Cross-document patterns survive redaction (e.g., "Same client referenced in 12 SOWs over 3 years")
- Mistakes are recoverable — you can audit which name was redacted to which placeholder if challenged

---

## Stage 4: Chunk Rewriting

**What happens:** Each chunk of each file is read, scanned for matches against the Approved + DNR lists, and rewritten with placeholders in place of approved names.

```mermaid
flowchart LR
    A["Original chunk text"] --> B["Find every name in chunk"]
    B --> C{"For each name..."}
    C -->|"In DNR"| D["Keep as-is"]
    C -->|"In Approved"| E["Replace with placeholder"]
    C -->|"Neither"| F["Keep as-is<br/>(no approval = no action)"]
    D --> G["Anonymized chunk"]
    E --> G
    F --> G

    style A fill:#e1f5ff
    style G fill:#c8e6c9
```

**Important behaviors:**

- The **original chunks are never modified** — anonymization writes to a separate parallel set
- A name that matches multiple list categories is resolved with **DNR taking precedence** (DNR is a hard "never redact" override)
- Placeholders use type-prefixed IDs so a downstream reader can tell `[ENTITY_001]` (organization/person) from `[EMAIL_005]` (an email address)

**Business value of separate parallel chunks:**
- Allows instant rollback (just clean up the anonymized side; originals are intact)
- Enables A/B testing of redaction policies without losing source data
- Lets you serve both modes from the same backend without expensive document re-uploads

---

## Stage 5: Indexing the Anonymized Library

**What happens:** Anonymized chunks are indexed into a **parallel search index** with their own vector embeddings.

```mermaid
graph TB
    A["Anonymized chunks"] --> B["Embedding model<br/>(generate vectors)"]
    B --> C["Anonymized search index<br/>(parallel to original)"]
    A --> D["Anonymized blob<br/>(text-only, no PDF)"]
    D --> E["Anonymized blob storage"]

    style C fill:#fff9c4
    style E fill:#c8e6c9
```

**Two storage destinations:**

| Where | What's stored | Purpose |
|---|---|---|
| **Anonymized search index** | Vectorized chunks with placeholders | Powers Anonymized chat mode search |
| **Anonymized blob storage** | Reconstructed full-text version | Allows full-document export / review (without the original PDF) |

**Why separate indices instead of a flag on the original chunks?**
- Lets the assistant search *only* anonymized content when in Anonymized mode (no risk of accidentally hitting an original chunk)
- Permits independent reindexing (you can re-run anonymization without touching the original index)
- Cleaner permissions model — admins can grant access to one index without the other

**Business value:**
- **Hard separation between modes** — there is no "leak" path from anonymized search results to identifying details
- **Independent lifecycle** — you can rebuild the anonymized library entirely without affecting Full Access mode
- **Auditable** — any chunk in the anonymized index has a corresponding entry in the mapping table

---

## Stage 6: Knowledge Graph (Anonymized Variant)

**What happens:** If the optional knowledge graph is enabled, the system builds a **second graph** alongside the standard one, populated using anonymized entities.

| Standard graph | Anonymized graph |
|---|---|
| Vertices: real client names, real project names | Vertices: `[ENTITY_001]`, `[PROJECT_002]`, technologies (often preserved) |
| Used by Full Access chat | Used by Anonymized chat |
| Database: `documents` graph | Database: `anonymized_documents` graph |

**Business value:**
- "Find similar projects" still works in Anonymized mode (it returns *"3 similar engagements"* without naming them)
- Technology relationships remain visible (technologies are typically in DNR, so connections like "uses Salesforce" survive)
- Aggregate insights become safe to share: *"We have 12 engagements involving Filevine across the legal vertical"* — true, redacted, defensible

See [Knowledge Graph](../processes/knowledge_graph.md) for graph fundamentals.

---

## Stage 7: Versioning and Audit

**What happens:** Every anonymization run gets a **version label**. The label is stored on each affected file's metadata.

```
File: ACME_SOW_2024.pdf
  ├── original_chunks: indexed in v1.0 of original index
  ├── anonymization_version: "v2_expanded_redaction"
  ├── anonymized_at: 2026-04-23T10:42:00Z
  └── anonymized_by: jsmith@sikich.com
```

When a new version is run on a file that's already anonymized:
- Old anonymized chunks are deleted from the index
- New anonymized chunks (using the latest Approved/DNR lists) are indexed
- The version label updates

**Business value:**
- **Compliance-ready audit trail** — you can prove exactly which policy snapshot was applied to each file at any point
- **Safe iteration** — when policy changes, you re-anonymize affected files without rebuilding from scratch
- **Selective rollback** — if a policy change had unintended effects, you can re-run the prior version on a subset of files

---

## Stage 8: Cleanup (Destructive, Optional)

**What happens:** When triggered, the cleanup operation **removes everything anonymization-related** in one sweep.

| What gets cleared | What survives |
|---|---|
| Anonymized chunks in the search index | Original chunks |
| Anonymized blobs in storage | Original blobs |
| Anonymized graph vertices and edges | Standard graph |
| Mapping table | File metadata |
| Approved list | Pending Approval list |
| DNR list | All non-anonymization data |

> ⚠️ **There is no undo.** Cleanup is intended for major policy resets — for example, after expanding what counts as a "name" under a new compliance regime.

**Business value of having a cleanup button:**
- Lets you reset to a clean baseline when redaction policy changes substantively
- Reduces clutter and storage cost over time as obsolete versions accumulate
- Forces an explicit decision instead of a slow accumulation of stale anonymized content

---

## Complete Timeline (Typical Run)

```mermaid
gantt
    title Anonymization Run Timeline (50-document batch, mid-size files)
    dateFormat YYYY-MM-DD
    axisFormat %M:%S

    Extraction (SpaCy)          :extract, 2024-01-01 00:00:00, 60s
    Extraction (LLM, optional)  :extract2, 2024-01-01 00:01:00, 180s
    Human review (variable)     :review, 2024-01-01 00:04:00, 600s
    Mapping update              :map, 2024-01-01 00:14:00, 5s
    Chunk rewriting             :rewrite, 2024-01-01 00:14:05, 60s
    Anonymized indexing         :index, 2024-01-01 00:15:05, 90s
    Anonymized graph build      :graph, 2024-01-01 00:16:35, 30s
    Done                        :done, 2024-01-01 00:17:05, 0s
```

**Typical times:**
- Extraction (SpaCy only): ~1 second per page
- Extraction (with LLM): ~3–5 seconds per page
- Human review: highly variable (10 minutes to several hours depending on candidate count)
- Anonymization run itself: ~2 seconds per file post-review

---

## What Can Go Wrong & Recovery

| Issue | Cause | What You See | Recovery |
|---|---|---|---|
| **Anonymization button disabled** | No names in Approved list | Amber warning | Approve at least one name |
| **Names still visible in anonymized output** | Name not yet approved, or chunk wasn't re-processed | Real name appears in Anonymized chat | Add to Approved, re-run anonymization on affected files |
| **Common terms over-redacted** | Detector flagged generic words as PERSON/ORG | "[ENTITY_001] state" instead of "Washington state" | Add the term to DNR, re-run anonymization |
| **Mapping table out of sync** | Cleanup partially completed, or table accidentally edited | Placeholders without mappings | Re-run anonymization to rebuild mappings |
| **Anonymized chat returns no results** | Anonymized index is empty | "No relevant documents found" | Verify anonymization actually ran (check file metadata for `anonymization_version`) |
| **Slow extraction on large batches** | LLM extraction is per-chunk | Progress bar crawls | Run overnight; consider running SpaCy-only first then LLM on a subset |
| **Stale anonymized content** | New names approved but anonymization not re-run | Old chunks miss new redactions | Re-run anonymization with a new version label |

---

## Key Takeaways

**Two libraries coexist** — original and anonymized, served independently

**Nothing is redacted without approval** — the Approved list is the single source of truth

**Stable placeholders** — `[ENTITY_001]` is always the same real name across the whole library

**Versioned and auditable** — every run is labeled and tied to file metadata

**Reversible mappings** — authorized lookups can recover the original

**Hard separation between modes** — no leakage path from anonymized search to identifying details

**Compliance-defensible** — explicit human decisions backed by name-table records

---

## Related

- [Anonymization (User Guide)](../processes/anonymization.md) — the user-facing workflow
- [Anonymization Configuration](../configuration_and_settings/anonymization_configuration.md) — env vars, SpaCy vs LLM toggle, name tables
- [Agent Prompt Customization](../configuration_and_settings/prompt_customization.md) — `ANONYMIZED_MODE_RULES`
- [Knowledge Graph](../processes/knowledge_graph.md) — the anonymized graph variant
- [Search & Retrieval](search_and_retrieval.md) — how the anonymized index participates in chat
