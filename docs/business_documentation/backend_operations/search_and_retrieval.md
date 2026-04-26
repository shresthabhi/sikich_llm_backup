# Search & Retrieval: Finding the Right Information

This guide explains how the system finds relevant information when you ask a question.

---

## Business Value at a Glance

| Capability | Business value |
|---|---|
| **Semantic search** (meaning-based) | Finds the right answer even when the user uses different words than the document — eliminates "I know it's in there but I can't find it" |
| **Hybrid (semantic + keyword)** | Catches both conceptual matches *and* exact-string matches (project codes, IDs, client names) |
| **Multi-query rewriting** (optional) | Broader recall on ambiguous questions — the system asks the question 3 ways and merges results |
| **Reranking** (optional) | Pushes the most relevant chunks to the top — better answers, especially in noisy libraries |
| **Citations with every answer** | Every claim is traceable to a source chunk — supports verification and audit |
| **Sub-second retrieval** | Conversational pace; users don't lose flow waiting for answers |
| **Filtering by metadata + tags** | Narrow the search to a client, project, or time period before semantic ranking — keeps results scoped to what matters |

Bottom line: retrieval quality is what makes the assistant *trustworthy enough to act on*.

---

## The Search Problem

```
Challenge: 10,000 document chunks, one question
───────────────────────────────────────────────

User asks: "What is our project timeline?"

Without smart search:              With smart search:
─────────────────────             ──────────────────
❌ Keyword search finds "time"    Semantic search understands
   "timeline" appears 200 times       "schedule" and "deadline" too

❌ Too many results               Returns most relevant 5
❌ Hard to find the answer        Answer clearly visible

Solution: Multi-layer search strategy
```

---

## How Search Works

```mermaid
graph TB
    A["User Question<br/>What is our project timeline?"] --> B["Metadata pre-filter<br/>(anonymization, doc category)"]

    B --> C["Hybrid Search<br/>(single call to Azure AI Search)"]

    C --> D["Vector / Semantic<br/>(meaning-based)"]
    C --> E["BM25 / Keyword<br/>(exact words)"]

    D --> F["Reciprocal Rank Fusion (RRF)<br/>combines both ranked lists"]
    E --> F

    F --> G["Up to 50 candidate chunks"]

    G --> H{"Reranking<br/>enabled?"}
    H -->|"Yes"| I["Cohere or LLM reranker<br/>re-orders candidates"]
    H -->|"No"| J["Top 10 from RRF"]
    I --> K["Top 10 reranked"]

    J --> L["Return to AI<br/>with citations"]
    K --> L

    style L fill:#c8e6c9
```

The system uses **two layers of search** (semantic and keyword) running together as a single hybrid call, plus **metadata filters** that narrow the search space *before* ranking begins. Metadata is a filter, not a third candidate source.

---

## The Semantic Half of Hybrid Search

### How It Works

Semantic search doesn't just look for exact words—it understands **meaning**.

```
Traditional keyword search:
──────────────────────────
Query: "timeline"
Finds: Words containing "timeline", "Schedule", "dates"
Problem: Might miss "When will this be done?" (different words, same meaning)

Semantic search:
───────────────
Query: "timeline"
Understands: Questions about schedule, duration, dates, milestones
Finds: All relevant documents regardless of exact wording
```

### The Process

```mermaid
sequenceDiagram
    actor User
    User->>System: Ask question

    activate System

    System->>Encoder: Convert question to meaning map
    Encoder-->>System: Semantic vector

    System->>Index: Find similar meanings in documents
    Index-->>System: 50 candidates ranked by similarity

    System-->>User: Results with sources

    deactivate System
```

### Semantic Example

```
User: "When does the project wrap up?"
Semantic system understands:
  - Looking for: Project end date
  - Could mention: Completion, deadline, finish, close
  - Similar terms: Schedule, timeline, milestones
  - Results include: Documents with any of these concepts

Keyword system would find:
  - Documents mentioning "wrap" (only 2 mentions)
  - Would miss timeline documents using other words
```

---

## The Keyword Half of Hybrid Search

### Traditional Full-Text Search

This layer finds **exact or partial word matches** in documents.

```
Query: "budget constraints"
Finds:
  "The project budget is constrained..."
  "Budget constraints include..."
  "Constraints on the annual budget..."
  "Budgetary limitations..."
```

