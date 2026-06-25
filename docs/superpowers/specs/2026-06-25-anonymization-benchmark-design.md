# Anonymization Benchmarking Script — Design

**Date:** 2026-06-25
**Status:** Approved (pending spec review)

## 1. Purpose

Provide a lightweight, command-line way to inspect and quantify how the anonymization
pipeline performs on a given document — without going through the UI. Today it is hard to
see what was detected, what was redacted, and what was missed. This script makes that
observable and measurable.

It reuses the application's real classes (same parser, same detection pipeline, same
redactor) so the measurement reflects production behavior, not a reimplementation.

## 2. Scope

**In scope**
- A `benchmarks/` folder with a `sample_docs/` subfolder and a single CLI script.
- One document per run (no batch processing).
- Entity discovery, redaction, three independent "judge" references, and a TSV report.

**Out of scope**
- Azure Storage and Azure AI Search (never connected to).
- Any UI, API endpoint, or persistent storage of results.
- Batch / directory runs (each file is run individually; rows pasted into a spreadsheet).

## 3. Folder layout

```
benchmarks/
├── sample_docs/                  # drop PDF / DOCX / TXT test files here
├── out/                          # generated text dumps, opus.json, TSV reports
└── benchmark_anonymization.py    # single CLI script
```

`out/` is created on demand. Sample docs and generated outputs are working artifacts.

## 4. Judges and ground truth

Three independent judges produce a "what PII is in this document" reference list:

| Judge | Model | How it is produced |
|-------|-------|--------------------|
| Opus  | Claude Opus 4.8 (me) | Produced in-session, fed to the script as a JSON file |
| gpt-4 | `AZURE_OPENAI_CHAT_DEPLOYMENT_SMART` | Called by the script via Azure OpenAI |
| gpt-3.5 | `AZURE_OPENAI_CHAT_DEPLOYMENT_FAST` | Called by the script via Azure OpenAI |

**Ground truth = the Opus judgment.** "List of Containing Fields" in the report is the
Opus list. The gpt-4 and gpt-3.5 judges are *also* scored against Opus, so the report shows
how the cheaper OpenAI models compare to the Opus reference.

A Python script cannot "be" the agent, so Opus is fed in via a JSON file (see two-pass
workflow below). No Anthropic API key or SDK is added.

## 5. Two-pass workflow

**Pass 1 — extract text for the Opus judge:**

```
python benchmarks/benchmark_anonymization.py --file sample_docs/my_doc.pdf --emit-text
```

- Extracts text using the app parser.
- Writes `benchmarks/out/<stem>.text.txt` (the extracted text).
- Writes `benchmarks/out/<stem>.opus_prompt.txt` (the exact PII prompt to apply).
- Prints instructions: have Opus judge the text and save the result to
  `benchmarks/out/<stem>.opus.json`.

**Between passes — Opus (the agent) judges in-session:**

The agent reads `<stem>.text.txt`, applies the PII prompt, and writes
`benchmarks/out/<stem>.opus.json` with this shape:

```json
[
  {"value": "Acme Corporation", "type": "ORG"},
  {"value": "jane@acme.com", "type": "EMAIL"}
]
```

Allowed `type` values: `PERSON`, `ORG`, `EMAIL`, `PHONE`, `DATE`, `ADDRESS`,
`FINANCIAL`, `PERCENTAGE`.

**Pass 2 — full benchmark run:**

```
python benchmarks/benchmark_anonymization.py --file sample_docs/my_doc.pdf \
    --opus-judge benchmarks/out/my_doc.opus.json
```

- Re-extracts text from the same file.
- Runs system detection twice (`use_llm_extraction=False` and `=True`).
- Runs redaction on each detection set.
- Runs the gpt-4 and gpt-3.5 judges.
- Compares everything against the Opus reference.
- Writes the TSV report (stdout by default, or `--out report.tsv`).

## 6. CLI flags

| Flag | Default | Meaning |
|------|---------|---------|
| `--file` | (required) | Path to the input document (relative to cwd or `benchmarks/`). |
| `--emit-text` | off | Pass 1 mode: extract text + prompt and exit. |
| `--opus-judge PATH` | none | Path to the Opus judgment JSON. Required for Pass 2 accuracy. |
| `--detect {off,on,both}` | `both` | Which `use_llm_extraction` setting(s) to run for system detection. |
| `--judge {gpt4,gpt35,both}` | `both` | Which OpenAI judges to run (Opus is always the reference if provided). |
| `--max-chars N` | `30000` | Cap on text sent to the OpenAI judges (truncation flagged in report). |
| `--out PATH` | stdout | Where to write the TSV report. |

## 7. Pipeline detail (reused classes)

1. **Load text** — `MultiFormatProcessor.load_document(path, file_type)`, joining page
   content. `file_type` derived via `detect_file_type(filename)`.
2. **System detection** — `AnonymizationServiceV2.discover_entities(text, llm=fast, use_llm_extraction=...)`.
   Returns dicts of `{name, label, source_type, confidence}`. Run for each `--detect` mode.
