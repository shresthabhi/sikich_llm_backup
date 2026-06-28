# Anonymization Performance Evaluation

How we measure the Sikich Assistant anonymization pipeline's detection quality,
and how to reproduce it.

---

## 1. What is being measured

The evaluation answers one question: **of all the sensitive values that a
document contains, how many does the system actually detect?** (recall), and
**how many things does it flag that aren't sensitive?** (possible false
positives).

It runs the app's *real* detection classes (no mocks):

- `MultiFormatProcessor` — text extraction from the source file
- `EntityDetectionPipeline` / `AnonymizationServiceV2` — spaCy NER (`en_core_web_lg`)
  + structured regex + an LLM-verification step
- the same Azure OpenAI deployments the app uses (`config.env` + `.env`)

For each document it produces three columns:

| Column | What it is |
|---|---|
| **Opus 4.8 reference** | Ground truth — the full set of values that *should* be redacted, hand-judged (see §2). |
| **gpt-4o-mini** | System detection with the **production** LLM verifier (`AZURE_OPENAI_CHAT_DEPLOYMENT_FAST`). |
| **gpt-5-mini** | Same pipeline, LLM-verification step swapped to the newest model — shows the effect of upgrading the verifier. |

**Recall denominator:** only entity types `PERSON, ORG, EMAIL, PHONE, DATE,
ADDRESS` count toward the recall %. `FINANCIAL`, `PERCENTAGE`, and `ID` are
captured in the ground truth and shown in the field lists, but excluded from the
recall score (they are detected by regex, not the part under test). Matching is
fuzzy: `rapidfuzz token_set_ratio` with threshold 85.

---

## 2. The "Opus reference" (ground truth) — important

The reference is **not** an automated API call. It is a human-level judgment
written by hand into a JSON file (`benchmarks/out/<stem>.opus.json`). When we
say "high-effort Opus 4.8," it means the assistant judged the document with
maximum reasoning effort and wrote that file — re-running any script does **not**
change it. To change the reference you must re-judge and rewrite the JSON.

Format:

```json
[
  {"value": "Jane Doe", "type": "PERSON"},
  {"value": "Acme LLC", "type": "ORG"},
  {"value": "$1,200.00", "type": "FINANCIAL"}
]
```

**Judgment rules we applied (keep consistent):**

- Include the parties (people, client/vendor orgs) and engagement-specific
  software/vendors (e.g. Clio, MyCase, SAP, Salesforce). Exclude generic
  commodity product mentions in out-of-scope lists.
- Include money (`FINANCIAL`) and `PERCENTAGE`. Exclude plain counts/quantities
  (e.g. "1,400 invoices") — those are not financial PII.
- Include contract/SOW identifiers as type `ID` (e.g. `2024-SPG-0047`).
- For dates, use the document's **surface form** so fuzzy matching is fair
  (e.g. `14JUN25`, not a normalized "June 14, 2025"). Collapse duplicate
  calendar days that appear in multiple formats.
- Exclude generic role titles ("CFO", "Project Manager") and bare US state
  names — low-identifying.

---

## 3. Scripts involved

| File | Role |
|---|---|
| `benchmarks/build_excel_report.py` | Main report generator. Produces a 4-tab `.xlsx`: CONTAINING FIELDS (Opus 4.8 ref), DISCOVERED FIELDS (gpt-4o-mini), DISCOVERED FIELDS (gpt-5-mini), COMPARISON. |
| `benchmarks/benchmark_anonymization.py` | Original TSV benchmark + `--emit-text` Pass-1 helper. |
| `benchmarks/make_all_type_samples.py` | Generates one fictional document (all PII types) in every supported text format for the multi-format test. |
| `benchmarks/lib/bootstrap.py` | Builds LLM clients + pipeline objects. `load_env()` loads `config.env` then `.env` (needed for deployment names). `build_chat_client()` builds an arbitrary deployment (used for the gpt-5-mini verifier). |
| `benchmarks/lib/{detection,extraction,matching,judges}.py` | Detection run, text extraction, fuzzy matching, ground-truth loading. |

Outputs live in `benchmarks/out/` (gitignored). Multi-format reports live in
`benchmarks/out/all_types_reports/`.

---

## 4. Environment prerequisites

- `.venv` activated; deps installed.
- `config.env` (committed) supplies deployment names:
  `AZURE_OPENAI_CHAT_DEPLOYMENT_FAST=gpt-4o-mini`, etc.
- `.env` supplies secrets: `AZURE_OPENAI_API_KEY`, `AZURE_OPENAI_ENDPOINT`.
- The newest verifier deployment is set in `build_excel_report.py`:
  `_NEW_VERIFY_DEPLOYMENT = "gpt-5-mini"`. gpt-5 models need
  `api_version=2024-12-01-preview` and reject `temperature=0` (handled by
  `build_chat_client`, which leaves temperature unset).

---