### Why Both Matter

```
Semantic alone might miss:        Keyword alone might miss:
──────────────────────────────    ─────────────────────────
Typos and spellings               Contextual relevance
Domain jargon variations          Subtle meaning
Paraphrased concepts              Less relevant exact matches
                                  Pages with many keyword repeats
```

---

## Metadata Filters (Pre-Search Scoping)

Before search runs, the system can narrow the candidate pool using metadata stored on each chunk. These filters are applied *first* so semantic/keyword ranking only operates on the relevant slice of the index.

### What Can Be Filtered

```
Filterable fields on every chunk:
─────────────────────────────────
is_anonymized        → only anonymized chunks, or only originals
document_category    → e.g. "SOW", "MSA", "Meeting Notes"
file_hash            → restrict to a specific document
```

### Metadata-Only Search (Document Library)

The document list page (`/documents`) does not run semantic search at all — it queries metadata storage directly:

```
Examples:
─────────
"Show all documents tagged 'client-ACME'"
→ Direct metadata lookup (no embedding involved)

"Find all SOWs from Q1 2024"
→ Type + date filter on the metadata table

"List documents by John Smith, tagged 'review-needed'"
→ Uploader + tag filter
```

This is a separate code path from the RAG retrieval used by the chat assistant.

---

## Combining Results: How Ranking Actually Works

The ranking pipeline has **two stages**: Azure AI Search produces an initial ranked list using Reciprocal Rank Fusion, and an optional reranker re-orders the top candidates.

### Stage 1: Reciprocal Rank Fusion (RRF) — Always On

Azure AI Search runs the vector (semantic) search and BM25 (keyword) search in parallel inside a single hybrid query. Each search produces its own ranked list. RRF then assigns every chunk a fused score based on its rank position in each list:

```
RRF score = Σ  1 / (k + rank_in_list)
              (k = 60, the Azure default)
```

A chunk that ranks #1 in both lists scores higher than one that ranks #1 in only one. **There are no tunable weights** — RRF only cares about rank position, not the underlying similarity scores.

### Stage 2: Optional Reranking

If `RETRIEVAL_RERANKING_ENABLED=true`, the top 50 RRF candidates are re-scored by one of two rerankers:

| Reranker | Trigger | How it scores |
|---|---|---|
| **Cohere** | `COHERE_API_KEY` is set | `rerank-english-v3.0` cross-encoder returns a relevance score per (query, chunk) pair |
| **LLM** | No Cohere key | A single GPT call sees 300-char excerpts of all candidates and returns a JSON array of indices ordered by relevance |

After reranking, the top `RETRIEVAL_TOP_K` chunks (default 10) are returned to the LLM.

### Full Ranking Pipeline

| Stage | Mechanism | Default |
|---|---|---|
| Pre-filter | OData filter (`is_anonymized`, `document_category`) | Applied per query |
| Candidate generation | Azure AI Search hybrid (BM25 + vector) | Always on |
| Initial rank | Reciprocal Rank Fusion (RRF) | Always on |
| Rerank (optional) | Cohere cross-encoder *or* LLM judge | Off by default |
| Final cut | Top `RETRIEVAL_TOP_K` (default 10) | Always |

Recency, document popularity, and "quality bonuses" are **not** part of the ranking — they don't influence which chunks reach the LLM.

---

## Advanced Search Features

### Query Rewriting

For complex questions, the system can rewrite them:

```
User Query: "What are the risks we're facing?"

System generates variations:
─────────────────────────
Original:     "What are the risks we're facing?"
Variation 1:  "What are the project threats?"
Variation 2:  "What could go wrong?"
Variation 3:  "Risk assessment and mitigation"
Variation 4:  "Potential problems identified"

Searches each variant
Combines all results
More comprehensive answer
```

### Re-Ranking for Quality

Results are re-ranked by quality:

```
Initial ranking:
─────────────────
1. Chunk about risks (from project plan)
2. List of risks (from report)
3. Risk mention in email
4. Risk mentioned twice
5. Risk identified

Re-ranked for quality:
─────────────────────
1. Comprehensive risk list (best source)
2. Risk section from report (good detail)
3. Project plan risk assessment
4. Risk summary in email
5. Passing mention
```

