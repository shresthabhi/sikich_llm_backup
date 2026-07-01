# Design: Category-Specific Entity Extraction + Adaptive Entity UI

> Status: DRAFT — design approved in office-hours session, awaiting 2 open-question confirmations.
> Branch context: builds on PR #51 (`Ticket/2-document-classification`) which revised the category list.
> Source of truth for fields: `Document_Classification_Entity_Extraction_Testing.xlsx` (sheet "Extracted Entities for RAG"), struck-through rows excluded.

---

## 1. Problem

Entity extraction today is **category-blind and mis-ordered**:

- `ingest_service.py:502` runs `_extract_and_save_entities` with **one fixed SOW-shaped prompt** (client_name, project_name, total_value, billing_rates, billing_type, key_deliverables, project_duration, payment_terms) for **every** document.
- `ingest_service.py:509` classifies the document **after** entities are already extracted.
- Extraction is raw `json.loads` — no schema, no validation, no guarantee a field is present.
- A Meeting Notes doc, an MSA, a Data Map all get force-fit into SOW fields. Wrong fields, mostly null.

The UI (`FileTable.tsx:108-119`) is a flat key-value `<dl>` that calls `String(v)` — nested values (billing_rates dict, action_items list) render as `[object Object]`, and there are no per-field boxes or expand affordance.

**Goal:** each category extracts its own field set, every field guaranteed-present (missing → null, never fabricated), rendered in an adaptive per-field UI that handles long and nested content.

---

## 2. Decisions (locked in office-hours)

| # | Decision | Choice |
|---|----------|--------|
| D1 | Pipeline order | **Classify FIRST (full-text, gpt-4), then category-specific extract.** Wrong category cascades to wrong fields, so classification accuracy is the priority. |
| D2 | Schema + validation | **Pydantic model per category + LangChain `with_structured_output()`.** LLM forced to return every field; missing → null; types validated. |
| D3 | Nested fields | **Typed nested structures** (List[TaskItem], Dict for rates, List[str] for lists) + strong anti-hallucination prompting — extract only what is literally in the doc. |
| D4 | UI | **Adaptive field cards + expand.** One labeled box per field, sized to content, type-aware rendering, long/many-item fields collapse with "show all (N)", null shows muted `NULL`. |
| D5 | Model tier | **Smart (gpt-4) for both classification and extraction.** Max accuracy, cost accepted. |
| D6 | Existing docs | **Wire into ReprocessingService, run on demand.** New uploads get new behavior immediately; old docs backfilled in bulk when ready. |

---

## 3. Category → Field schemas

