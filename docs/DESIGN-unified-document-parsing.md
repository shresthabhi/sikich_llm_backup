# Design: Unified Table-Aware Document Parsing (RAG + Entity Extraction + Anonymization)

> Status: DRAFT — architecture approved in office-hours session. Design only, no code yet.
> Companion to [DESIGN-category-specific-entity-extraction.md](DESIGN-category-specific-entity-extraction.md).

---

## 1. Problem

Three pipelines — **RAG chunking**, **entity extraction**, and **anonymization** — all consume the output of one function: `MultiFormatProcessor.load_document()`. Fix that output once, all three improve.

Today only **PDF** is table-aware. Everything else loses table structure:

| Format | Loader | Table output | Markdown? |
|--------|--------|--------------|-----------|
| PDF | Azure Document Intelligence (`prebuilt-layout`, markdown) | HTML→markdown pipe tables | ✅ |
| Word | Unstructured → python-docx fallback | `cell \| cell`, no `\|---\|` separator | ❌ |
| Excel | UnstructuredExcelLoader | raw HTML `<table>` | ❌ |
| PPT | UnstructuredPowerPointLoader | plain text | ❌ |
| Image | Unstructured/OCR | plain text | ❌ |
| txt/md/csv | TextLoader | n/a | partial |

**Root cause:** `SmartChunker._TABLE_RE` ([chunker.py:19](../core/processing/chunker.py:19)) only matches **markdown pipe tables with a `|---|` separator row**. Only the DI loader emits those, and DI is artificially restricted to PDF ([doc_intelligence.py:86](../core/processing/doc_intelligence.py:86)). So Word/Excel/PPT tables get char-split mid-row (RAG retrieves half a table) and fed as garbled HTML/text to entity extraction (rate tables, data maps come back null/partial).

**Key leverage:** Azure DI `prebuilt-layout` already accepts DOCX, XLSX, PPTX, images, and HTML — not just PDF. The code just never calls it for them.

---

## 2. Decisions (locked in office-hours, all recommended options)

