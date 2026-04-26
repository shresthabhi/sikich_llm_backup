# Data Enrichment: Adding AI-Generated Insights

When a document is uploaded, the system automatically analyzes it to add valuable context. This guide explains what enrichment is and how it works.

---

## What is Enrichment?

**Enrichment** is the process of analyzing a document to extract and add valuable insights and context.

### Why Enrich Documents?

```
Without Enrichment:        With Enrichment:
──────────────────        ──────────────

Plain text only      →    Text + context
Search by words      →    Search by meaning
Limited insights     →    Rich, actionable insights
Manual reviews       →    Automated analysis
Hard to discover     →    Easy discovery of patterns
```

---

## The Enrichment Pipeline

When a document is uploaded and processed, the system runs these enrichment steps **sequentially** (not in parallel — each step uses the previous step's output):

```mermaid
graph TB
    A["Document Indexed"] --> B["Enrichment Pipeline Starts"]

    B --> C["1. Summarization"]
    C --> D["2. Entity Extraction"]
    D --> E["3. Document Classification"]
    E --> F["4. Graph Population (optional)"]
    F --> G["5. Dynamic Graph Extraction (optional)"]

    C --> H["short_summary<br/>long_summary"]
    D --> I["client_name, project_name,<br/>technologies, billing_rates,<br/>total_value, deliverables, ..."]
    E --> J["document_category<br/>(SOW, MSA, NDA, ...)"]
    F --> K["Client / Project / Tech<br/>vertices + edges"]
    G --> L["Free-form entities &<br/>relationships from chunks"]

    H --> M["Enrichment Complete"]
    I --> M
    J --> M
    K --> M
    L --> M

    style M fill:#c8e6c9
```

Each step is **best-effort** — if one fails (e.g. the LLM returns malformed JSON), the error is logged and the pipeline continues. The document is still searchable even if enrichment fails.

---

## Enrichment Type 1: Summarization

The system creates **two summaries** with two separate LLM calls (using the fast model — `gpt-35-turbo`):

#### Short Summary
- **Prompt**: "Provide a brief, 3-sentence summary of the following document content"
- **Input**: First ~8,000 chars of the document (configurable via `summary_short_chars`)
- **Stored in**: `FileMetadata.short_summary`
- **Use**: Document list preview, source-card preview in the chat UI

#### Long Summary
- **Prompt**: "Provide a comprehensive, detailed summary… Cover the document type, parties involved, scope of work, key deliverables, timelines, financial terms, and any notable conditions. Write 2-3 paragraphs."
- **Input**: First ~16,000 chars of the document (configurable via `summary_long_chars`)
- **Stored in**: `FileMetadata.long_summary`
- **Use**: Document detail view, agent context when summarizing collections

Both summaries are cached on `FileMetadata`, so the agent's `get_precomputed_summary` tool can return them instantly without re-calling the LLM.

### How Summaries Help

```
Scenario 1: Quick scan
──────────────────────
User opens the document list
→ Each row shows the short summary
→ User identifies the relevant doc without opening files

Scenario 2: Agent answers "summarize all SOWs from 2024"
────────────────────────────────────────────────────────
→ Agent calls get_precomputed_summary on each match
→ No fresh LLM summarization needed (fast)
→ summarize_document tool exists for forced re-summarization
```

---

## Enrichment Type 2: Entity Extraction

The system runs a **single LLM call** that extracts a fixed schema of structured business fields. This is **not** a generic NER (named-entity recognition) extractor — it's tuned specifically for the kinds of contracts and SOWs this assistant is built for.

### Fields Extracted

The LLM is asked to return a JSON object with exactly these keys (saved to `FileMetadata.extracted_entities`):

| Field | What It Captures | Example |
|---|---|---|
| `client_name` | The end client (law firm or company receiving services) — explicitly *not* technology vendors | "Acme Law LLP" |
| `project_name` | Name or description of the engagement | "Filevine implementation Phase 2" |
| `technologies` | Technologies / products mentioned | `"Filevine, Litify, Salesforce"` |
| `total_value` | Total contract or project value | `"$52,550.00"` |
| `effective_date` | Contract start or effective date | `"2024-03-01"` |
| `billing_rates` | Hourly rates by role (JSON object) | `{"Senior Director": "$325/hr", "Consultant": "$235/hr"}` |
| `billing_type` | Pricing model | `"Fixed Price"`, `"Time and Materials"`, or `"Hybrid"` |
| `key_deliverables` | Main deliverables or services | `"Discovery, design, configuration, UAT"` |
| `project_duration` | Estimated duration | `"6 months"` |
| `payment_terms` | Payment schedule or invoicing terms | `"Net 30, monthly"` |

If a field can't be found, the LLM returns `null` for that key.

### Promotion to Top-Level Field

After extraction, `client_name` is **promoted** from the `extracted_entities` dict onto `FileMetadata.client_name` as a top-level column. This lets the file list, search filters, and graph layer query by client without unpacking the JSON blob.

### Why This Schema (and Not Generic NER)?

Generic NER (people / orgs / locations / dates) is noisy for this use case — every page mentions a dozen names that don't matter. Instead, the prompt asks for the **specific business facts** that downstream features need:

- The agent's `extract_sow_variables` tool reuses these fields to pre-fill new SOWs
- The graph layer uses `client_name`, `project_name`, and `technologies` to build vertices
- The file list filters and sorts by `client_name`

### What Happens to the Extracted Values

```
Indexed document → JSON entities saved on FileMetadata
                ↓
                ├── client_name → top-level column → file list, filters
                ├── client_name + project_name + technologies → graph vertices
                └── full entities dict → agent tools (extract_sow_variables, etc.)
```

---

## Enrichment Type 3: Knowledge Graph Building

The graph is **optional** — it only runs if `COSMOS_GREMLIN_ENDPOINT` and `COSMOS_GREMLIN_KEY` are configured. There are actually two graph steps that run back-to-back: a **structured pass** that converts the entity-extraction JSON into typed vertices, and a **dynamic pass** that uses an LLM to find anything else interesting.

### Pass 1: Structured Graph Population

Reads `FileMetadata.extracted_entities` and writes typed vertices and edges to Cosmos DB Gremlin:

```mermaid
graph TB
    A["Client<br/>(from client_name)"]
    B["Project<br/>(from project_name)"]
    C["Technology<br/>(from technologies)"]
    D["Document<br/>(file_hash)"]

    A -->|"HAS_DOCUMENT"| D
    A -->|"HAS_PROJECT"| B
    D -->|"DESCRIBES_PROJECT"| B
    D -->|"USES_TECHNOLOGY"| C

    style A fill:#ffe0b2
    style B fill:#bbdefb
    style C fill:#e1bee7
    style D fill:#c8e6c9
```

| Vertex Label | Created From | Partition Key |
|---|---|---|
| `Client` | `extracted_entities.client_name` | `"Client"` |
| `Project` | `extracted_entities.project_name` | `"Project"` |
| `Technology` | each item in `extracted_entities.technologies` | `"Technology"` |
| `Document` | `file_hash` | `"Document"` |

| Edge Label | From → To | Meaning |
|---|---|---|
| `HAS_DOCUMENT` | Client → Document | Document belongs to client |
| `HAS_PROJECT` | Client → Project | Client owns project |
| `DESCRIBES_PROJECT` | Document → Project | Document describes project |
| `USES_TECHNOLOGY` | Document → Technology | Document mentions tech |

There are **no** Person vertices and **no** explicit "John Smith works at ACME" edges — the structured pass only emits the four labels and four edges above.

### Pass 2: Dynamic Graph Extraction

After the structured pass, `DynamicGraphExtractor` makes additional LLM calls over the document chunks to extract free-form entities and relationships that don't fit the four labels above. These are added to the same graph with whatever label/relationship type the LLM emits, plus a generic `MENTIONED_IN` edge back to the Document vertex.

This is the part that captures "any other entity worth tracking" — it can introduce new vertex labels at runtime without code changes.

### Graph Usage

The agent has tools that traverse this graph:

```
Tool: get_client_overview("Acme Law LLP")
→ Gremlin: g.V().has('Client','name','Acme Law LLP').out('HAS_PROJECT', 'HAS_DOCUMENT')
→ Returns all projects and documents for the client

Tool: find_similar_projects("Filevine")
→ Gremlin: g.V().has('Technology','name','Filevine').in('USES_TECHNOLOGY')
          .out('DESCRIBES_PROJECT')
→ Returns projects using that technology

Tool: run_graph_query(<raw Gremlin>)
→ Lets the agent issue arbitrary traversals when needed
```

---

## Enrichment Type 4: Document Classification

This step assigns the document to **exactly one** category from a fixed list. It is a single fast-LLM call that reads the document content and returns just the category name.

### The Category List

The classifier picks one of these eleven values:

| Category | What it covers |
|---|---|
| **SOW** | Statement of Work — scope, deliverables, pricing, timelines |
| **MSA** | Master Service Agreement — legal terms, conditions, general agreement |
| **Change Order** | Amendments or additions to an existing SOW |
| **Meeting Notes** | Meeting minutes, action items, discussion summaries |
| **NDA** | Non-Disclosure Agreement |
| **Proposal** | Sales proposal, pitch, estimate |
| **Invoice** | Billing, payment request |
| **Data Map** | Data mapping, field mapping, migration mapping |
| **Risk Register** | Risk assessment, risk log |
| **Training Material** | Guides, manuals, training docs |
| **Other** | Falls outside the categories above |

The result is saved to `FileMetadata.document_category` and **also patched onto every chunk** in the search index so it can be used as a search filter.

### Where This Category Is Used

```
1. Search filtering
───────────────────
The advanced retriever can pre-filter the index by document_category
before running hybrid search. Example: only search SOWs when the
user asks an SOW-specific question.

2. Agent tool parameter
───────────────────────
search_documents(query, doc_category="MSA")
→ Restricts retrieval to MSA documents only

3. File list filtering
──────────────────────
The /documents page filter dropdown is populated from this field.
```

### What Is NOT Generated by This Step

The doc previously implied a much richer "auto-metadata" payload — risk level, industry, audience, complexity, sensitivity, update frequency, last review date, related-doc count. **None of those exist.** The classification step produces exactly one string: the document category.

If you need fields like "industry" or "sensitivity," they would have to be added as new enrichment steps with their own LLM prompts, their own fields on `FileMetadata`, and their own filterable columns on the search index.

> **Note on "Risk":** The only "risk" concept in the system is **`Risk Register`** as one of the eleven categories above — meaning *"this document is itself a risk register."* It is **not** a risk score assigned to every document. There is no "high-risk filter" and no "% high-risk" dashboard.

---

## Enrichment Timeline

### Processing Order

Enrichment runs **sequentially** per file. Each step depends on the chunks (for retrieval) and on the metadata fields populated by earlier steps.

```mermaid
timeline
    title Single-File Processing Timeline

    Pre-Enrichment
        : SHA-256 dedup check
        : Text extraction
        : Blob upload
        : Smart chunking + index

    Enrichment (Sequential)
        : Summarization (short + long)
        : Entity extraction (10 fields)
        : Document classification (1 of 11)
        : Graph population (if configured)
        : Dynamic graph extraction (if configured)

    Persist
        : Save FileMetadata to Table Storage
```

**Why sequential, not parallel?** Each enrichment step is a separate LLM call against the same document chunks. Running them in parallel saves clock time but multiplies the burst load on the LLM endpoint and can hit rate limits during a multi-file upload. The pipeline trades a few seconds of latency per file for predictable throughput.

The streaming upload endpoint does process **multiple files** through this pipeline in a background thread, sending step-level SSE events (`hash → extract → upload → chunk → summary → entities → graph`) so the frontend can show progress.

---

## Enrichment Reprocessing

Reprocessing is triggered by `POST /api/reprocess` with a specific `process_name` and `target_version`. The service finds all files whose `processing_versions[process_name]` doesn't match `target_version` and re-runs just that step — other enrichment is untouched.

### Supported Reprocessing Jobs

| `process_name` | What gets re-run |
|---|---|
| `summarization` | Re-generates `short_summary` + `long_summary` |
| `entity_extraction` | Re-extracts the 10 structured entity fields |
| `graph_population` | Re-creates Client / Project / Technology / Document vertices |
| `dynamic_graph_extraction` | Re-runs LLM entity/relationship extraction on chunks |
| `chunking` | Re-downloads blob, re-chunks with SmartChunker, re-indexes |

### Typical Triggers

```
Trigger 1: Prompt or schema change
──────────────────────────────────
Engineer updates the entity-extraction prompt
→ Bumps target_version from "v2_enriched" to "v3_enriched"
→ Submits reprocess for process_name="entity_extraction"
→ Old documents re-processed; new ones already on v3

Trigger 2: Filling a missing step
─────────────────────────────────
Documents uploaded before classification was added
→ Submit reprocess for process_name="classification"
→ Only files missing the classification version run

Trigger 3: Chunker upgrade
──────────────────────────
Old docs have chunking="v1_markdown_headers" (plain RecursiveChar)
→ Submit reprocess for process_name="chunking", target_version="v2_smart_headers"
→ Old chunks deleted from search index, new chunks added
```

The `processing_versions` dict on each `FileMetadata` is what makes this work — it's the only record of which enrichment versions a given file has been through.

---

## What Can Go Wrong With Enrichment?

| Issue | Cause | Effect | Solution |
|-------|-------|--------|----------|
| **Inaccurate summary** | Complex document, AI limitation | Summary misses key points | Re-enrich with latest AI model |
| **Missed entity** | Entity type not recognized | Entity not extracted | Manually add entity through UI |
| **Wrong relationship** | Ambiguous language in document | Graph connection incorrect | User can correct via UI |
| **Incomplete extraction** | Rare format or language | Some data missed | Re-upload with cleaner version |
| **Slow enrichment** | Very large document | Enrichment takes minutes | Expected, document still usable while enriching |

---

## Advanced Enrichment Topics

### Extending the Schema

The `FileMetadata` model has a `custom_fields: Dict[str, Any]` slot specifically for ad-hoc additions that don't warrant a top-level column. Anything written there is JSON-serialized into Table Storage and round-trips correctly through `to_table_entity()` / `from_table_entity()`. New top-level fields require a code change in three places: the Pydantic model, the `to_table_entity` serializer, and the `from_table_entity` deserializer.

### Versioning

Every enrichment step writes its version into `processing_versions`. Current version stamps:

| Step | Version |
|---|---|
| `chunking` | `v2_smart_headers` (legacy: `v1_markdown_headers`) |
| `embedding` | `v1_text-embedding-3-large` |
| `summarization` | `v1_gpt35_fast` |
| `entity_extraction` | `v2_enriched` |
| `classification` | `v1_gpt35_fast` |
| `graph_population` | `v1_initial` |
| `dynamic_graph_extraction` | `v1` |

Bumping any of these version strings in code, then triggering reprocess for that `process_name`, is how the system migrates old documents to a new prompt or model.

---

## Key Takeaways

**Automatic** — Runs without manual intervention

**Comprehensive** — Multiple types of enrichment applied

**Parallel** — Fast processing through parallelization

**Intelligent** — AI-powered analysis creates real insights

**Updatable** — Re-enrich documents to get latest insights

**Connected** — Entities linked in knowledge graph for discovery

**Useful** — Powers search, recommendations, analytics
