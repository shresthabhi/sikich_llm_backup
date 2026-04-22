# Search Settings: Optimizing How Documents Are Found

This guide explains how to customize search behavior to improve result relevance and quality.

---

## Overview: Search Tuning

Search quality depends on balancing multiple factors:

```mermaid
graph TB
    A["Quality Search Results"]
    
    A --> B["Semantic Relevance"]
    A --> C["Keyword Matching"]
    A --> D["Metadata Filtering"]
    A --> E["Result Ranking"]
    A --> F["Performance"]
    
    B --> B1["How well meaning matches"]
    C --> C1["How many exact words found"]
    D --> D1["Tags, dates, types"]
    E --> E1["Which results first"]
    F --> F1["How fast results return"]
```

---

## Layer 1: Semantic Search Settings

### What is Semantic Search?

Semantic search finds results by **meaning**, not just keywords.

```
Example: "When does the project wrap up?"

Semantic search understands:
├─ Looking for: Project end date
├─ Related terms: Complete, finish, deadline, schedule
└─ Finds documents with any of these concepts
```

### Configuration Options

#### Enable/Disable Semantic Search

**Location**: `.env` file
```
RETRIEVAL_SEMANTIC_SEARCH_ENABLED=true
```

**Options**:
- `true` — Use semantic search (recommended, slightly slower)
- `false` — Use only keyword search (faster, lower quality)

**Default**: Enabled

**When to disable**:
- Very large datasets (100,000+ documents)
- When speed is critical
- When semantic matching gives poor results

#### Semantic Weighting

How much weight semantic similarity gets in ranking:

**Location**: `config/search_config.json`
```json
{
  "semantic_weight": 0.4,    // 40% of ranking
  "keyword_weight": 0.35,    // 35% of ranking
  "metadata_weight": 0.25    // 25% of ranking
}
```

**Adjustment Examples**:

```
Default:        Semantic: 40%, Keyword: 35%, Metadata: 25%
              (balanced approach)

More semantic:  Semantic: 60%, Keyword: 20%, Metadata: 20%
              (better for concept-based searches)

More keyword:   Semantic: 20%, Keyword: 60%, Metadata: 20%
              (better for specific term matches)

Metadata-focused: Semantic: 20%, Keyword: 20%, Metadata: 60%
              (better when tags/filters are precise)
```

**Impact**:
```
Higher semantic weight:
  → Better "fuzzy" searches
  → Better concept matching
  → Slower results (~50ms more)
  → May miss exact phrase matches

Higher keyword weight:
  → Better exact phrase matching
  → Faster results
  → Better for specific searches
  → May miss related concepts
```

---

## Layer 2: Keyword Search Settings

### Full-Text Index

The system maintains a **full-text index** of all keywords.

#### Configuration

**Location**: `config/search_config.json`
```json
{
  "keyword_search_enabled": true,
  "case_sensitive": false,
  "accent_sensitive": false,
  "min_keyword_length": 3
}
```

#### Settings Explained

| Setting | Default | Meaning |
|---------|---------|---------|
| `keyword_search_enabled` | true | Include keyword matches in results |
| `case_sensitive` | false | "Project" matches "project" |
| `accent_sensitive` | false | "café" matches "cafe" |
| `min_keyword_length` | 3 | Ignore single/double letter words |

#### When to Adjust

```
Problem: "Too many results for short queries"
Solution: Increase min_keyword_length to 4

Problem: "Not finding documents with abbreviations"
Solution: Add abbreviations to search index manually

Problem: "Case matters for our domain"
Solution: Change case_sensitive to true
```

### Keyword Boosting

Give more weight to certain keywords:

**Location**: `config/search_config.json`
```json
{
  "keyword_boost": {
    "critical": 2.0,
    "urgent": 1.5,
    "budget": 1.2,
    "deprecated": 0.5
  }
}
```

#### Example Use Cases

```
For financial documents:
├─ Boost: ["budget", "cost", "revenue", "contract"]
└─ Lower: ["preliminary", "draft"]

For legal documents:
├─ Boost: ["agreement", "party", "signature", "effective"]
└─ Lower: ["proposed", "pending"]

For technical documents:
├─ Boost: ["architecture", "API", "deployment", "security"]
└─ Lower: ["prototype", "experimental"]
```

---

## Layer 3: Metadata Filtering

### Tag-Based Filtering

Metadata (tags, dates, types) can refine search:

**Location**: `config/search_config.json`
```json
{
  "metadata_search_enabled": true,
  "searchable_metadata_fields": [
    "tags",
    "document_type",
    "upload_date",
    "uploader",
    "custom_fields"
  ]
}
```

#### Field Weights

Different metadata fields have different importance:

