# System Workflow Timeline: When Everything Happens

This guide shows the complete timeline of what happens from upload to search readiness, and when various features are triggered.

---

## Business Value at a Glance

| Workflow | Typical wall-clock | Business value |
|---|---|---|
| **Fast doc → searchable** | ~30 seconds | A consultant uploads a contract during a meeting and asks questions about it before the meeting ends |
| **Slow doc (100-page scan) → searchable** | ~3 minutes | Even legacy scanned content joins the searchable library without manual transcription |
| **Search-ready before enrichment** | Search is live in ~30s; enrichment finishes 15s later | User doesn't wait for "everything" — basic Q&A is available immediately, advanced features arrive shortly after |
| **Question → answer** | ~250ms retrieval + a few seconds for streamed answer | Answers feel conversational; users don't lose train of thought |
| **Document generation** | ~30 seconds end-to-end | Replaces 30–60 minutes of manual copy-paste-edit per SOW or proposal |
| **Bulk upload (10 files in parallel)** | ~45 seconds for first complete | Onboards a whole engagement folder in the time it takes to grab coffee |

Knowing these timings sets accurate user expectations and helps SLAs / capacity planning.

---

## Complete Upload to Ready Timeline

### Fast Document Example (1-minute timeline)

```
Time    Event                              What's Happening
─────   ─────────────────────────────      ──────────────────────────────────
0s      User uploads document
        │
5s      Duplicate check                    System generating fingerprint,
        │                                  checking against existing docs
        │
10s     Text extraction                    System pulling all text,
        │                                  (OCR for scanned documents)
        │
15s     Cloud storage upload               Document and text stored securely
        │
20s     Smart chunking                     Breaking into 50-100 pieces
        │                                  respecting structure
        │
25s     Search index update                Adding all chunks to index
        │
30s     DOCUMENT READY FOR SEARCH       User can start asking questions
        │
30-45s  AI Enrichment (Background)         System adding insights
        │ - Summarization                  in background while user works
        │ - Entity extraction
        │ - Graph building
        │ - Metadata generation
        │
45s     ENRICHMENT COMPLETE             Full features available
        │                                  (advanced search, AI features)
        │
```

### Slow Document Example (3-minute timeline)

```
Large 100-page PDF with scans:

Time    Event                              Status
─────   ────────────────────────────      ─────────────────────────────
0s      Upload starts                      Queued
        │
10s     Duplicate check complete          Processing
        │
20s     OCR processing on scanned pages   Processing...
        │[████░░░░░░░░] 40% complete
        │
60s     Text extraction complete          Ready for chunking
        │
90s     Chunking complete (200+ chunks)   Ready for index
        │
120s    SEARCH READY                    User can start searching
        │
150s    Enrichment background processing  Enriching...
        │
180s    ENRICHMENT COMPLETE             All features ready
```

---

## Parallel Processing Timeline

### What Happens After Core Steps Complete

```
After document is indexed (30s):

                    DOCUMENT READY FOR SEARCH
                             │
                    ┌────────┴────────┐
                    │                 │
                    ▼                 ▼
                [User can         [System starts
                 search]          enrichment]
                    │                 │
                    │         ┌───────┼───────┬────────┐
                    │         │       │       │        │
                    │         ▼       ▼       ▼        ▼
                    │      Summary Entity  Graph     Metadata
                    │      Creation Extraction Building Gen
                    │         │       │       │        │
                    │         └───────┼───────┼────────┘
                    │                 │
                    │                 ▼
                    │         ENRICHMENT DONE
                    │
                    ▼
            All Features Enabled
```

---

## Feature Availability Timeline

### What Features Are Available When

```mermaid
timeline
    title Feature Availability During Processing

    File Uploaded
        : Status: Processing
        : Can view: Upload progress
        : Cannot: Search, generate, chat

    Text Extracted
        : Status: Processing
        : Can view: File info, upload progress
        : Cannot: Search yet, generate, chat

    Indexing Complete
        : Status: Ready for Search
        : Can view: File in library
        : Can: Basic search (keyword)
        : Cannot: Advanced features, generate
        : START SEARCHING NOW

    Enrichment Complete
        : Status: Fully Ready
        : Can: All search types
        : Can: Advanced features (agent)
        : Can: Document generation
        : Can: View entities, summaries
        : FULL SYSTEM READY
```