## 5. Known environment issue: `unstructured` crashes/hangs

On this Windows machine the `unstructured` native stack is unreliable:

| Format | Loader | Behavior here |
|---|---|---|
| `.txt`, `.md`, `.csv` | `TextLoader` | Works (real system path). |
| `.pdf` | `UnstructuredFileLoader` | **Segfault** (exit 139). |
| `.pptx` | `UnstructuredPowerPointLoader` | **Segfault / native crash**. |
| `.docx` | `UnstructuredWordDocumentLoader` | **Hangs intermittently** (zombie processes). |
| `.xlsx` | `UnstructuredExcelLoader` | Usually works, but shares the unreliable stack. |

A native segfault/hang **cannot** be caught by `try/except`, so the code's
fallbacks don't save it. Root cause looks like a partially-assembled
dependency set (`unstructured-inference`, `onnxruntime`, `pdfminer.six` not
installed).

**In production this is mitigated:** PDFs go through Azure Document
Intelligence first (Stage 1 of `_load_pdf`), bypassing `unstructured` entirely.

**Workaround for the benchmark:** pre-extract the affected formats to a `.txt`
using safe native libraries, then point the report script at the `.txt`:

- PDF → `pypdf` (`PdfReader`)
- DOCX → `python-docx`
- PPTX → `python-pptx`
- XLSX → `openpyxl`

The resulting `.txt` files are written as
`benchmarks/out/<stem>.<ext>.extracted.txt`. `build_excel_report.py` then reads
them via the safe `TextLoader` path. Note this is *not* the exact system
extraction path for those formats — flag that when interpreting results.

---

## 6. How to run an evaluation (future procedure)

### A. Single real document

```bash
# Pass 1 — extract text so you can read it and write the ground truth.
.venv/Scripts/python benchmarks/benchmark_anonymization.py \
    --file benchmarks/sample_docs/MyDoc.pdf --emit-text
# -> benchmarks/out/MyDoc.text.txt  (and a judge prompt)

# If extraction crashed (pdf/pptx/docx), extract manually instead, e.g. PDF:
.venv/Scripts/python -c "from pypdf import PdfReader; \
import pathlib; r=PdfReader('benchmarks/sample_docs/MyDoc.pdf'); \
pathlib.Path('benchmarks/out/MyDoc.text.txt').write_text(\
'\n'.join(p.extract_text() or '' for p in r.pages), encoding='utf-8')"
```

2. **Read `benchmarks/out/MyDoc.text.txt` and hand-write the ground truth**
   into `benchmarks/out/MyDoc.opus.json` following the §2 rules.

3. **Generate the report** (point `--file` at the original document, or at the
   `.extracted.txt` workaround if extraction crashes):

```bash
.venv/Scripts/python benchmarks/build_excel_report.py \
    --file benchmarks/out/MyDoc.text.txt \
    --opus-judge benchmarks/out/MyDoc.opus.json \
    --out benchmarks/out/MyDoc.xlsx
```

4. Open the `.xlsx`. The **COMPARISON** tab has count, accuracy_%_vs_opus,
   recall gaps, and possible false positives for both verifiers.

### B. Multi-format test (same content, every format)

```bash
# 1. Generate the 7 sample files (txt, md, csv, docx, xlsx, pdf, pptx).
.venv/Scripts/python benchmarks/make_all_type_samples.py

# 2. Write ONE shared ground truth for the shared content:
#    benchmarks/out/PK_Testing_AllTypes_VendorOnboarding.opus.json

# 3. Pre-extract the crash-prone formats to .txt (pdf, pptx, docx, xlsx):
#    -> benchmarks/out/<stem>.<ext>.extracted.txt   (pypdf/python-pptx/python-docx/openpyxl)

# 4. Run the report per format into the dedicated folder:
mkdir -p benchmarks/out/all_types_reports
#    txt/md/csv  -> --file the original file in sample_docs
#    docx/xlsx/pdf/pptx -> --file the .extracted.txt workaround
#    --out benchmarks/out/all_types_reports/alltypes_<ext>.xlsx
```

Then compare the COMPARISON tab across the 7 reports.

---

## 7. Interpreting results / caveats

- **LLM verification is non-deterministic.** The gpt-4o-mini and gpt-5-mini
  columns shift a few points between runs. The Opus reference column does not
  (it's static). Run twice if a number looks surprising.
- **Format matters.** Identical content scored 18–73% (gpt-4o-mini) across
  formats in the multi-format test — extraction shape (markdown markup, tables)
  changes detection.
- **Known blind spots observed:** compact/military dates (`09SEP25`, `14JUN25`)
  are essentially never caught; person names are unstable; upgrading the
  verifier (gpt-4o-mini → gpt-5-mini) improves recall in every format but does
  not fix the date-format gap.
- **Counts vs recall:** a higher detection count can mean more false positives,
  not better recall — always read both COMPARISON columns together.