```json
{
  "metadata_field_weights": {
    "tags": 0.4,
    "document_type": 0.3,
    "upload_date": 0.2,
    "custom_fields": 0.1
  }
}
```

#### When Metadata Filtering Helps

```
Query: "Find all ACME contracts from 2024"

Without metadata filtering:
→ Searches for words "ACME" and "2024"
→ Gets: Blog posts, emails, mentions
→ 50+ results

With metadata filtering:
→ Filters by tag "ACME" and date "2024"
→ Gets: Only contract documents
→ 5 relevant results
```

---

## Result Ranking & Reranking

### Ranking Algorithm

How results are ordered:

```mermaid
graph TB
    A["Candidate Results"] --> B["Ranking Algorithm"]
    
    B --> C["Signal 1: Relevance"]
    B --> D["Signal 2: Freshness"]
    B --> E["Signal 3: Metadata Match"]
    B --> F["Signal 4: Popularity"]
    
    C --> G["Score Calculation"]
    D --> G
    E --> G
    F --> G
    
    G --> H["Final Ranking"]
    H --> I["Top 5 Returned"]
```

### Ranking Weights

**Location**: `config/search_config.json`
```json
{
  "ranking_weights": {
    "relevance": 0.50,
    "freshness": 0.15,
    "metadata_match": 0.25,
    "popularity": 0.10
  }
}
```

#### Signal Descriptions

| Signal | Weight | What It Measures | Adjustment |
|--------|--------|------------------|------------|
| **Relevance** | 50% | How well document matches query | Increase for strict matching |
| **Freshness** | 15% | How recent the document is | Increase to prefer recent docs |
| **Metadata** | 25% | Do tags/type match? | Increase to prioritize filtering |
| **Popularity** | 10% | How often accessed/viewed | Increase for crowd-sourced ranking |

#### Customization Examples

```
Use Case 1: Always use latest docs
────────────────────────────────
"ranking_weights": {
  "relevance": 0.40,
  "freshness": 0.40,      ← Increased from 15%
  "metadata_match": 0.15,
  "popularity": 0.05
}

Use Case 2: Strict tag filtering
───────────────────────────────
"ranking_weights": {
  "relevance": 0.35,
  "freshness": 0.10,
  "metadata_match": 0.50,  ← Increased from 25%
  "popularity": 0.05
}

Use Case 3: Community recommendations
────────────────────────────────────
"ranking_weights": {
  "relevance": 0.40,
  "freshness": 0.10,
  "metadata_match": 0.20,
  "popularity": 0.30       ← Increased from 10%
}
```

### Reranking

**Reranking** re-scores results using more sophisticated methods:

**Location**: `.env`
```
RETRIEVAL_RERANKING_ENABLED=true
RETRIEVAL_RERANK_MODEL=rerank-english-v3.0  # (if using Cohere)
```

**Options**:
- `false` — Use only primary ranking (fast)
- `true` — Apply advanced reranking (slower but better quality)

**Impact**:
```
Without reranking:
Time: ~200ms
Quality: Good
Cost: Lower

With reranking:
Time: ~500ms (slower)
Quality: Excellent
Cost: Higher (extra API call)
```

#### When to Enable

```
Enable reranking for:
├─ Critical decisions (legal, financial)
├─ Complex queries
├─ When quality matters more than speed
└─ High-stakes use cases

Disable reranking for:
├─ Quick internal lookups
├─ High-volume searches
├─ When speed is critical
└─ Cost-sensitive operations
```

---

## Query Processing

### Query Rewriting

Automatically expand queries to find more results:

**Location**: `.env`
```
RETRIEVAL_QUERY_REWRITING_ENABLED=false  # OFF by default
```

**What it does**:
```
Original query: "project timeline"

Rewrites to:
├─ "project schedule"
├─ "project deadline"
├─ "project milestones"
└─ "project completion date"

Searches all variants
Combines results
More comprehensive answer
```

**Impact**:
```
Time cost: +500ms-1s per query (extra searches)
Quality: Better coverage, fewer missed documents
Cost: Multiple API calls per query

When to enable:
├─ When documents use varied terminology
├─ For research or comprehensive answers
└─ When thoroughness > speed
```

### Query Expansion

Tell the system about common term variations:

**Location**: `config/search_config.json`
```json
{
  "query_expansions": {
    "budget": ["cost", "expense", "price"],
    "team": ["group", "department", "staff"],
    "Q1": ["first quarter", "January-March"],
    "SOW": ["statement of work", "scope of work"]
  }
}
```

**Effect**:
```
User searches for: "budget constraints"

Without expansion:
→ Finds "budget" and "constraints" only

With expansion:
→ Also finds "cost constraints", "expense constraints", "price constraints"
→ More comprehensive results
```

---