---

## Search Performance Optimization

### Deduplication

Because the same chunk can surface from both the vector and BM25 halves of hybrid search, and from multiple query variants when query rewriting is enabled (it is **on by default** — `RETRIEVAL_QUERY_REWRITING_ENABLED=true`), the system deduplicates candidates by `(file_hash, first 100 chars of content)` before reranking. This keeps the top-k from being filled with near-identical chunks.

### Index-Time Optimizations

These happen during ingestion, not at query time:
- **SHA-256 deduplication** — identical files are detected on upload and skipped
- **Smart chunking** — documents are split along H1/H2/H3 markdown headers so each chunk is a coherent unit, which improves both retrieval relevance and downstream answer quality
- **Filterable metadata fields** — `is_anonymized`, `document_category`, and `file_hash` are indexed as filterable fields so OData filters run efficiently

The system does **not** cache query results — every question runs the full retrieval pipeline.

---

## Search Examples

### Simple Factual Question

```
Question: "Who is the project manager?"
──────────────────────────────────────

Hybrid search:
  Vector half  → finds chunks about people, roles, ownership
  Keyword half → finds exact matches of "project manager"
RRF             → fuses both ranked lists into one
Result          → "John Smith (from Chunk 5, Project document)"
Time            → ~200ms
```

### Complex Comparative Question

```
Question: "Compare the risks in Project A vs Project B"
─────────────────────────────────────────────────────

Agent strategy:
  The agent issues separate searches per project, each one running
  the full hybrid + RRF pipeline.

  Search 1 → "risks in Project A"  (hybrid + RRF → top 10)
  Search 2 → "risks in Project B"  (hybrid + RRF → top 10)

Result → Side-by-side risk comparison composed by the LLM
Time   → ~2 seconds (multiple tool calls)
```

### Domain-Specific Question

```
Question: "What are our financial commitments in Q1 2024?"
──────────────────────────────────────────────────────

Hybrid search:
  Vector half  → financial + timeframe concepts
  Keyword half → "financial", "commitment", "Q1", "2024"
Optional pre-filter → document_category = "SOW" / "MSA" if applicable
RRF                 → fused top candidates
Result              → Q1 2024 financial obligations
Time                → ~300ms
```

---

## What Can Go Wrong With Search?

| Issue | Cause | Effect | Solution |
|-------|-------|--------|----------|
| **No results** | Query too specific or complex | Empty result set | Try simpler query or filter less |
| **Wrong results** | Query ambiguous, meaning unclear | Irrelevant documents returned | Rephrase question more clearly |
| **Too many results** | Broad query, many matches | Hard to find answer | Add filters (tags, date, type) |
| **Slow search** | Very large dataset, complex query | Takes > 5 seconds | Simplify query or add metadata filters |
| **Duplicate results** | Same chunk returned twice | Confusing presentation | System deduplicates automatically |
| **Missing obvious document** | Query phrasing differs | Known document not in top results | Use metadata filters to narrow down |

---

## Search Best Practices

### Good Queries

```
"What is our project budget for 2024?"
  → Specific, clear intent, measurable

"Find all contracts signed with ACME Corp"
  → Clear entity, specific action

"When does Phase 2 start?"
  → Clear question with single answer

"Compare technology stacks A vs B"
  → Clear comparison request
```

### ❌ Poor Queries

```
✗ "Stuff"
  → Too vague

✗ "Tell me everything"
  → Impossibly broad

✗ "Why?"
  → Ambiguous, many interpretations

✗ "Document related to XYZ in 2024"
  → Unclear relationship
```

### 🎯 Better Queries

```
Instead of: "Risks"
Use:        "What are the top project risks?"

Instead of: "ACME"
Use:        "What contracts do we have with ACME?"

Instead of: "Numbers"
Use:        "What is the total project budget?"
```

---

## Key Takeaways

**Multi-layer approach** — Semantic + keyword + metadata = better results

**Meaning-aware** — Understands intent, not just words

**Smart ranking** — Combines multiple relevance signals

**Fast** — Results in milliseconds to seconds

**Flexible** — Handles simple and complex questions

**Optimized** — Caching and indexing for performance

**Accessible** — Results always include sources for verification
