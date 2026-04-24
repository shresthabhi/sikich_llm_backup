# Metadata & Tagging: Organizing Your Documents

This guide explains what information the system collects about your documents and how you can organize them using tags.

---

## Business Value at a Glance

| Capability | Business value |
|---|---|
| **Automatic core metadata capture** (filename, size, type, uploader, timestamp) | Zero data-entry overhead per upload — the system records everything an audit needs without anyone typing |
| **AI-generated summaries and entities** | Skim 100 documents in the time it takes to read one — analysts spot the right files before opening any |
| **Tags (manual + AI-suggested)** | Custom organizing dimensions per team (client, project, status) — finds documents the way *your* business thinks |
| **Bulk tagging** | Reorganize 1,000 documents in one click instead of opening each one |
| **Custom fields** | Domain-specific categorization (matter type, fiscal period, contract status) without code changes |
| **Tag-based search** | Combine intent (`financial` + `2024` + `ACME`) into precise filters — narrows 10,000 docs to 5 in seconds |
| **Audit trail** | Tracks who changed what and when — supports compliance reviews and recovery from mistakes |

Bottom line: metadata is the difference between "we have the document somewhere" and "here's the answer in 3 seconds."

---

## What is Metadata?

**Metadata** is "data about data" — information about your documents beyond the actual content.

### Analogy: Library System

```
In a physical library:
─────────────────────
Book = Document
Title = Filename
Author = Uploader
Publication date = Upload timestamp
Catalog card = Metadata record
Dewey decimal code = Tags/Categories
Library index = Search index
```

---

## Automatic Metadata Collection

When you upload a document, the system automatically collects this information:

### Core Information

| Field | What It Is | Example | Set By |
|-------|-----------|---------|--------|
| **File Hash** | Unique fingerprint | `a3d7f2e1b4c8` | System (automatic) |
| **Original Filename** | Your file's name | `Q1_2024_Financial_Report.pdf` | Auto-captured |
| **File Size** | How large the file is | `2.3 MB` | Auto-captured |
| **File Type** | Format of document | `PDF`, `DOCX`, `XLSX`, `TXT` | Auto-detected |
| **Upload Timestamp** | When it was uploaded | `2024-04-21 14:30:00` | System (automatic) |
| **Uploader** | Who uploaded it | `john.smith@company.com` | System (automatic) |

### Content Information

| Field | What It Is | Example | Set By |
|-------|-----------|---------|--------|
| **Short Summary** | Quick overview | "Q1 2024 financial results showing 15% revenue growth" | AI (automatic) |
| **Long Summary** | Detailed summary | "[Detailed 5-paragraph summary]" | AI (automatic) |
| **Extracted Entities** | Key people, places, organizations, dates | People: ["John Smith", "Jane Doe"], Organizations: ["ACME Corp"], Dates: ["2024-Q1"] | AI (automatic) |
| **Chunk Count** | Number of pieces | `47 chunks` | System (automatic) |
| **Processing Versions** | Which enrichment steps completed | `{chunking: v2, summary: v1, entities: v1}` | System (automatic) |

### Optional Information

| Field | What It Is | Set By | Example |
|-------|-----------|--------|---------|
| **Tags** | Custom labels you assign | Manual or AI-suggested | `["financial", "2024", "quarterly"]` |
| **Custom Fields** | Extra metadata you define | Manual input | `{"client": "ACME", "project": "ABC"}` |
| **Document Type** | What kind of document | Manual or AI-detected | `SOW` (Statement of Work), `RFP` (Request for Proposal), `Contract`, etc. |
| **Status** | Processing state | System | `processed`, `enriched`, `archived` |

---

## Tags: Organizing Your Documents

### What Are Tags?

Tags are **custom labels** you assign to documents to organize them. Think of them like post-it notes.

```
One document can have multiple tags:

📄 "Q1_Financial_Report.pdf"
   ├─ 📌 Tag: "financial"
   ├─ 📌 Tag: "2024"
   ├─ 📌 Tag: "quarterly"
   ├─ 📌 Tag: "ACME Corp"
   └─ 📌 Tag: "reviewed"
```