3. **Redaction** — `AnonymizationServiceV2.redact_text(text, approved=<detected entities>)`.
   The detected entities are passed in as the "approved" list. Returns redacted text +
   stats `{exact_matches, fuzzy_matches, financial_values_redacted, total_redactions}`.
4. **OpenAI judges** — a PII-listing prompt (returns JSON `[{value, type}]`) invoked on the
   smart and fast models, on text capped at `--max-chars`.
5. **Comparison** — fuzzy + normalized matching.

## 8. Matching logic

Normalize each value: lowercase, strip surrounding punctuation, collapse internal
whitespace. Match two values when `rapidfuzz` similarity ≥ **85** (same threshold family as
the redactor's `FUZZY_THRESHOLD`). A "containing" field counts as discovered/found by a
source if any item in that source matches it.

## 9. Financial handling

`discover_entities` never emits financial values or percentages — those are caught only by
the regex in the redaction layer (`_redact_financial`). Therefore:

- **Recall % is computed only over entity-type fields**: `PERSON`, `ORG`, `EMAIL`, `PHONE`,
  `DATE`, `ADDRESS`. Financial/percentage items are excluded from the recall denominator so
  the system is not falsely penalized.
- Financials are reconciled **separately**: count of `FINANCIAL`/`PERCENTAGE` items in the
  Opus reference vs `financial_values_redacted` from the redaction stats.

## 10. Accuracy metric

**Recall** = `matched_containing_fields / total_containing_fields` (entity-type only),
expressed as a percentage. This directly answers "what fraction of the real PII did the
system find?". Computed for system detection (per detect mode), and also for the gpt-4 and
gpt-3.5 judges against the Opus reference. Opus is 100% by definition.

## 11. Report layout (TSV)

Tab-separated so it pastes directly into a spreadsheet. Sections separated by blank lines
and a header line per section.

**Summary row** (the primary spreadsheet line):

```
File Name <TAB> List of Containing Fields <TAB> List of Discovered Fields <TAB> Recall %
```

`List of Containing Fields` = Opus reference values (semicolon-joined).
`List of Discovered Fields` = system-detected values (semicolon-joined; detect=on set).
`Recall %` = system detection recall vs Opus, computed on the **detect=on** set
(entity-type fields only), to stay consistent with the Discovered Fields column.

**Detail sections:**

- **META** — file, char count, truncation flag, models used, timestamp.
- **CONTAINING FIELDS (Opus ref)** — `value`, `type`.
- **DISCOVERED FIELDS (system)** — `entity`, `type`, `confidence`, `source`, `detect_mode`.
- **JUDGE COMPARISON** — per judge (Opus / gpt-4 / gpt-3.5): `count`, `recall_vs_opus`.
- **RECALL DETAIL** — per containing field: `value`, `type`, `detected_off`, `detected_on`,
  `gpt4`, `gpt35`, `best_match_score`. Rows with `N` reveal the misses.
- **POTENTIAL FALSE POSITIVES** — detected entities that no judge (incl. Opus) confirmed.
- **REDACTION STATS** — `exact_matches`, `fuzzy_matches`, `financial_values_redacted`,
  `total_redactions` (per detect mode) + Opus financial count for reconciliation.
- **SURVIVAL CHECK** — each detected entity: `entity`, `survived_in_redacted` (Y = leak).

## 12. Bootstrap (the OpenAI-only constraint)

`Settings._validate()` hard-requires Azure Search + Storage env vars and raises if any are
missing. The script must run with only `AZURE_OPENAI_*` configured. Strategy:

1. Load `.env` (via `python-dotenv` if available; otherwise rely on the ambient env).
2. Try `Settings()` → `LLMProvider`; use `get_llm("smart")` and `get_llm("fast")`.
3. On `ValueError` from validation, fall back to constructing `AzureChatOpenAI` (smart +
   fast) directly from the `AZURE_OPENAI_*` variables.

No Azure Storage or Search client is ever instantiated either way.

## 13. Dependencies and assumptions

- Reuses `rapidfuzz` (already a redactor dependency).
- Requires the spaCy model `en_core_web_lg` (used by `EntityDetectionPipeline`). Must be
  installed; the script should fail with a clear message if it is missing.
- May use `python-dotenv` for `.env` loading; confirm during planning whether it is already
  a project dependency before adding it.
- Internet/Azure OpenAI access is required for the gpt-4 / gpt-3.5 judges and for the fast
  model used in system detection's LLM verification.

## 14. Error handling

- Missing file → clear error, exit non-zero.
- Unsupported file type → clear error listing supported formats.
- spaCy model missing → clear install instruction.
- Pass 2 without `--opus-judge` → warn that accuracy cannot be computed; still emit
  detection/redaction sections.
- Malformed `opus.json` → clear parse error pointing at the file.
- OpenAI judge call failure → log a warning, mark that judge's columns as unavailable,
  continue with the rest of the report.

## 15. Open items for planning

- Confirm whether `python-dotenv` is already installed.
- Confirm `MultiFormatProcessor.load_document` exact signature/return for the formats we
  intend to test.
- Decide caching of extracted text between Pass 1 and Pass 2 (re-extract is acceptable for
  simplicity).