10 live categories (Invoice **removed** — struck through; standalone Change Order **folded into SOW CR** per PR #51). Struck fields excluded. `common to every category`: `short_summary` + `long_summary` (already separate FileMetadata fields, not part of `extracted_entities`).

Field naming = snake_case keys stored in `extracted_entities`.

### SOW CR — Statement of Work / Change Order
| key | type | description (LLM hint) |
|-----|------|------------------------|
| client_name | str | END CLIENT — the law firm or company receiving services (NOT the vendor: Filevine/Litify/Actionstep/Neos/CasePeer are vendors) |
| project_name | str | Name or description of the project/engagement |
| technologies | List[str] | Technologies or products mentioned |
| total_value | str | Total contract or project value (e.g. "$52,550.00") |
| effective_date | str | Contract start or effective date |
| billing_rates | Dict[str,str] | Hourly rates by role, e.g. {"Senior Director":"$325/hr"} |
| billing_type | enum: Fixed Price / Time and Materials / Hybrid | |
| key_deliverables | List[str] | Main deliverables or services |
| project_duration | str | Estimated project duration |
| parent_sow_reference | str | Reference to parent SOW (name, date, or ID) — null if not a change order |
| change_summary | str | What is changing (one sentence) — null if not a change order |
| change_order_value | str | Amount of change order value — null if not a change order |

### MSA — Master Services Agreement
| client_name | str | END CLIENT |
| counterparty | str | The service-provider party name |
| effective_date | str | Agreement effective date |
| term_length | str | Duration (e.g. "3 years", "until terminated") |

### Meeting Notes — minutes / transcripts / recordings
| client_name | str | END CLIENT if one is the subject |
| project_name | str | Name/description of proposed engagement |
| meeting_date | str | Date of the meeting |
| attendees | List[str] | People present |
| agenda_items | List[str] | Agenda topics |
| **action_items** | List[TaskItem] | each: {owner: str, task: str, due_date: str} |
| decisions_made | List[str] | Key decisions recorded |
| next_meeting_date | str | Next meeting date if scheduled |

### Proposal and Estimates — RFP / RFI / estimation memo
| client_name | str | END CLIENT |
| project_name | str | Proposed engagement |
| proposed_value | str | Total proposed price |
| validity_period | str | How long the proposal is valid |
| scope_summary | str | High-level scope |
| assumptions | List[str] | Key assumptions |
| optional_items | List[str] | Optional add-ons / alternatives |

### Industry Insight — Practice & Industry knowledge / training
(struck removed: prerequisites, duration, delivery_format)
| topic | str | Subject of the training |
| client_type | str | Industry type (immigration, P&C, Plaintiff Firm…) |
| target_audience | str | Who the training is for |
| learning_objectives | List[str] | Learning objectives |
| technology | List[str] | Technologies referenced |
| summary | str | 2-3 sentence summary |

### Solution Knowledge — best practice / solution design / tech doc
| document_type | str | Best Practice, Lessons Learned, checklist, playbook, UAT |
| technology | List[str] | |
| client | str | |
| project_type | str | |
| knowledge_source | str | notes, internal lessons learned, release notes… |
| target_audience | str | |

### Process Workflow — playbooks / kick-off / lessons learned
| process | str | Requirement Gathering, Implementation, Configuration, Hypercare, UAT |
| solution | str | |
| technology | List[str] | |
| target_system | str | |

### Data Asset — data map / migration best practices
(D-O2: kept minimal, two literal fields only)
| source_system | str | Source system in the data map / migration |
| target_system | str | Target system in the data map / migration |

### Project Management (PMO)  ⛔ BLOCKED — awaiting user field list (O1)
Excel row 82 lists fields as `???`. User will supply the exact field set.
Schema cannot be finalized until provided. Until then, PMO docs fall back to the `Other` generic schema.

### Other — generic fallback
| client_name | str | END CLIENT if identifiable |
| document_purpose | str | One-sentence purpose |
| technology | List[str] | |
| key_parties | List[str] | Named parties / organizations |
| key_dates | List[str] | Important dates |
| key_values | List[str] | Notable monetary values / quantities / identifiers |
| summary | str | 2-3 sentence summary |

---

## 4. Backend architecture

### 4.1 Schema registry
New module `core/processing/entity_schemas.py`:

- One Pydantic `BaseModel` subclass per category. Every field `Optional[...] = None` with a `Field(description="…")` carrying the Excel description (the LLM hint).
- Nested `TaskItem(BaseModel)` for action_items.
- `CATEGORY_SCHEMAS: Dict[str, Type[BaseModel]]` keyed by the **exact** category strings the classifier emits (`"SOW CR"`, `"MSA"`, `"Meeting Notes"`, `"Proposal and Estimates"`, `"Industry Insight"`, `"Solution Knowledge"`, `"Process Workflow"`, `"Project Management"`, `"Data Asset"`, `"Other"`).
- A per-category short context blurb for the **classification** prompt (D1: "rich but tight").

Single source of truth → schemas, prompt hints, and validation all derive from one place.

### 4.2 Pipeline reorder (`ingest_service.py` ~501-512)
```
summary  →  CLASSIFY (gpt-4, full-text)  →  EXTRACT category schema (gpt-4, full-text)  →  graph
```
- Flip the two `_cb(...)` blocks: emit `classify` step before `entities`.
- `_classify_document_type` switched to **full document text** via existing `_load_full_document_text(file_hash, metadata_obj)` (already used by extraction) and to the **smart** LLM. Inject the per-category blurbs from the registry. Keep the valid-category normalization.
- `_extract_and_save_entities` reworked:
  1. Read `metadata_obj.document_category` (now set by the preceding classify step).
  2. `schema = CATEGORY_SCHEMAS.get(category, OtherSchema)`.
  3. `structured_llm = smart_llm.with_structured_output(schema)`.
  4. Build the anti-hallucination prompt (§4.3) + full text.
  5. `result = structured_llm.invoke(prompt)` → `entities = result.model_dump()`.
  6. Store `entities` in `metadata_obj.extracted_entities`; promote `client_name` to top-level as today.
  7. Persist `document_category` in extracted_entities is NOT needed (already its own field).

### 4.3 Anti-hallucination prompt (D3)
Prompt rules baked into extraction:
- "Extract ONLY information explicitly present in the document. If a field is not stated, return null. Do NOT infer, guess, or fabricate."
- "Filevine, Litify, Actionstep, Neos, CasePeer are technology VENDORS, not clients." (keep existing vendor guard).
- Filename passed as a hint.
- `with_structured_output` already guarantees all keys present → missing become null without prompting tricks.

### 4.4 Reprocessing (D6)
- `reprocessing_service.py`: `entity_extraction` and `classification` already dispatch to the two methods (lines 76, 92). Because extraction now depends on `document_category`, **the bulk backfill order matters**: run `classification` first, then `entity_extraction`. Document this; optionally add a combined `process_name="reclassify_and_extract"` that runs both in order per file.
- Bump `target_version` (e.g. entity_extraction → `v3_category_schema`, classification → `v2_fulltext_smart`) so `find_files_without_version` picks up the corpus.

### 4.5 Metadata
- `FileMetadata.document_category` already exists (`metadata.py:45`). Update its stale comment (drops NDA/Change Order, lists new categories).
- `extracted_entities: Dict[str,Any]` already JSON-serialized to Table Storage — nested lists/dicts round-trip fine.

---

## 5. Frontend — adaptive field cards (D4)

`FileTable.tsx` `DetailRow` "Extracted Entities" block replaced by a category-aware renderer. New component `EntityFields.tsx`:

- Input: `extracted_entities` (Record<string, unknown>) + `document_category`.
- Render **one box per field**: label + value, `flex` grid that wraps, each box `min-w` floor and grows to content.
- **Type-aware value rendering**:
  - `null` / empty → muted `NULL` chip.
  - string → inline text, `whitespace-pre-wrap`.
  - `string[]` → chip list or bullets; if `> N` (e.g. 5) collapse behind "show all (N)".
  - `action_items` (list of objects) → compact rows: `owner · task · due_date`; collapse if many.
  - `billing_rates` (object) → mini two-column table role → rate.
  - generic object → key/value sub-list (no more `[object Object]`).
- Expand state per field via local `useState` (Set of expanded keys).
- Null fields always shown (so the card layout is stable and the user sees what the doc lacked) — satisfies "display as NULL".

Optional follow-up: a field-ordering map per category so important fields (client, value, date) sort first.

Also fix `FileTable.tsx:256` badge: it checks `=== "SOW"`; update to `"SOW CR"` and add colors for the new categories (or hash category→color).

---

## 6. Files to touch

| File | Change |
|------|--------|
| `core/processing/entity_schemas.py` | **NEW** — Pydantic schemas, TaskItem, CATEGORY_SCHEMAS, classify blurbs |
| `core/services/ingest_service.py` | reorder classify↔extract; full-text+smart classify; schema-driven extract; flip `_cb` steps |
| `core/services/reprocessing_service.py` | enforce classify-before-extract for backfill; optional combined process |
| `core/models/metadata.py` | fix stale `document_category` comment |
| `frontend/src/components/files/EntityFields.tsx` | **NEW** — adaptive field renderer |
| `frontend/src/components/files/FileTable.tsx` | use EntityFields in DetailRow; fix badge category values/colors |
| `frontend/src/types/api.ts` | (optional) typed entity shapes per category |
| `CLAUDE.md` | update SSE step order (classify now before entities); processing_versions new values |

---

## 7. Build sequence

1. **Schemas first** — `entity_schemas.py` with all 10 Pydantic models + registry. Pure, unit-testable.
2. **Classify upgrade** — full-text + smart + per-category blurbs. Verify accuracy on a labeled sample (the xlsx is the oracle).
3. **Extract rewrite** — schema-driven `with_structured_output`. Verify every field present, nested types intact, no fabrication.
4. **Reorder ingest** — flip steps + `_cb` events; run one upload end-to-end per category.
5. **Reprocessing** — version bump + classify-before-extract ordering.
6. **Frontend** — `EntityFields.tsx`, wire into DetailRow, fix badge.
7. **Backfill** — run reprocess on corpus when satisfied.

---

## 8. Open questions (must resolve before/early in build)

- **O1 — Project Management (PMO) fields:** ⛔ BLOCKED. User will supply exact fields. PMO falls back to `Other` schema until provided.
- **O2 — Data Asset fields:** ✅ RESOLVED — keep only `source_system`, `target_system`.
- **O3 — billing_type / process enums:** enforce as strict enum (reject other values) or free string with suggested values? (Recommend: `Optional[Literal[...]]` for billing_type; free string for `process`.)

---

## 9. Risks

- **gpt-4 cost/latency** on every upload (classify + extract both smart). Acceptable per D5; watch throughput on bulk backfill.
- **Classifier drift** — if a doc is mis-categorized, extraction runs the wrong schema. Mitigation: full-text + smart + tight blurbs (D1), and `Other` fallback is safe (generic fields).
- **`with_structured_output` model support** — requires the Azure gpt-4 deployment to support function/tool calling. Verify the configured `AZURE_OPENAI_CHAT_DEPLOYMENT_SMART` supports it before building extract.
- **Schema migration** — old docs carry old keys until reprocessed; UI must tolerate unknown/legacy keys (the generic renderer does).

---

## The Assignment

Before writing code: confirm **O1 (PMO fields)** and **O2 (Data Asset fields)** so all 10 schemas are fully specified — the schema registry is the foundation everything else derives from. Then build in the §7 order, schemas first.