### Types of Tags

#### 1. **Category Tags** (What is it?)
```
Examples: "financial", "legal", "technical", "marketing", "proposal"
Use: Organize by content type
```

#### 2. **Time Period Tags** (When?)
```
Examples: "2024", "Q1", "January", "fiscal-2024"
Use: Find documents from specific time periods
```

#### 3. **Client/Project Tags** (Who/What?)
```
Examples: "client-ACME", "project-migration", "project-ABC"
Use: Group documents by client or project
```

#### 4. **Status Tags** (What state?)
```
Examples: "draft", "approved", "archived", "confidential", "review-needed"
Use: Track document status and approvals
```

#### 5. **Custom Tags** (Anything else)
```
Examples: "high-priority", "risk-identified", "contract-signed"
Use: Domain-specific organization
```

### Tag Management

#### Adding Tags to Documents

```mermaid
graph LR
    A["View Document"] -->|"Click tag icon"| B["Tag Panel Opens"]
    B -->|"Select existing"| C["Add Existing Tag"]
    B -->|"Create new"| D["Create New Tag"]
    C --> E["Tag Applied"]
    D --> E
    E --> F["Search by Tag"]

    style F fill:#c8e6c9
```

#### Bulk Tagging

For multiple documents at once:

```
Select Documents → Apply Tags → All updated instantly

Benefits:
Fast organization
Consistent naming
Group-level operations
```

### Search by Tags

```
Examples of tag-based searches:
─────────────────────────────

"Show me all documents tagged 'financial'"
→ Returns all financial documents regardless of filename

"Find documents with both 'ACME' AND '2024' tags"
→ Returns only ACME documents from 2024

"Find documents tagged 'review-needed'"
→ Returns all documents awaiting review
```

---

## Metadata Display & Usage

### Where You See Metadata

```
Document List View:
──────────────────
[📄] Q1_Report.pdf
     ├─ Uploaded: 2024-04-21
     ├─ Size: 2.3 MB
     ├─ Tags: [financial] [2024] [ACME]
     ├─ Summary: "Q1 results show..."
     └─ Status: Processed

Document Detail View:
────────────────────
Title: Q1_Financial_Report.pdf
Type: PDF (2.3 MB)
Uploaded: April 21, 2024, 2:30 PM
Uploader: john.smith@company.com
Summary: [Full summary displayed]
Key People: John Smith, Jane Doe
Organizations: ACME Corp, XYZ Inc
Dates: Q1 2024, Jan-Mar 2024
Tags: [financial] [2024] [ACME] [quarterly] [approved]
Chunks: 47 meaningful pieces
```

### Filtering & Search

```mermaid
graph TB
    A["Search Options"]

    A --> B["By Filename"]
    A --> C["By Tags"]
    A --> D["By Date Range"]
    A --> E["By Document Type"]
    A --> F["By Content<br/>Full-text search"]
    A --> G["By Metadata<br/>Custom fields"]

    B --> H["Combined Results"]
    C --> H
    D --> H
    E --> H
    F --> H
    G --> H

    H --> I["Filtered Document List"]

    style I fill:#c8e6c9
```

---

## How the System Suggests Tags

The system can automatically suggest tags using AI:

```mermaid
sequenceDiagram
    actor User
    User->>System: Upload document
    System->>ContentAnalysis: Analyze document
    ContentAnalysis-->>System: Document is financial report<br/>From Q1 2024<br/>About ACME Corp
    System-->>User: Suggested tags: "financial", "2024", "ACME"
    User->>System: Accept all / Pick some / Ignore
    alt User accepts
        System->>Database: Store tags
    else User customizes
        System->>Database: Store custom tags
    else User ignores
        System->>Database: No tags applied
    end
```

---

## Custom Metadata Fields

Beyond standard tags, you can define custom fields:

### Example: Legal Documents

```
Custom Fields for Legal Documents:
──────────────────────────────────
- Client: [Text field]
- Matter Type: [Dropdown: Contract, License, IP, etc.]
- Jurisdiction: [Text field]
- Effective Date: [Date field]
- Renewal Date: [Date field]
- Attorney: [Person field]
- Status: [Dropdown: Draft, Signed, Archived]
```

