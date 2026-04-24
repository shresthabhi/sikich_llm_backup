# Enrichment Text Limits

How much of a document's text is sent to the LLM during enrichment. These are cost/quality tradeoffs for summarization and entity extraction.

---

## Business Value at a Glance

| Limit | Lever it gives you |
|---|---|
| **`SUMMARY_SHORT_CHARS`** | Quick-look summary length — raise for longer documents that need richer one-paragraph summaries |
| **`SUMMARY_LONG_CHARS`** | Detailed summary depth — raise when later sections of long documents (financial appendices, legal addenda) carry meaningful content |
| **`ENTITY_EXTRACTION_CHARS`** | Entity recall on long documents — raise when extracted entities lists feel incomplete |

These limits run **once per document at ingestion** (or reprocessing), so the cost is per-upload, not per-question. Tune them once, see the savings repeat per file.

Bottom line: this is the simplest cost lever for ingestion — directly trades token spend against summary/entity completeness.

---

## The Three Limits

All three are simple character counts defined in `core/config/settings.py`:

| Variable | Default | What It Limits |
|---|---|---|
| `SUMMARY_SHORT_CHARS` | `8000` | Characters used to generate the short summary |
| `SUMMARY_LONG_CHARS` | `16000` | Characters used to generate the long summary |
| `ENTITY_EXTRACTION_CHARS` | `20000` | Characters sent for entity extraction |

Each is read at startup (`settings.py:78–80`). Backend restart required to apply changes.

---

## Why Limits Exist

Large documents can be hundreds of thousands of characters. Sending all of it to the LLM for every enrichment step would:

- ❌ Blow through model context limits on very long documents
- ❌ Cost a lot in tokens per document
- ❌ Take longer (LLM response time scales with input size)
- ❌ Often add no quality — the first 20K chars of a 200K doc usually covers the core content

The tradeoff: **content after the cutoff is not considered** in that enrichment pass.

---

## When to Raise Each Limit

### Raise `SUMMARY_SHORT_CHARS`
Default: 8,000 (≈ 2,000 words, ≈ 6–8 pages)

- Raise to `12000` if short summaries consistently miss important later-section content
- Don't raise above `16000` — then it's no different from the long summary

### Raise `SUMMARY_LONG_CHARS`
Default: 16,000 (≈ 4,000 words, ≈ 12–16 pages)

- Raise to `32000` for very long documents (master agreements, long reports) where the end of the document contains important content
- GPT-4 handles 32K easily; GPT-4-Turbo handles 128K
- Above `32000`, verify your Azure OpenAI deployment's context window

### Raise `ENTITY_EXTRACTION_CHARS`
Default: 20,000 (≈ 5,000 words)

- Raise to `40000` if extracted entities list is missing entities from later document sections
- Entity extraction benefits most from more context — consider raising this before raising summary limits

---

## Cost Impact

Rough tokens per 1000 chars ≈ 250 tokens.

| Scenario | Before | After | Cost change per enrichment |
|---|---|---|---|
| Short summary: 8K → 16K chars | 2K tokens | 4K tokens | ~2x |
| Long summary: 16K → 32K chars | 4K tokens | 8K tokens | ~2x |
| Entity extraction: 20K → 40K chars | 5K tokens | 10K tokens | ~2x |

All three happen **once per document at ingestion** (or reprocessing), not per query. So the cost is per-upload, not per-question.

---

## When to Lower the Limits

Bring them down if:
- You're processing thousands of short documents and want to save cost
- Your documents are consistently under the limit anyway (no quality impact)
- You're in cost-sensitive testing / dev environments

Example cost-optimized config:
```env
SUMMARY_SHORT_CHARS=4000
SUMMARY_LONG_CHARS=8000
ENTITY_EXTRACTION_CHARS=10000
```

---

## Interaction with Chunking

Chunking happens **separately** from enrichment. Chunks are what get indexed for search; summaries and entities are stored as document-level metadata.

Chunk size (`chunk_size=1000`, `chunk_overlap=150`) is **hardcoded** in `settings.py:38–39` and not configurable via `.env`. It does NOT relate to these enrichment limits.

---

## How to Verify Changes Took Effect

After restarting:

1. Upload a test document longer than the old limit
2. Check the resulting metadata via the API or Azure Table Storage
3. Confirm the summary / entity list reflects content that was previously cut off

If behavior doesn't change, check:
- Did the backend actually restart?
- Is the env var name spelled correctly? (case-sensitive)
- Is the `.env` file in the project root?

---

## What You Cannot Configure Here

- ❌ Chunk size or chunk overlap (hardcoded)
- ❌ Which specific fields get extracted as entities (defined in the entity extraction prompt — see [Agent Prompt Customization](prompt_customization.md))
- ❌ Summary style or tone (controlled by prompts in `core/services/ingest_service.py` — edit those prompts if needed)
- ❌ Per-document limits (global only)