## Result Limits & Pagination

### Number of Results

**Location**: `.env`
```
RETRIEVAL_TOP_K=5              # Final results returned
RETRIEVAL_CANDIDATE_COUNT=50   # Results to consider for reranking
```

#### Tuning Results Count

```
Small result set (k=3):
Pro: Fast to read, most relevant
Con: May miss relevant documents

Medium result set (k=5):
Pro: Good balance of relevance and coverage
Con: Some results still not shown

Large result set (k=10):
Pro: More comprehensive
Con: Many low-relevance results

Recommendation: Start with k=5, adjust based on feedback
```

### Candidate Pool (for Reranking)

**Location**: `.env`
```
RETRIEVAL_CANDIDATE_COUNT=50
```

This is the pool of candidates before reranking:

```
Without reranking:
Return top k=5 directly

With reranking:
Step 1: Get top 50 candidates
Step 2: Rerank all 50
Step 3: Return top 5 from reranked

Larger pool → Better reranking → Slower
Smaller pool → Faster but less comprehensive
```

---

## Cache Settings

### Search Result Caching

Cache identical queries to speed up responses:

**Location**: `config/search_config.json`
```json
{
  "search_cache": {
    "enabled": true,
    "ttl_seconds": 3600,      // 1 hour cache
    "max_cache_size_mb": 500
  }
}
```

#### Impact

```
First search for "project risks": 500ms
Cached searches: 10ms

100 searches in 1 hour = 49.5 seconds saved
```

#### When to Clear Cache

```
After:
├─ Uploading new documents
├─ Updating important tags
├─ Changing search weights
└─ Retraining/reindexing

Manual cache clear: [Admin panel or API]
Auto clear: When cache reaches max_cache_size_mb
```

---

## Performance Optimization

### Index Optimization

The system maintains search indices. Optimize them:

**Location**: `config/search_config.json`
```json
{
  "index_optimization": {
    "enabled": true,
    "schedule": "daily",
    "time": "02:00"  // 2 AM
  }
}
```

**What it does**:
- Removes duplicate/invalid entries
- Rebalances index structure
- Cleans up deleted documents
- Compacts storage

**Impact**:
```
Before optimization: 10,000 documents, 15ms query time
After optimization: 9,500 valid docs, 10ms query time
```

---

## Search Quality Metrics

### Tracking Search Performance

Monitor these metrics:

```
Metric                    Target          Action if Low
──────────────────────    ──────          ──────────────
Relevance (1-5 rating)    4.0+            Adjust weights
Search speed              < 1 second      Disable reranking
Result coverage           80%+            Enable rewriting
Click-through rate        30%+            Improve ranking
User satisfaction         4.0+/5          Gather feedback
```

### Where to Check Metrics

```
Locations:
├─ Dashboard: [Admin panel]
├─ Logs: logs/search_metrics.log
├─ API metrics: [Monitoring tool]
└─ User feedback: [Feedback form]
```

---

## Common Search Problems & Solutions

| Problem | Cause | Solution |
|---------|-------|----------|
| **Too many irrelevant results** | Weights favor quantity | Increase semantic weight, enable reranking |
| **Missing relevant documents** | Query too specific | Enable query rewriting or expansion |
| **Slow searches** | Reranking enabled on large pool | Reduce candidate pool or disable reranking |
| **Same results every time** | Cache too aggressive | Reduce cache TTL or clear cache |
| **Exact phrase not found** | Keyword search disabled | Enable keyword search, lower min_length |
| **Metadata filtering ignored** | Metadata weight too low | Increase metadata weight |
| **Expensive operations** | Too many reranking calls | Disable reranking for non-critical queries |

---

## Optimization Checklists

### For Better Relevance

- [ ] Enable semantic search
- [ ] Set semantic weight to 0.4+
- [ ] Enable reranking for important queries
- [ ] Adjust ranking weights to your use case
- [ ] Test with sample queries
- [ ] Monitor satisfaction scores

### For Faster Search

- [ ] Disable reranking for fast queries
- [ ] Increase cache TTL
- [ ] Reduce candidate pool size
- [ ] Disable query rewriting
- [ ] Monitor query times regularly

### For Cost Control

- [ ] Reduce result count (k=5 vs k=10)
- [ ] Disable reranking for bulk searches
- [ ] Enable result caching
- [ ] Batch queries when possible
- [ ] Monitor API costs weekly

---

## Key Takeaways

✅ **Flexible** — Multiple tuning options

✅ **Balanced** — Different factors weighted appropriately

✅ **Monitorable** — Track performance metrics

✅ **Optimizable** — Improve for speed, quality, or cost

✅ **Reversible** — Easy to rollback changes

✅ **Effective** — Right settings dramatically improve results
