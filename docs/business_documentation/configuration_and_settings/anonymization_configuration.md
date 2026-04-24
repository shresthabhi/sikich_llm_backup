# Anonymization Configuration

How to configure the anonymization pipeline. All settings here map to real env vars in `core/config/settings.py`.

---

## Business Value at a Glance

| Capability | Business value |
|---|---|
| **`ANONYMIZATION_ENABLED` master toggle** | Disable for internal-only deployments to save cost; enable for any deployment that will share insights externally |
| **Three-list model (Known / Redact / DNR)** | Encodes the firm's data-sharing policy as configurable tables — policy changes are data changes, not code changes |
| **LLM-augmented extraction** (`ANONYMIZATION_LLM_EXTRACTION_ENABLED`) | Higher recall on names SpaCy misses — run periodically on a sample to catch blind spots; keep off in steady state for cost |
| **SpaCy model choice** (`SPACY_MODEL`) | Trade memory/speed vs. accuracy — `sm` for dev, `lg` for production |
| **Mapping table** | Stable `[ENTITY_xxx]` placeholders across runs — lets anonymized analytics stay meaningful and reversals stay auditable |
| **Anonymized graph** | Cross-document relationships survive redaction — *"we've done 7 migrations like this"* is sharable insight |

Bottom line: these settings are how you turn "sensitive client data" into "shareable firm experience" without manual scrubbing.

---

## The Five-Table Architecture

Anonymization is controlled by **four name tables** in Azure Table Storage, plus a **mapping table**:

```mermaid
flowchart LR
    A["New document text"] --> B["SpaCy NER<br/>(and LLM if enabled)"]
    B --> C["Detected names/entities"]
    C --> D{"In<br/>DNR_NAMES_TABLE?"}
    D -->|"Yes"| E["Preserve as-is"]
    D -->|"No"| F{"In<br/>KNOWN_NAMES_TABLE?"}
    F -->|"Yes"| G["Preserve as client name"]
    F -->|"No"| H{"In<br/>REDACT_NAMES_TABLE?"}
    H -->|"Yes"| I["Replace with<br/>[ENTITY_xxx]"]
    H -->|"No"| J["Default: redact<br/>if NER confidence high"]
    E --> K["Indexed text"]
    G --> K
    I --> K
    J --> K
    I --> L["Save mapping in<br/>ANONYMIZATION_MAPPING_TABLE"]
    J --> L
```

---

## Environment Variables

### Master toggle

| Variable | Default | What It Controls |
|---|---|---|
| `ANONYMIZATION_ENABLED` | `"true"` | When `true`, new uploads run through the anonymization pipeline and the anonymized graph is populated. When `false`, pipeline is skipped entirely. |

### Entity detection

| Variable | Default | What It Controls |
|---|---|---|
| `SPACY_MODEL` | `"en_core_web_lg"` | SpaCy NER model. Options: `en_core_web_sm` (fast, lower accuracy), `en_core_web_md` (balanced), `en_core_web_lg` (default, recommended). Each requires separate install. |
| `ANONYMIZATION_LLM_EXTRACTION_ENABLED` | `"false"` | When `true`, supplements SpaCy NER with LLM-based extraction in `NameListService`. Slower and costs tokens; more accurate for ambiguous cases. |

### Table names (rarely changed)

| Variable | Default | What It Stores |
|---|---|---|
| `KNOWN_NAMES_TABLE` | `"knownclientnames"` | Trusted client names to preserve |
| `REDACT_NAMES_TABLE` | `"redactnames"` | Names to always redact |
| `DNR_NAMES_TABLE` | `"donotredactnames"` | Exceptions — names to NEVER redact even if detected |
| `ANONYMIZATION_MAPPING_TABLE` | `"anonymizationmappings"` | `[ENTITY_xxx] → original name` mappings for reversal and audit |
| `JOB_HISTORY_TABLE` | `"jobhistory"` | Tracks ingestion job runs |

Changing these only makes sense when migrating to a new storage environment.

### Graph for anonymized mode

| Variable | Default | What It Controls |
|---|---|---|
| `COSMOS_GREMLIN_ANON_GRAPH` | `"anonymized_documents"` | Graph name within your Cosmos Gremlin database for anonymized-mode data |

Only relevant when the knowledge graph is enabled (`settings.graph_enabled`).

---

## Managing the Name Tables

### Who populates these tables?

The tables are just Azure Table Storage tables — you populate and maintain them via:

1. **Manual entry** via Azure Portal or Azure Storage Explorer
2. **Management APIs** (if exposed by your deployment)
3. **Bulk import scripts** (custom, not shipped out-of-the-box)

### Typical entries

**`knownclientnames`** — trusted client names
```
PartitionKey: "client"
RowKey: "ACME Corp"
normalized: "acme corp"
aliases: ["ACME", "ACME Corporation"]
```