### Feature Availability Details

```
Feature                  Available When                  Time
───────────────────────  ────────────────────────────    ────────
Search by keyword        Indexing complete              30 seconds
Search by metadata       Indexing + metadata gen        45 seconds
Semantic search          Enrichment complete            45 seconds
Entity search            Entity extraction done         45 seconds
Summaries (auto-gen)     Summarization complete         45 seconds
AI Agent mode            Enrichment complete            45 seconds
Document generation      Enrichment complete            45 seconds
Document view in list    Indexing complete              30 seconds
Edit tags manually       Indexing complete              30 seconds
View full content        Storage complete               10 seconds
```

---

## When Automatic Processes Run

### Upload & Enrichment Sequence

```
STEP 1: Duplicate Check
├─ Time: 1-5 seconds
├─ Happens: First thing
├─ Result: User sees "new" or "duplicate found"
└─ If duplicate: Stop or replace/keep both

STEP 2: Text Extraction
├─ Time: 5-15 seconds (10s simple, 60s with OCR)
├─ Happens: After duplicate clear
├─ Parallel: None (depends on Step 1)
└─ Result: All text extracted

STEP 3: Storage Upload
├─ Time: 1-5 seconds
├─ Happens: During/after extraction
├─ Parallel: Can start before extraction done
└─ Result: File in cloud storage

STEP 4: Smart Chunking
├─ Time: 3-10 seconds
├─ Happens: After extraction
├─ Input: Extracted text
└─ Result: 50-500 chunks ready

STEP 5: Indexing
├─ Time: 5-15 seconds
├─ Happens: After chunking
├─ Parallel: None (depends on chunks)
└─ Result: 🎉 DOCUMENT SEARCHABLE

STEP 6: Enrichment (Parallel)
├─ Summarization      [5-10 seconds]
├─ Entity Extraction  [5-10 seconds]
├─ Graph Building     [5-10 seconds]
├─ Metadata Gen       [2-5 seconds]
└─ Result: 🎉 FULLY ENRICHED
```

---

## Scheduled Processes

### Background Jobs

```
Process                  Schedule            What It Does
────────────────────────  ────────────────    ──────────────────────────
Index Cleanup            Daily, midnight     Remove invalid chunks,
                                            optimize index performance

Cache Refresh            Every 6 hours       Clear old cached searches,
                                            refresh popular queries

Metadata Sync            Daily, 2 AM         Ensure consistency across
                                            database copies

Enrichment Backlog       Continuous          Process any documents
                                            stuck in enrichment

Graph Maintenance        Weekly              Update relationships,
                                            clean up orphaned entities

Storage Archival         Monthly             Move old documents to
                                            cold storage if enabled
```

### On-Demand Reprocessing

```
User triggers: "Re-enrich this document"
│
├─ System checks: What enrichment exists?
├─ System checks: What's newer/different?
│
├─ Option 1: Full re-enrich (all steps) → 45 seconds
├─ Option 2: Update summaries only → 10 seconds
├─ Option 3: Update entities only → 10 seconds
├─ Option 4: Update graph only → 15 seconds
│
└─ Result: Updated document with fresh insights
```

---

## Document Generation Workflow

### Generation Timeline

```
User initiates: "Generate document from template"
│
0s   System receives request
     ├─ Template selected
     ├─ Variables provided
     └─ Format chosen
     │
5s   System retrieves template
     ├─ Loads DOCX template
     └─ Identifies placeholders
     │
10s  System extracts content
     ├─ Searches for relevant chunks
     ├─ Gathers information
     └─ Prepares data
     │
15s  System generates content
     ├─ Uses AI if needed
     ├─ Fills placeholders
     └─ Applies formatting
     │
25s  System creates document
     ├─ Assembles final DOCX
     ├─ Adds metadata
     └─ Stores in system
     │
30s  DOCUMENT READY
     ├─ Download link available
     └─ Metadata saved
```

---

## Search Query Processing Timeline

### Question to Answer Timeline