### Example: Financial Documents

```
Custom Fields for Financial Documents:
──────────────────────────────────────
- Fiscal Period: [Dropdown: Q1, Q2, Q3, Q4]
- Year: [Number]
- Department: [Dropdown]
- Budget Amount: [Currency]
- Status: [Dropdown: Draft, Approved, Closed]
```

---

## Metadata Workflow: From Automatic to Manual

```mermaid
sequenceDiagram
    actor User
    User->>System: Upload Document

    activate System
    System->>Auto: Automatic Analysis
    Auto-->>System: Extract metadata automatically
    Auto-->>System: Suggest tags

    System-->>User: Display auto-metadata & suggestions
    User->>User: Review suggestions

    alt User approves
        User->>System: Accept suggestions
        System->>Database: Save all metadata
    else User customizes
        User->>System: Edit tags / Add custom fields
        System->>Database: Save custom metadata
    else User skips
        System->>Database: Save only automatic metadata
    end

    deactivate System

    System-->>User: Document ready for search
```

---

## Metadata Updates Over Time

### When Metadata Changes

| Event | What Updates | When |
|-------|-------------|------|
| **Document reprocessed** | Summaries, entity extraction | Reprocessing job runs |
| **New enrichment** | Custom fields added | Manually by user |
| **Tag added/removed** | Tags updated | Immediately |
| **Reranking** | Search relevance updated | Every search |
| **Deletion** | All metadata removed | On delete |

### Metadata History

The system keeps records of:
- When metadata was created
- When it was modified
- Who made changes (if tracked)
- What changed

This helps with:
- 🔍 Audit trails
- 📊 Understanding evolution
- 🔄 Recovery if needed

---

## Best Practices for Tagging

### DO's

| Practice | Benefit | Example |
|----------|---------|---------|
| **Use consistent names** | Easy to find and group | Always use "client-ACME" not "ACME client" or "acme" |
| **Use meaningful tags** | Self-explanatory organization | "high-risk" is better than "hr" |
| **Combine tags** | Powerful filtering | "ACME" + "2024" + "contract" |
| **Use hierarchies** | Organized structure | "project-ABC:phase-1" |
| **Review tags periodically** | Keep organized | Monthly cleanup of unused tags |

### ❌ DON'Ts

| Mistake | Why to avoid | Better approach |
|--------|-------------|-----------------|
| **Overly specific tags** | Hard to remember, hard to reuse | "John-Smith-ACME-Jan-2024" → "ACME" + "2024" |
| **Vague tags** | Hard to understand | "important" → "high-priority" or "client-critical" |
| **Mixed naming styles** | Inconsistent, hard to find | "financial" + "Finance" + "fin" → use one style |
| **Too many tags per document** | Loses effectiveness | 3-5 tags per document is optimal |
| **Unused tags** | Clutters the system | Regularly clean up old tags |

---

## Integration With Search & AI

### How Metadata Powers Search

```
User Query: "Find all financial documents from ACME in 2024"

Processing:
───────────
1. Content Search: Look for "financial", "ACME", "2024" in content
2. Tag Search: Find documents tagged with these
3. Metadata Search: Check custom fields
4. Combine results
5. Rank by relevance
6. Return top results

Result: Fast, accurate results combining all metadata types
```

### How Metadata Powers AI Features

```
AI Features                    Metadata Used
─────────────────             ──────────────
Smart Document Generation  →  Document type, custom fields
Entity Recognition         →  Extracted entities
Relationship Discovery     →  Tags, metadata connections
Contextualized Answers     →  All metadata for context
Insight Analytics          →  Metadata patterns
```

---

## Key Takeaways

**Automatic capture** — Core metadata collected automatically

**Smart suggestions** — AI recommends tags

**Flexible tagging** — Create tags that make sense for you

**Powerful searching** — Find documents by content or metadata

**Custom fields** — Add domain-specific metadata as needed

**Audit trail** — Track changes over time

**Integration** — Metadata powers all advanced features