**`redactnames`** — always redact these
```
PartitionKey: "person"
RowKey: "John Doe"
category: "employee"
```

**`donotredactnames`** — exceptions
```
PartitionKey: "common"
RowKey: "Washington"   # e.g., a place, not a person
reason: "geographic name"
```

### Why the DNR (Do Not Redact) list exists

SpaCy's NER model will flag plausible names even when they aren't actually people. Examples:
- Place names ("Washington", "Boston")
- Product names ("Salesforce", "Filevine")
- Technology names ("Azure", "Cosmos")

Adding these to `donotredactnames` prevents over-redaction.

---

## SpaCy vs. LLM Extraction

### Default (SpaCy only)
```env
ANONYMIZATION_LLM_EXTRACTION_ENABLED=false
```

**What happens**: SpaCy's pretrained NER detects entities locally (no API calls). Fast, cheap, deterministic.

**Weakness**: Misses context-dependent entities (e.g., "Dr. Smith" might be missed if "Dr." confuses the model). Can over-flag common words.

### With LLM assist
```env
ANONYMIZATION_LLM_EXTRACTION_ENABLED=true
```

**What happens**: `NameListService` adds an LLM pass that catches names SpaCy missed. Uses the smart model (`AZURE_OPENAI_CHAT_DEPLOYMENT_SMART`).

**Cost impact**: Adds ~1 LLM call per document during ingestion. Not called on every query — only at ingestion time.

**When to enable**:
- Processing documents with unusual naming conventions
- Dealing with legal documents with many titles/honorifics
- You've observed SpaCy missing names and false negatives matter more than ingestion speed/cost

---

## Turning Anonymization Off

For trusted internal deployments where anonymized mode isn't needed:

```env
ANONYMIZATION_ENABLED=false
```

**Consequences**:
- New uploads skip the anonymization pipeline entirely (faster ingestion)
- The anonymized graph (`COSMOS_GREMLIN_ANON_GRAPH`) is not populated for new documents
- Queries run in `anonymized_only=true` mode will have no data to search
- Existing anonymized data stays in place but is not updated

**Important**: You cannot partially anonymize. It's all-or-nothing per deployment.

---

## Anonymized Mode in Queries

Anonymized mode is a **per-query flag**, not an env var. Set at query time:

```
POST /api/query/agent
{
  "query": "What kinds of engagements have we done?",
  "anonymized_only": true
}
```

When `anonymized_only=true`:
- The agent searches the anonymized graph (`COSMOS_GREMLIN_ANON_GRAPH`)
- `ANONYMIZED_MODE_RULES` from `core/agent/prompts.py:440–485` is appended to the prompt
- Agent speaks as "Sikich sharing expertise", never names clients

To customize how the agent behaves in this mode, edit `ANONYMIZED_MODE_RULES`. See [Agent Prompt Customization](prompt_customization.md).

---

## Changes That Don't Re-Process Existing Documents

Changing these settings only affects **future uploads**:

- `ANONYMIZATION_ENABLED` (toggling)
- `SPACY_MODEL`
- `ANONYMIZATION_LLM_EXTRACTION_ENABLED`
- Adding/removing names in the tables

To apply changes to already-ingested documents, run the reprocessing pipeline — see the reprocessing docs in the business documentation folder.

---

## Common Scenarios

### "SpaCy is missing some client names"
1. Add those names to `knownclientnames` table (preserves them) or `redactnames` (forces redaction)
2. Or enable LLM extraction:
   ```env
   ANONYMIZATION_LLM_EXTRACTION_ENABLED=true
   ```
3. Restart backend.
4. Reprocess affected documents.

### "SpaCy is over-redacting common words"
1. Add the words to `donotredactnames`
2. No restart needed — the table is read dynamically per-document.
3. Reprocess affected documents.

### "We added a new client — their name is appearing as [ENTITY_xxx]"
1. Add the client to `knownclientnames`
2. Reprocess their documents, or wait for new uploads to pick up the change.

### "Anonymization is slowing down ingestion"
Options:
1. Downgrade SpaCy model:
   ```env
   SPACY_MODEL=en_core_web_md
   ```
2. Turn off LLM extraction:
   ```env
   ANONYMIZATION_LLM_EXTRACTION_ENABLED=false
   ```
3. Disable anonymization entirely (only for internal trusted deployments):
   ```env
   ANONYMIZATION_ENABLED=false
   ```

Restart backend after any of these.

---

## What You Cannot Configure

- ❌ Per-document anonymization toggle (always on or always off per deployment)
- ❌ Custom entity types (fixed to SpaCy's labels + graph extractor labels)
- ❌ Per-user redaction preferences
- ❌ Automatic learning from user corrections (no feedback loop)
- ❌ Regex-based rules (only NER + name-list matching)

Adding any of these requires code changes, not config.