```
User: "What are the project risks?"
│
10ms   System receives question
       ├─ Parse intent
       └─ Identify keywords
       │
100ms  Semantic search
       ├─ Generate question embedding
       ├─ Search index by meaning
       └─ Get 50 candidates
       │
120ms  Keyword search (parallel)
       ├─ Search for exact words
       └─ Get 30 candidates
       │
140ms  Metadata search (parallel)
       ├─ Check tags
       ├─ Check dates
       └─ Get 15 candidates
       │
200ms  Combine & rank
       ├─ Merge all results
       ├─ Remove duplicates
       ├─ Apply ranking algorithm
       └─ Sort by relevance
       │
250ms  RESULTS READY
       └─ Top 5 returned to AI
           │
           0ms-5s   AI generates answer
           │        (streaming text)
           │
           Result: Answer with citations
```

---

## Multi-Document Operations Timeline

### Bulk Upload (10 documents)

```
Upload starts: "Upload 10 files"
│
Parallel processing:
File 1: [████████████████] Complete at 45s
File 2: [████████████░░░░] Processing
File 3: [████████░░░░░░░░] Processing
File 4: [████░░░░░░░░░░░░] Processing
File 5: [░░░░░░░░░░░░░░░░] Queued
File 6: [░░░░░░░░░░░░░░░░] Queued
File 7: [░░░░░░░░░░░░░░░░] Queued
File 8: [░░░░░░░░░░░░░░░░] Queued
File 9: [░░░░░░░░░░░░░░░░] Queued
File 10:[░░░░░░░░░░░░░░░░] Queued

System processes 3-4 files in parallel
Total time for all 10: ~3-4 minutes
(vs. 30-45 minutes if sequential)
```

### Bulk Operations (Delete, Tag, etc.)

```
Select 50 documents, tag all as "2024"
│
0s       Selection received
         │
5s       System prepares
         ├─ Gather document IDs
         └─ Build operation batch
         │
10s      Apply changes
         ├─ Update metadata
         ├─ Update indices
         └─ Update database
         │
25s      COMPLETE
         └─ All 50 documents updated

Total time: ~25 seconds
(vs. manually tagging: ~5 minutes)
```

---

## Error Recovery Timeline

### Upload Fails - What Happens

```
File upload fails at 50%
│
Immediate:  System detects failure
            ├─ Mark upload as failed
            └─ Show error to user
            │
Within 30s: Clean up partial uploads
            ├─ Remove partial chunks
            ├─ Delete incomplete storage
            └─ Free up resources
            │
For user:   Recommended actions
            ├─ Check file format
            ├─ Check file size
            ├─ Check internet
            └─ Retry upload
```

### Search Timeout - What Happens

```
Query takes too long (> 30 seconds)
│
5s         System begins optimization
           ├─ Reduce candidate pool
           ├─ Simplify ranking
           └─ Cache intermediate results
           │
10s        System returns partial results
           ├─ "Showing top results, more available"
           └─ User can refine query
           │
30s        System timeout
           ├─ Return what's available
           └─ Suggest refining search
           │
User experience: Gets results, not stuck
```

---

## Peak Load Timeline

### What Happens When System is Busy

```
Normal Load               Peak Load
─────────────────        ────────────────
Upload: 30 seconds   →   Upload: 45 seconds
Search: 200ms        →   Search: 500ms
Generation: 30s      →   Generation: 45s

System automatically:
├─ Queues operations in order
├─ Prioritizes by user settings
├─ Extends enrichment to background
├─ Caches more results
└─ Scales resources as needed

User impact:
Everything still works
Slightly longer waits
Quality maintained
```

---

## Key Timing Principles

### ⚡ Fast Operations (< 1 second)
- Duplicate check
- Storage upload
- Index lookup
- Tag operations
- Metadata search

### ⏱️ Normal Operations (1-30 seconds)
- Text extraction
- Chunking
- Indexing
- Full document search
- Enrichment
- Document generation

### ⏳ Slow Operations (30+ seconds)
- OCR on large scans
- Multiple parallel enrichments
- Bulk operations on 100+ docs
- Very large document processing

---

## Key Takeaways

**Fast by default** — Most operations < 1 minute

**Parallel processing** — Multiple steps run simultaneously

**Progressive availability** — Search available before enrichment done

**Background work** — Enrichment continues while user works

**Resilient** — Failures handled gracefully

**Scalable** — Performance adapts to load

**Transparent** — User sees progress and status