| # | Decision | Choice |
|---|----------|--------|
| D1 | Loader strategy | **Route all DI-eligible formats through Document Intelligence** (PDF, DOCX, XLSX*, PPTX, images, HTML). Native loaders become fallbacks. Plain text/md/csv stay native (DI doesn't accept them). |
| D2 | Excel | **Native pandas/openpyxl → markdown table per sheet** (sheet name = `## H2` header). DI fallback only for merged-cell / doc-in-cells layouts that pandas mangles. Cheap, deterministic, handles huge sheets. |
| D3 | Entity extraction | **Table-aware windowing** — detect markdown tables in full text; never split a table across the head+tail truncation boundary. Truncate prose only; keep category-relevant tables (rates, mappings) whole. |
| D4 | Fallback chain | **Tiered: DI → native structured → OCR → raise.** Every tier preserves as much structure as it can. Legacy binaries and DI outages degrade gracefully instead of blocking ingestion. |
| D5 | Parse-once reuse | **DI runs once at ingest; full markdown cached to a blob (`{file_hash}_parsed.md`).** Chunking, classification, entity extraction, and anonymization all read the cached parse — 1 DI call per doc, identical text everywhere. Re-parse only if cache missing. |
| D6 | Legacy binaries | **Pure-python only, no host binaries** (deployment has none). pandas+xlrd for `.xls`; python-docx/python-pptx for ooxml. Legacy `.doc/.ppt` → graceful flag (cannot parse without a host tool). |
| D7 | DI cost guard | **Deferred.** Not a concern at current volume — revisit later. |

\* Excel is the one exception to "all through DI" per D2 — pandas first, DI fallback.

---

## 3. File-format × use-case matrix

The full inventory for a legal/consulting RAG corpus with a wide user base. Routing column reflects D1–D4.

### DI-eligible (→ Document Intelligence, markdown + tables)
| # | Format | Real use case | Route |
|---|--------|---------------|-------|
| 1 | PDF (text) | SOW, MSA, signed contracts | DI |
| 2 | PDF (scanned/image) | faxed/signed contracts | DI (built-in OCR) |
| 3 | DOCX | SOW, proposals, meeting notes (rate tables, deliverable matrices) | DI |
| 4 | PPTX | pitch decks, training material | DI |
| 5 | Images PNG/JPG/JPEG/TIFF/BMP/HEIF | scanned pages, screenshots | DI (OCR) |
| 6 | HTML | exported emails, web content | DI |

### Native structured (→ markdown without DI)
| # | Format | Use case | Route |
|---|--------|----------|-------|
| 7 | XLSX | data maps, rate sheets, project trackers | pandas/openpyxl → markdown per sheet; DI fallback (D2) |
| 8 | XLS (legacy) | old data sheets | pandas (xlrd) → markdown |
| 9 | CSV | data exports | pandas → markdown table |
| 10 | MD | notes already in markdown | as-is |
| 11 | TXT | plain notes, logs | encoding-robust TextLoader (already built) |

### Legacy binary (DI rejects → native/convert tier)
| # | Format | Use case | Route |
|---|--------|----------|-------|
| 12 | DOC (legacy Word) | old contracts | convert (LibreOffice/antiword) → DI/python-docx; flag if unavailable |
| 13 | PPT (legacy PowerPoint) | old decks | convert → DI; flag if unavailable |

### Edge-case scenarios (the "10–20 cases")
| # | Scenario | Handling |
|---|----------|----------|
| 14 | Word with embedded rate/deliverable tables | DI → markdown pipe tables, kept atomic by SmartChunker |
| 15 | Word with embedded images/signatures | DI OCRs embedded images |
| 16 | Excel multi-sheet (each sheet a table) | one markdown table per sheet, sheet name = H2 |
| 17 | Excel merged cells / invoice-in-cells | pandas mangles → DI fallback (D2) |
| 18 | Excel huge (10k+ rows) | pandas markdown; entity extraction caps via table-aware window (D3); chunking splits by row groups |
| 19 | Scanned/photographed low-quality doc | DI OCR; low-confidence flag in metadata |
| 20 | Password-protected / encrypted | all tiers fail → raise with clear reason code |
| 21 | Corrupt / zero-byte | existing `empty_file` reason code |
| 22 | Mixed PDF (text + scanned pages) | DI handles per-page |
| 23 | CSV with ragged columns | pandas tolerant; pad short rows |
| 24 | Very large PDF (DI page/size cap) | split before DI or flag oversize |

---

## 4. Architecture

### 4.1 Unified loader (`file_processor.py`)
Replace per-format ad-hoc loaders with a tiered router that returns **consistent markdown-with-tables** for every format.

```
load_document(path, file_type):
  if file_type in TEXT_NATIVE (txt, md):        return native text loader (as-is)
  if file_type == csv:                          return pandas → markdown table
  if file_type in (xlsx, xls):                  return _load_excel_markdown()  # D2
  if file_type in DI_ELIGIBLE (pdf,docx,pptx,html,image):
      return _load_via_tiers()                  # D4
  else: raise Unsupported
```

`_load_via_tiers(path, file_type)` (D4):
1. **DI tier** — `DocIntelligenceLoader.load(path)` (generalized from `load_pdf`; `prebuilt-layout` accepts all DI-eligible formats). Returns cleaned markdown (existing `_clean_page_content` HTML→markdown converter reused).
2. **Native structured tier** — python-docx (Word), python-pptx (PPT), openpyxl (Excel) — each normalized to markdown pipe tables (reuse `_html_table_to_markdown` / build from cell grid).
3. **OCR tier** — existing `ocr.py` for scanned/image content.
4. **Raise** with a structured reason code if all fail.

### 4.2 Generalize `DocIntelligenceLoader` (`doc_intelligence.py`)
- Rename/extend `load_pdf` → `load(file_path)` (format-agnostic; `prebuilt-layout` is already format-agnostic). Keep a `load_pdf` alias for back-compat.
- Same markdown cleaning, table conversion, metadata stripping already in place.

### 4.3 Excel → markdown (`file_processor._load_excel_markdown`, D2)
- openpyxl/pandas: for each sheet, `df.to_markdown()` (pipe table) prefixed with `## {sheet_name}` so SmartChunker treats each sheet as its own section AND atomic table.
- Detect merged cells / non-rectangular layout → fall back to DI for that file.
- Huge sheets: emit row-group sub-tables so no single chunk exceeds chunk_size while staying valid markdown.

### 4.4 SmartChunker — no change needed
Already table-aware for markdown pipe tables ([chunker.py](../core/processing/chunker.py)). Once every loader emits markdown tables, chunking "just works" for all formats. (Verify `_TABLE_RE` tolerance for tables without a blank line before them.)

### 4.5 Entity extraction — table-aware windowing (D3)
In `_extract_and_save_entities` ([ingest_service.py:885](../core/services/ingest_service.py:885)), replace the blind head+tail char slice with:
- Parse full markdown text into prose-spans and table-spans (reuse `chunker._TABLE_RE`).
- Build the extraction window: include whole tables (never cut mid-table); fill remaining budget with head+tail prose.
- For table-heavy categories (SOW CR rates, Data Asset mappings, Meeting Notes action items) this guarantees the structured source survives to the LLM.

### 4.6 Anonymization — rides the unified loader
`anonymizer_v2.redact_documents` operates on `doc.page_content` per document ([anonymizer_v2.py:245](../core/processing/anonymizer_v2.py:245)). Name redaction is structure-preserving text substitution, so markdown tables survive redaction intact. **No change to the anonymizer itself** — it automatically benefits from cleaner upstream markdown. It reads the cached parse (§4.7) instead of re-invoking DI.

### 4.7 Parse-once blob cache (D5) — the cost + consistency backbone
Today a single document is parsed up to 4× (ingest chunk, classify, entity extract, anonymize). Routing all formats through DI would multiply DI calls 4×. Fix: **parse once at ingest, cache, reuse.**

**Flow:**
1. At ingest, after `load_document()` produces the markdown documents, concatenate and **upload to a blob** `{file_hash}_parsed.md` (alongside the original blob).
2. New helper `_load_parsed_markdown(file_hash, metadata_obj)`:
   - If `{file_hash}_parsed.md` blob exists → download and return it (no DI, no re-parse).
   - Else → call `load_document()` (full tiered parse), cache the result to the blob, return it.
3. Repoint the consumers:
   - `_load_full_document_text` ([ingest_service.py:851](../core/services/ingest_service.py:851)) → use `_load_parsed_markdown`.
   - `_classify_document_type`, `_extract_and_save_entities` → already call `_load_full_document_text`, so they inherit the cache.
   - Anonymization reprocessing → read the cached parse.
4. Store the parsed-blob name on `FileMetadata` (e.g. `parsed_blob_name`) so lookups skip a blob-existence probe.

**Guarantees:**
- **1 DI call per document** (not 4). Backfill jobs reuse the cache too.
- **Identical text across all pipelines** — chunking, classification, extraction, anonymization see the exact same parse. No drift.
- **Nothing breaks** — cache miss falls back to a live parse. Old docs (no cached blob) re-parse once on first reprocess, then cache.
- **Accuracy preserved** — the cache stores the *best* parse (DI markdown with tables), so every consumer gets the high-fidelity version, not a lossy re-read of split chunks.

**Cleanup:** delete `{file_hash}_parsed.md` when the document is deleted (add to the existing blob-cleanup path in FileService delete).

---

## 5. Files to touch

| File | Change |
|------|--------|
| `core/processing/file_processor.py` | tiered router; generalize DI call to all formats; `_load_excel_markdown`; csv→markdown; native loaders emit markdown; legacy `.doc/.ppt` graceful flag |
| `core/processing/doc_intelligence.py` | `load_pdf` → `load` (format-agnostic), keep alias |
| `core/services/ingest_service.py` | parse-once blob cache (`_load_parsed_markdown`, write cache at ingest); repoint `_load_full_document_text`; table-aware windowing in `_extract_and_save_entities` |
| `core/models/metadata.py` | add `parsed_blob_name` field (+ serialize) |
| `core/services/file_service.py` | delete `{file_hash}_parsed.md` on document delete |
| `core/processing/chunker.py` | verify `_TABLE_RE` edge cases (no change expected) |
| `core/orchestrator.py` | inject DI loader for all formats (already injected; just used more) |
| `requirements.txt` | add `tabulate` (for `df.to_markdown`), confirm `python-pptx`, `xlrd` for `.xls` |
| `CLAUDE.md` | update loader routing, parse-once cache, supported-format notes |

---

## 6. Build sequence

1. **Generalize DI loader** — `load()` for any format; unit-test on a DOCX with a table.
2. **Tiered router** in `file_processor` — DI → native → OCR → raise; legacy `.doc/.ppt` graceful flag.
3. **Excel → markdown** (pandas per sheet + merged-cell DI fallback); **CSV → markdown**; confirm txt/md pass-through.
4. **Parse-once blob cache** — write `{file_hash}_parsed.md` at ingest; `_load_parsed_markdown` helper; repoint `_load_full_document_text`; `parsed_blob_name` on metadata; delete-cleanup.
5. **Table-aware windowing** in entity extraction.
6. **Verify chunker** handles the new markdown tables from every format.
7. **Verify anonymization** rides the cached parse unchanged.
8. **Backfill** — reprocess `chunking` + `reclassify_and_extract` so old docs get table-aware re-indexing and re-extraction (and populate the parse cache).

---

## 7. Open questions

- **O1 — Legacy binary (.doc/.ppt):** ✅ RESOLVED — pure-python only, no host binaries (D6). `.xls` via pandas; `.doc/.ppt` flagged with a clear message.
- **O2 — DI cost ceiling:** ✅ RESOLVED — deferred (D7).
- **O3 — Excel huge-sheet row cap:** max rows to feed entity extraction before sampling? (Recommend: cap the table window at N rows with a "[truncated M more rows]" marker so the LLM knows.) — minor, resolve during build.

---

## 8. Risks

- **DI volume/cost** — routing all formats through DI multiplies DI calls. Mitigated by D2 (Excel stays native) and O2 (cost guard).
- **DI latency** — adds a network round-trip per non-Excel upload. Acceptable; ingestion is already async/SSE.
- **Legacy binaries** — `.doc/.xls/.ppt` need conversion; native tier covers `.xls`, `.doc/.ppt` flagged (O1).
- **Markdown table regex brittleness** — every loader must emit tables the chunker's `_TABLE_RE` recognizes. Centralize markdown-table emission in one helper so all loaders are consistent.

---

## The Assignment

Confirm **O1 (legacy .doc/.ppt: flag vs convert)** and **O2 (DI cost guard now vs later)** so the fallback tier and budget posture are pinned. Then build in the §6 order, DI generalization first — it unblocks every downstream pipeline at once.
