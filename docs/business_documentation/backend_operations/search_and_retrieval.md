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

## How Search Works: Three Layers

```mermaid
graph TB
    A["User Question<br/>What is our project timeline?"] --> B["Multi-Layer Search"]

    B --> C["Layer 1<br/>Semantic Search"]
    B --> D["Layer 2<br/>Keyword Search"]
    B --> E["Layer 3<br/>Metadata Search"]

    C --> F["Finding by meaning<br/>+ timeframe concepts"]
    D --> G["Finding by exact words<br/>timeline, schedule, deadline"]
    E --> H["Finding by tags<br/>project, 2024"]

    F --> I["50 candidate chunks"]
    G --> I
    H --> I

    I --> J["Combine & Rank"]

    J --> K["Top 5 Most Relevant"]

    K --> L["Return to AI<br/>with citations"]

    style K fill:#c8e6c9
```

---

## Layer 1: Semantic Search (Meaning-Based)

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

## Layer 2: Keyword Search (Exact Words)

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

## Layer 3: Metadata Search (Tags & Context)

### Metadata Filtering

Search refined by document properties:

```
Query with filters:
──────────────────
Search: "budget"
+ Filter: Tags = "financial"
+ Filter: Type = "Report"
+ Filter: Date = "2024"

Result: Budget-related documents that are also
        tagged financial, are reports, from 2024
```

### Metadata-Only Search

```
Examples:
─────────
"Show all documents tagged 'client-ACME'"
→ Metadata filter search only (no semantic/keyword)

"Find all SOWs from Q1 2024"
→ Type + date metadata search

"List documents by John Smith, tagged 'review-needed'"
→ Uploader + tag metadata search
```

---

## Combining Results: The Ranking Phase

### How Results Are Combined

```mermaid
graph TB
    A["Semantic Results<br/>50 candidates"]
    B["Keyword Results<br/>30 candidates"]
    C["Metadata Results<br/>15 candidates"]

    A --> D["Combine All"]
    B --> D
    C --> D

    D --> E["Remove Duplicates"]

    E --> F["Smart Ranking Algorithm"]

    F -->|"Semantic<br/>relevance"| G["Score: 90"]
    F -->|"Keyword<br/>match"| H["Score: 85"]
    F -->|"Metadata<br/>match"| I["Score: 95"]
    F -->|"Recency"| J["Score: 80"]
    F -->|"Popularity"| K["Score: 75"]

    G --> L["Final Ranking"]
    H --> L
    I --> L
    J --> L
    K --> L

    L --> M["Top 5 Results<br/>Presented"]

    style M fill:#c8e6c9
```

### Ranking Factors

| Factor | Weight | Purpose | Example |
|--------|--------|---------|---------|
| **Semantic Match** | 40% | How well meaning matches | Perfect match = 100 points |
| **Keyword Match** | 25% | How many keywords found | All keywords = 100 points |
| **Metadata Match** | 20% | Tags, date, type match | Tag match = 100 points |
| **Recency** | 10% | How recent document is | Newer = slightly higher |
| **Document Quality** | 5% | Has metadata, summaries | Complete metadata = bonus |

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

### Caching

```
First search: "What is project timeline?"
→ Results retrieved and ranked (takes ~500ms)
→ Results cached for 1 hour

Same question asked again:
→ Results served from cache instantly (< 100ms)
→ User gets instant response
```

### Index Optimization

The system automatically:
- Removes duplicate chunks
- Cleans up invalid entries
- Rebalances index for speed
- Maintains backup indices

---

## Search Examples

### Simple Factual Question

```
Question: "Who is the project manager?"
──────────────────────────────────────

Semantic: Searches for people roles
Keyword: Finds "project manager" exactly
Metadata: Searches entity index for roles
Result: "John Smith (from Chunk 5, Project document)"
Time: ~200ms
```

### Complex Comparative Question

```
Question: "Compare the risks in Project A vs Project B"
─────────────────────────────────────────────────────

Semantic: Understands comparison, searches both projects
Keyword: Finds "risk" in both project documents
Metadata: Filters by project tags
Queries generated: "Risks in Project A", "Risks in Project B"
Search type: Multi-search with comparison
Result: Side-by-side risk comparison
Time: ~2 seconds
```

### Domain-Specific Question

```
Question: "What are our financial commitments in Q1 2024?"
──────────────────────────────────────────────────────

Semantic: Understands financial+timeline concepts
Keyword: Finds "financial", "commitment", "Q1", "2024"
Metadata: Filters by financial tags, date = Q1 2024
Specialized search: Also searches for numbers, currency
Result: All Q1 2024 financial obligations
Time: ~300ms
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
| **Missing obvious document** | Query phrasing differs | Known document not in top 5 | Use metadata filters to narrow down |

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
