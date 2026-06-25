# Anonymization Benchmark Script Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a command-line benchmark that measures the anonymization pipeline on a single document — entity discovery + redaction vs three PII "judges" (Opus reference, gpt-4, gpt-3.5) — and emits a tab-separated report with recall-based accuracy.

**Architecture:** A `benchmarks/` package with a thin CLI entry (`benchmark_anonymization.py`) backed by focused modules under `benchmarks/lib/` (bootstrap, extraction, detection, judges, matching, report). All logic functions take their heavy dependencies (LLM clients, anonymizer) as parameters so they can be unit-tested with fakes. The script reuses the app's real classes (`MultiFormatProcessor`, `AnonymizationServiceV2`, `EntityDetectionPipeline`) and never touches Azure Storage or Search.

**Tech Stack:** Python 3.12, langchain-openai (Azure OpenAI), spaCy `en_core_web_lg`, rapidfuzz, python-dotenv, pytest.

## Global Constraints

- Run everything with the project venv: `.venv/Scripts/python` (Windows). All commands below assume cwd = repo root `C:\Github\Compass\sikich_llm-main`.
- Work happens on the existing branch `anonymization_testing`. Commit only benchmark/plan files with explicit `git add <path>` — never `git add -A` (the rest of the codebase is intentionally untracked).
- Never instantiate Azure Storage or Azure Search clients. OpenAI is the only Azure service used.
- Ground truth = the Opus judgment (fed in as JSON). Accuracy metric = **recall** = `matched / containing`, computed only over entity-type fields `PERSON, ORG, EMAIL, PHONE, DATE, ADDRESS`. Financial/percentage values are excluded from the recall denominator and reconciled separately against redaction stats.
- Fuzzy matching threshold = **85** (rapidfuzz `token_set_ratio` on normalized strings).
- Output is tab-separated (TSV), sections separated by blank lines, each section prefixed with a `# TITLE` line.
- Entry point must run as `python benchmarks/benchmark_anonymization.py ...`; it inserts the repo root onto `sys.path` so `core.*` imports resolve.
- Commit message style: lowercase `type: subject` (e.g. `feat:`, `test:`, `chore:`), matching the existing repo commit. Co-author trailer: `Co-Authored-By: Claude Sonnet 4.6 <noreply@anthropic.com>`.

---

## File Structure

```
benchmarks/
├── __init__.py                     # makes benchmarks importable
├── benchmark_anonymization.py      # CLI: argparse, two-pass orchestration, sys.path shim
├── .gitignore                      # ignore sample_docs/* and out/*
├── sample_docs/.gitkeep            # drop test files here (contents gitignored)
├── out/.gitkeep                    # generated artifacts (contents gitignored)
├── lib/
│   ├── __init__.py
│   ├── matching.py                 # normalize(), best_score(), is_match(), compute_recall(), ENTITY_TYPES
│   ├── judges.py                   # JUDGE_PROMPT, parse_judge_json(), load_opus_judge(), run_openai_judge()
│   ├── report.py                   # render_report()
│   ├── bootstrap.py                # build_llm_clients(), build_anonymizer(), build_file_processor()
│   ├── extraction.py               # extract_text()
│   └── detection.py                # to_field(), run_system_detection(), run_redaction(), survival_check()
└── tests/
    ├── __init__.py
    ├── test_matching.py
    ├── test_judges.py
    ├── test_report.py
    ├── test_bootstrap.py
    └── test_detection.py
```

**Shared data shape:** a "field" is a dict `{"value": str, "type": str}` (matching, judges, report all use this). System-detected entities (`{"name","label","source_type","confidence"}` from `discover_entities`) are converted to fields with `to_field()` which also carries `confidence` and `source`.

---

### Task 1: Scaffolding + matching module

**Files:**
- Create: `benchmarks/__init__.py`, `benchmarks/lib/__init__.py`, `benchmarks/tests/__init__.py`
- Create: `benchmarks/.gitignore`, `benchmarks/sample_docs/.gitkeep`, `benchmarks/out/.gitkeep`
- Create: `benchmarks/lib/matching.py`
- Test: `benchmarks/tests/test_matching.py`

**Interfaces:**
- Consumes: nothing.
- Produces:
  - `ENTITY_TYPES: tuple[str, ...]` = `("PERSON","ORG","EMAIL","PHONE","DATE","ADDRESS")`
  - `FINANCIAL_TYPES: tuple[str, ...]` = `("FINANCIAL","PERCENTAGE")`
  - `normalize(value: str) -> str`
  - `best_score(a: str, b: str) -> float` (0–100)
  - `is_match(value: str, candidates: list[str], threshold: float = 85) -> tuple[bool, float]`
  - `compute_recall(containing: list[dict], discovered: list[dict], threshold: float = 85) -> dict` returning `{"matched": int, "total": int, "pct": float | None, "missed": list[dict], "hits": list[dict]}`. `total` counts only `ENTITY_TYPES` items in `containing`; `pct` is `None` when `total == 0`.

- [ ] **Step 1: Install pytest into the venv and create package skeleton**

Run:
```bash
.venv/Scripts/python -m pip install pytest
```
Expected: installs pytest successfully (prints `Successfully installed pytest-...`).

Create the empty package files:
- `benchmarks/__init__.py` → empty
- `benchmarks/lib/__init__.py` → empty
- `benchmarks/tests/__init__.py` → empty
- `benchmarks/sample_docs/.gitkeep` → empty
- `benchmarks/out/.gitkeep` → empty

Create `benchmarks/.gitignore`:
```
# Ignore working artifacts, keep folder structure
sample_docs/*
!sample_docs/.gitkeep
out/*
!out/.gitkeep
```

- [ ] **Step 2: Write the failing test**

Create `benchmarks/tests/test_matching.py`:
```python
from benchmarks.lib import matching as m


def test_normalize_lowercases_strips_and_collapses():
    assert m.normalize("  Acme   Corporation, Inc.  ") == "acme corporation, inc"


def test_best_score_identical_is_100():
    assert m.best_score("Acme Corp", "Acme Corp") == 100


def test_best_score_subset_is_high():
    # token_set_ratio treats "Acme" as a subset of "Acme Corporation Inc"
    assert m.best_score("Acme", "Acme Corporation Inc") >= 85


def test_is_match_finds_close_candidate():
    matched, score = m.is_match("Acme Corp", ["totally other", "ACME  CORP"], threshold=85)
    assert matched is True
    assert score >= 85


def test_is_match_returns_false_when_no_candidate_close():
    matched, score = m.is_match("Acme Corp", ["unrelated"], threshold=85)
    assert matched is False


def test_compute_recall_excludes_financial_types():
    containing = [
        {"value": "Acme Corp", "type": "ORG"},
        {"value": "Jane Doe", "type": "PERSON"},
        {"value": "$1,000,000", "type": "FINANCIAL"},
    ]
    discovered = [{"value": "ACME CORP", "type": "ORG"}]
    result = m.compute_recall(containing, discovered)
    assert result["total"] == 2          # financial excluded
    assert result["matched"] == 1        # only Acme matched
    assert result["pct"] == 50.0
    assert {"value": "Jane Doe", "type": "PERSON"} in result["missed"]


def test_compute_recall_pct_none_when_no_entity_fields():
    result = m.compute_recall([{"value": "$5", "type": "FINANCIAL"}], [])
    assert result["total"] == 0
    assert result["pct"] is None
```

- [ ] **Step 3: Run test to verify it fails**

Run: `.venv/Scripts/python -m pytest benchmarks/tests/test_matching.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'benchmarks.lib.matching'`.

- [ ] **Step 4: Write minimal implementation**

Create `benchmarks/lib/matching.py`:
```python
"""Normalization, fuzzy matching, and recall computation for the benchmark."""

import re
import string
from rapidfuzz import fuzz

ENTITY_TYPES = ("PERSON", "ORG", "EMAIL", "PHONE", "DATE", "ADDRESS")
FINANCIAL_TYPES = ("FINANCIAL", "PERCENTAGE")

_PUNCT = string.punctuation + " "


def normalize(value: str) -> str:
    """Lowercase, collapse whitespace, strip surrounding punctuation."""
    v = (value or "").lower().strip()
    v = re.sub(r"\s+", " ", v)
    v = v.strip(_PUNCT)
    return v


def best_score(a: str, b: str) -> float:
    """Fuzzy similarity (0-100) between two values after normalization."""
    return fuzz.token_set_ratio(normalize(a), normalize(b))


def is_match(value: str, candidates: list, threshold: float = 85) -> tuple:
    """Return (matched, best_score) for value against a list of candidate strings."""
    best = 0.0
    for cand in candidates:
        score = best_score(value, cand)
        if score > best:
            best = score
    return (best >= threshold, best)


def compute_recall(containing: list, discovered: list, threshold: float = 85) -> dict:
    """Recall of discovered fields against containing (ground-truth) fields.

    Only ENTITY_TYPES fields count toward the denominator.
    """
    targets = [f for f in containing if f.get("type") in ENTITY_TYPES]
    discovered_values = [f.get("value", "") for f in discovered]

    hits, missed = [], []
    for field in targets:
        matched, _ = is_match(field.get("value", ""), discovered_values, threshold)
        (hits if matched else missed).append(field)

    total = len(targets)
    matched_count = len(hits)
    pct = round(matched_count / total * 100, 1) if total else None
    return {"matched": matched_count, "total": total, "pct": pct,
            "missed": missed, "hits": hits}
```

- [ ] **Step 5: Run test to verify it passes**

Run: `.venv/Scripts/python -m pytest benchmarks/tests/test_matching.py -v`
Expected: PASS (7 passed).

- [ ] **Step 6: Commit**

```bash
git add benchmarks/__init__.py benchmarks/lib/__init__.py benchmarks/tests/__init__.py benchmarks/.gitignore benchmarks/sample_docs/.gitkeep benchmarks/out/.gitkeep benchmarks/lib/matching.py benchmarks/tests/test_matching.py
git commit -m "feat: add benchmark scaffolding and matching module

Co-Authored-By: Claude Sonnet 4.6 <noreply@anthropic.com>"
```

---

### Task 2: Judges module

**Files:**
- Create: `benchmarks/lib/judges.py`
- Test: `benchmarks/tests/test_judges.py`

**Interfaces:**
- Consumes: nothing from earlier tasks.
- Produces:
  - `JUDGE_PROMPT: str` — instruction text that asks for a JSON array of `{"value","type"}`.
  - `parse_judge_json(text: str) -> list[dict]` — extracts the first `[...]` block, parses it, returns normalized `[{"value","type"}]`; returns `[]` on any failure.
  - `load_opus_judge(path: str) -> list[dict]` — reads a JSON file (array of `{"value","type"}`), validates, returns normalized list; raises `ValueError` with a clear message on malformed input.
  - `run_openai_judge(text: str, llm, max_chars: int = 30000) -> list[dict]` — builds the prompt over `text[:max_chars]`, calls `llm.invoke(prompt)`, parses `.content`. `llm` is any object with `.invoke(str) -> obj_with_.content`.

- [ ] **Step 1: Write the failing test**

Create `benchmarks/tests/test_judges.py`:
```python
import json
import pytest
from benchmarks.lib import judges


class _FakeResp:
    def __init__(self, content):
        self.content = content


class _FakeLLM:
    def __init__(self, content):
        self._content = content
        self.last_prompt = None

    def invoke(self, prompt):
        self.last_prompt = prompt
        return _FakeResp(self._content)


def test_parse_judge_json_extracts_array():
    text = 'Sure! Here:\n[{"value": "Acme", "type": "ORG"}]\nDone.'
    out = judges.parse_judge_json(text)
    assert out == [{"value": "Acme", "type": "ORG"}]


def test_parse_judge_json_returns_empty_on_garbage():
    assert judges.parse_judge_json("no json here") == []


def test_parse_judge_json_skips_items_missing_value():
    text = '[{"type": "ORG"}, {"value": "Bob", "type": "PERSON"}]'
    assert judges.parse_judge_json(text) == [{"value": "Bob", "type": "PERSON"}]


def test_load_opus_judge_reads_file(tmp_path):
    p = tmp_path / "opus.json"
    p.write_text(json.dumps([{"value": "Jane Doe", "type": "PERSON"}]), encoding="utf-8")
    out = judges.load_opus_judge(str(p))
    assert out == [{"value": "Jane Doe", "type": "PERSON"}]


def test_load_opus_judge_raises_on_malformed(tmp_path):
    p = tmp_path / "bad.json"
    p.write_text("{ not valid", encoding="utf-8")
    with pytest.raises(ValueError):
        judges.load_opus_judge(str(p))


def test_run_openai_judge_caps_text_and_parses():
    llm = _FakeLLM('[{"value": "Acme", "type": "ORG"}]')
    out = judges.run_openai_judge("X" * 50000, llm, max_chars=100)
    assert out == [{"value": "Acme", "type": "ORG"}]
    # prompt should contain only the capped slice of the document
    assert llm.last_prompt.count("X") == 100
```

- [ ] **Step 2: Run test to verify it fails**

Run: `.venv/Scripts/python -m pytest benchmarks/tests/test_judges.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'benchmarks.lib.judges'`.

- [ ] **Step 3: Write minimal implementation**

Create `benchmarks/lib/judges.py`:
```python
"""PII judge: OpenAI-model judging, JSON parsing, and Opus-judgment loading."""

import json

ALLOWED_TYPES = {"PERSON", "ORG", "EMAIL", "PHONE", "DATE", "ADDRESS",
                 "FINANCIAL", "PERCENTAGE"}

JUDGE_PROMPT = (
    "You are a privacy auditor. List every piece of personally identifiable or "
    "sensitive information (PII) that appears in the document below.\n"
    "Include: person names, organization/company names, email addresses, phone "
    "numbers, dates, physical addresses, financial amounts, and percentages.\n\n"
    "Return ONLY a JSON array. Each item is an object with exactly two keys:\n"
    '  "value": the exact text as it appears in the document\n'
    '  "type":  one of PERSON, ORG, EMAIL, PHONE, DATE, ADDRESS, FINANCIAL, PERCENTAGE\n'
    "If there is no PII, return [].\n\n"
    "Document:\n"
    "{document}\n\n"
    "JSON array:"
)


def _normalize_items(raw) -> list:
    """Keep only well-formed {value, type} dicts; uppercase the type."""
    out = []
    if not isinstance(raw, list):
        return out
    for item in raw:
        if not isinstance(item, dict):
            continue
        value = item.get("value")
        if not isinstance(value, str) or not value.strip():
            continue
        ftype = str(item.get("type", "")).upper().strip()
        if ftype not in ALLOWED_TYPES:
            ftype = "OTHER"
        out.append({"value": value.strip(), "type": ftype})
    return out


def parse_judge_json(text: str) -> list:
    """Extract and parse the first JSON array from an LLM response."""
    if not text:
        return []
    start = text.find("[")
    end = text.rfind("]")
    if start < 0 or end <= start:
        return []
    try:
        raw = json.loads(text[start:end + 1])
    except (json.JSONDecodeError, TypeError):
        return []
    return _normalize_items(raw)


def load_opus_judge(path: str) -> list:
    """Load and validate an Opus judgment JSON file."""
    try:
        with open(path, "r", encoding="utf-8") as fh:
            raw = json.load(fh)
    except FileNotFoundError:
        raise ValueError(f"Opus judge file not found: {path}")
    except json.JSONDecodeError as e:
        raise ValueError(f"Opus judge file is not valid JSON ({path}): {e}")
    items = _normalize_items(raw)
    if not items:
        raise ValueError(
            f"Opus judge file {path} contained no valid {{value, type}} items."
        )
    return items


def run_openai_judge(text: str, llm, max_chars: int = 30000) -> list:
    """Run a judge LLM over (capped) document text and parse its PII list."""
    prompt = JUDGE_PROMPT.format(document=(text or "")[:max_chars])
    response = llm.invoke(prompt)
    content = getattr(response, "content", str(response))
    return parse_judge_json(content)
```

Note: the `OTHER` type means `parse_judge_json` never drops items for an unknown type — but `test_parse_judge_json_skips_items_missing_value` still passes because items without a `value` are dropped. Allowed-type items round-trip unchanged.

- [ ] **Step 4: Run test to verify it passes**

Run: `.venv/Scripts/python -m pytest benchmarks/tests/test_judges.py -v`
Expected: PASS (6 passed).

- [ ] **Step 5: Commit**

```bash
git add benchmarks/lib/judges.py benchmarks/tests/test_judges.py
git commit -m "feat: add PII judge module (prompt, parsing, opus loader)

Co-Authored-By: Claude Sonnet 4.6 <noreply@anthropic.com>"
```

---

### Task 3: Report renderer

**Files:**
- Create: `benchmarks/lib/report.py`
- Test: `benchmarks/tests/test_report.py`

**Interfaces:**
- Consumes: nothing.
- Produces:
  - `render_report(sections: list[dict]) -> str` where each section is `{"title": str, "header": list[str], "rows": list[list]}`. Output: for each section a `# TITLE` line, a tab-joined header line, then tab-joined data rows; sections separated by one blank line. All cell values are stringified; `None` renders as empty string.

- [ ] **Step 1: Write the failing test**

Create `benchmarks/tests/test_report.py`:
```python
from benchmarks.lib import report


def test_render_report_formats_sections_tsv():
    sections = [
        {"title": "META", "header": ["key", "value"],
         "rows": [["file", "a.pdf"], ["chars", 1234]]},
        {"title": "SUMMARY", "header": ["File Name", "Recall %"],
         "rows": [["a.pdf", 50.0]]},
    ]
    out = report.render_report(sections)
    lines = out.split("\n")
    assert lines[0] == "# META"
    assert lines[1] == "key\tvalue"
    assert lines[2] == "file\ta.pdf"
    assert lines[3] == "chars\t1234"
    assert lines[4] == ""            # blank line between sections
    assert lines[5] == "# SUMMARY"
    assert lines[6] == "File Name\tRecall %"
    assert lines[7] == "a.pdf\t50.0"


def test_render_report_none_renders_empty():
    sections = [{"title": "X", "header": ["a", "b"], "rows": [[None, 1]]}]
    out = report.render_report(sections)
    assert "\t1" in out          # None -> "" , so line is "\t1"
```

- [ ] **Step 2: Run test to verify it fails**

Run: `.venv/Scripts/python -m pytest benchmarks/tests/test_report.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'benchmarks.lib.report'`.

- [ ] **Step 3: Write minimal implementation**

Create `benchmarks/lib/report.py`:
```python
"""Tab-separated report renderer for the anonymization benchmark."""


def _cell(value) -> str:
    return "" if value is None else str(value)


def _row(values) -> str:
    return "\t".join(_cell(v) for v in values)


def render_report(sections: list) -> str:
    """Render a list of {title, header, rows} sections as TSV text."""
    blocks = []
    for sec in sections:
        lines = [f"# {sec['title']}", _row(sec["header"])]
        for r in sec["rows"]:
            lines.append(_row(r))
        blocks.append("\n".join(lines))
    return "\n\n".join(blocks)
```

- [ ] **Step 4: Run test to verify it passes**

Run: `.venv/Scripts/python -m pytest benchmarks/tests/test_report.py -v`
Expected: PASS (2 passed).

- [ ] **Step 5: Commit**

```bash
git add benchmarks/lib/report.py benchmarks/tests/test_report.py
git commit -m "feat: add TSV report renderer

Co-Authored-By: Claude Sonnet 4.6 <noreply@anthropic.com>"
```

---

### Task 4: Bootstrap module

**Files:**
- Create: `benchmarks/lib/bootstrap.py`
- Test: `benchmarks/tests/test_bootstrap.py`

**Interfaces:**
- Consumes: nothing from earlier tasks. Uses `core.config.Settings`, `core.llm.LLMProvider`, `langchain_openai.AzureChatOpenAI`, `core.processing.entity_detector.EntityDetectionPipeline`, `core.processing.anonymizer_v2.AnonymizationServiceV2`, `core.processing.file_processor.MultiFormatProcessor`.
- Produces:
  - `build_llm_clients() -> tuple[smart_llm, fast_llm]` — tries `Settings()` → `LLMProvider`; on `ValueError` (validation failure) falls back to constructing two `AzureChatOpenAI` clients from `AZURE_OPENAI_*` env vars only.
  - `build_anonymizer(spacy_model: str = "en_core_web_lg") -> AnonymizationServiceV2`
  - `build_file_processor() -> MultiFormatProcessor`

- [ ] **Step 1: Write the failing test**

Create `benchmarks/tests/test_bootstrap.py`:
```python
import builtins
import benchmarks.lib.bootstrap as bootstrap


def test_build_llm_clients_falls_back_when_settings_invalid(monkeypatch):
    # Settings() raises (missing Azure Search/Storage) -> use direct fallback.
    def boom():
        raise ValueError("Missing required environment variables")
    monkeypatch.setattr(bootstrap, "Settings", boom)

    created = []

    class FakeAzureChatOpenAI:
        def __init__(self, **kwargs):
            created.append(kwargs)

    monkeypatch.setattr(bootstrap, "AzureChatOpenAI", FakeAzureChatOpenAI)
    monkeypatch.setenv("AZURE_OPENAI_ENDPOINT", "https://x.openai.azure.com")
    monkeypatch.setenv("AZURE_OPENAI_API_KEY", "key")
    monkeypatch.setenv("AZURE_OPENAI_CHAT_DEPLOYMENT_SMART", "gpt-4")
    monkeypatch.setenv("AZURE_OPENAI_CHAT_DEPLOYMENT_FAST", "gpt-35-turbo")

    smart, fast = bootstrap.build_llm_clients()
    assert isinstance(smart, FakeAzureChatOpenAI)
    assert isinstance(fast, FakeAzureChatOpenAI)
    assert created[0]["azure_deployment"] == "gpt-4"
    assert created[1]["azure_deployment"] == "gpt-35-turbo"


def test_build_llm_clients_uses_settings_when_valid(monkeypatch):
    class FakeProvider:
        def __init__(self, settings):
            pass
        def get_llm(self, kind):
            return f"llm-{kind}"

    monkeypatch.setattr(bootstrap, "Settings", lambda: object())
    monkeypatch.setattr(bootstrap, "LLMProvider", FakeProvider)

    smart, fast = bootstrap.build_llm_clients()
    assert smart == "llm-smart"
    assert fast == "llm-fast"
```

- [ ] **Step 2: Run test to verify it fails**

Run: `.venv/Scripts/python -m pytest benchmarks/tests/test_bootstrap.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'benchmarks.lib.bootstrap'`.

- [ ] **Step 3: Write minimal implementation**

Create `benchmarks/lib/bootstrap.py`:
```python
"""Standalone bootstrap: build LLM clients + pipeline objects without Azure Storage/Search."""

import os

from dotenv import load_dotenv
from langchain_openai import AzureChatOpenAI

from core.config import Settings
from core.llm import LLMProvider
from core.processing.entity_detector import EntityDetectionPipeline
from core.processing.anonymizer_v2 import AnonymizationServiceV2
from core.processing.file_processor import MultiFormatProcessor

_API_VERSION = "2024-02-01"


def build_llm_clients():
    """Return (smart_llm, fast_llm).

    Prefer the app's Settings + LLMProvider. If Settings validation fails
    (e.g. Azure Search/Storage vars absent), fall back to building the two
    Azure OpenAI chat clients directly from AZURE_OPENAI_* only.
    """
    load_dotenv()
    try:
        settings = Settings()
        provider = LLMProvider(settings)
        return provider.get_llm("smart"), provider.get_llm("fast")
    except ValueError:
        endpoint = os.getenv("AZURE_OPENAI_ENDPOINT")
        api_key = os.getenv("AZURE_OPENAI_API_KEY")
        smart_dep = os.getenv("AZURE_OPENAI_CHAT_DEPLOYMENT_SMART", "gpt-4")
        fast_dep = os.getenv("AZURE_OPENAI_CHAT_DEPLOYMENT_FAST", "gpt-35-turbo")
        if not endpoint or not api_key:
            raise ValueError(
                "AZURE_OPENAI_ENDPOINT and AZURE_OPENAI_API_KEY are required."
            )
        smart = AzureChatOpenAI(
            azure_deployment=smart_dep, api_version=_API_VERSION,
            azure_endpoint=endpoint, api_key=api_key, temperature=0,
        )
        fast = AzureChatOpenAI(
            azure_deployment=fast_dep, api_version=_API_VERSION,
            azure_endpoint=endpoint, api_key=api_key, temperature=0,
        )
        return smart, fast


def build_anonymizer(spacy_model: str = "en_core_web_lg") -> AnonymizationServiceV2:
    pipeline = EntityDetectionPipeline(spacy_model=spacy_model)
    return AnonymizationServiceV2(pipeline=pipeline)


def build_file_processor() -> MultiFormatProcessor:
    return MultiFormatProcessor()
```

- [ ] **Step 4: Run test to verify it passes**

Run: `.venv/Scripts/python -m pytest benchmarks/tests/test_bootstrap.py -v`
Expected: PASS (2 passed).

- [ ] **Step 5: Commit**

```bash
git add benchmarks/lib/bootstrap.py benchmarks/tests/test_bootstrap.py
git commit -m "feat: add standalone bootstrap for LLM and pipeline objects

Co-Authored-By: Claude Sonnet 4.6 <noreply@anthropic.com>"
```

---

### Task 5: Detection + extraction modules

**Files:**
- Create: `benchmarks/lib/detection.py`
- Create: `benchmarks/lib/extraction.py`
- Test: `benchmarks/tests/test_detection.py`

**Interfaces:**
- Consumes: nothing from earlier tasks at import time (functions take objects as params).
- Produces (`detection.py`):
  - `to_field(entity: dict) -> dict` — converts `{"name","label","source_type","confidence"}` → `{"value","type","confidence","source"}`.
  - `run_system_detection(text: str, anonymizer, fast_llm, use_llm_extraction: bool) -> list[dict]` — calls `anonymizer.discover_entities(text, llm=fast_llm, use_llm_extraction=...)` and maps each via `to_field`.
  - `run_redaction(text: str, fields: list[dict], anonymizer) -> tuple[str, dict]` — calls `anonymizer.redact_text(text, approved_names=[{"name","label"}...])`, returning `(redacted_text, stats)`.
  - `survival_check(fields: list[dict], redacted_text: str) -> list[dict]` — for each field returns `{"value","type","survived"}` where `survived` is `True` if `normalize(value)` still appears in `normalize(redacted_text)`.
- Produces (`extraction.py`):
  - `extract_text(file_path: str, file_processor) -> str` — detects file type, calls `file_processor.load_document`, joins page contents with `"\n"`.

- [ ] **Step 1: Write the failing test**

Create `benchmarks/tests/test_detection.py`:
```python
from benchmarks.lib import detection


class _FakeAnonymizer:
    def __init__(self):
        self.discover_args = None
        self.redact_args = None

    def discover_entities(self, text, llm=None, use_llm_extraction=False):
        self.discover_args = {"text": text, "llm": llm,
                              "use_llm_extraction": use_llm_extraction}
        return [{"name": "Acme Corp", "label": "ORG",
                 "source_type": "ner", "confidence": 0.9}]

    def redact_text(self, text, approved_names=None, mapper=None):
        self.redact_args = {"text": text, "approved_names": approved_names}
        return ("[ENTITY_001] did things", {"exact_matches": 1, "fuzzy_matches": 0,
                "financial_values_redacted": 0, "total_redactions": 1})


def test_to_field_maps_keys():
    out = detection.to_field({"name": "Bob", "label": "PERSON",
                              "source_type": "ner", "confidence": 0.8})
    assert out == {"value": "Bob", "type": "PERSON",
                   "confidence": 0.8, "source": "ner"}


def test_run_system_detection_passes_flags_and_maps():
    anon = _FakeAnonymizer()
    fields = detection.run_system_detection("Acme Corp did things", anon,
                                            fast_llm="LLM", use_llm_extraction=True)
    assert anon.discover_args["use_llm_extraction"] is True
    assert anon.discover_args["llm"] == "LLM"
    assert fields == [{"value": "Acme Corp", "type": "ORG",
                       "confidence": 0.9, "source": "ner"}]


def test_run_redaction_builds_approved_names():
    anon = _FakeAnonymizer()
    fields = [{"value": "Acme Corp", "type": "ORG", "confidence": 0.9, "source": "ner"}]
    redacted, stats = detection.run_redaction("Acme Corp did things", fields, anon)
    assert anon.redact_args["approved_names"] == [{"name": "Acme Corp", "label": "ORG"}]
    assert stats["total_redactions"] == 1
    assert "[ENTITY_001]" in redacted


def test_survival_check_flags_leaks():
    fields = [{"value": "Acme Corp", "type": "ORG"},
              {"value": "Jane Doe", "type": "PERSON"}]
    redacted = "[ENTITY_001] worked with Jane Doe yesterday"
    out = detection.survival_check(fields, redacted)
    survived = {f["value"]: f["survived"] for f in out}
    assert survived["Acme Corp"] is False
    assert survived["Jane Doe"] is True
```

- [ ] **Step 2: Run test to verify it fails**

Run: `.venv/Scripts/python -m pytest benchmarks/tests/test_detection.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'benchmarks.lib.detection'`.

- [ ] **Step 3: Write minimal implementation**

Create `benchmarks/lib/detection.py`:
```python
"""System-side detection, redaction, and leak (survival) checks for the benchmark."""

from benchmarks.lib.matching import normalize


def to_field(entity: dict) -> dict:
    """Convert a discover_entities() dict to a benchmark field dict."""
    return {
        "value": entity.get("name", ""),
        "type": entity.get("label", ""),
        "confidence": entity.get("confidence"),
        "source": entity.get("source_type"),
    }


def run_system_detection(text: str, anonymizer, fast_llm, use_llm_extraction: bool) -> list:
    """Run the app's entity discovery and map results to benchmark fields."""
    entities = anonymizer.discover_entities(
        text, llm=fast_llm, use_llm_extraction=use_llm_extraction,
    )
    return [to_field(e) for e in entities]


def run_redaction(text: str, fields: list, anonymizer) -> tuple:
    """Redact text using detected fields as the approved entity list."""
    approved = [{"name": f["value"], "label": f.get("type", "ORG")} for f in fields]
    redacted, stats = anonymizer.redact_text(text, approved_names=approved)
    return redacted, stats


def survival_check(fields: list, redacted_text: str) -> list:
    """Flag detected fields whose value still appears in the redacted text."""
    haystack = normalize(redacted_text)
    out = []
    for f in fields:
        needle = normalize(f["value"])
        survived = bool(needle) and needle in haystack
        out.append({"value": f["value"], "type": f.get("type", ""),
                    "survived": survived})
    return out
```

Create `benchmarks/lib/extraction.py`:
```python
"""Document text extraction using the app's MultiFormatProcessor."""


def extract_text(file_path: str, file_processor) -> str:
    """Load a document and return its concatenated page text."""
    file_type = file_processor.detect_file_type(file_path)
    documents = file_processor.load_document(file_path, file_type)
    return "\n".join(doc.page_content for doc in documents)
```

- [ ] **Step 4: Run test to verify it passes**

Run: `.venv/Scripts/python -m pytest benchmarks/tests/test_detection.py -v`
Expected: PASS (4 passed).

- [ ] **Step 5: Run the whole benchmark test suite**

Run: `.venv/Scripts/python -m pytest benchmarks/tests/ -v`
Expected: PASS (all tests from Tasks 1–5 green).

- [ ] **Step 6: Commit**

```bash
git add benchmarks/lib/detection.py benchmarks/lib/extraction.py benchmarks/tests/test_detection.py
git commit -m "feat: add detection, redaction, survival, and extraction helpers

Co-Authored-By: Claude Sonnet 4.6 <noreply@anthropic.com>"
```

---

### Task 6: CLI entry point + two-pass orchestration

**Files:**
- Create: `benchmarks/benchmark_anonymization.py`

**Interfaces:**
- Consumes: `benchmarks.lib.bootstrap` (`build_llm_clients`, `build_anonymizer`, `build_file_processor`), `benchmarks.lib.extraction.extract_text`, `benchmarks.lib.detection` (`run_system_detection`, `run_redaction`, `survival_check`), `benchmarks.lib.judges` (`JUDGE_PROMPT`, `run_openai_judge`, `load_opus_judge`), `benchmarks.lib.matching.compute_recall`, `benchmarks.lib.report.render_report`.
- Produces: a runnable CLI. No importable interface relied on by later tasks.

This task has no unit test (it is I/O + orchestration). It is verified by the manual runs in Step 2–4.

- [ ] **Step 1: Write the CLI module**

Create `benchmarks/benchmark_anonymization.py`:
```python
"""Anonymization benchmark CLI.

Pass 1 (extract):  python benchmarks/benchmark_anonymization.py --file F --emit-text
Pass 2 (full run): python benchmarks/benchmark_anonymization.py --file F --opus-judge out/F.opus.json
"""

import argparse
import os
import sys

# Make repo root importable so `core.*` and `benchmarks.*` resolve when this
# file is run as a script (sys.path[0] would otherwise be benchmarks/).
_REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)

from benchmarks.lib import bootstrap, extraction, detection, judges, matching, report

_OUT_DIR = os.path.join(_REPO_ROOT, "benchmarks", "out")


def _stem(path: str) -> str:
    return os.path.splitext(os.path.basename(path))[0]


def _emit_text(file_path: str) -> None:
    os.makedirs(_OUT_DIR, exist_ok=True)
    fp = bootstrap.build_file_processor()
    text = extraction.extract_text(file_path, fp)

    stem = _stem(file_path)
    text_path = os.path.join(_OUT_DIR, f"{stem}.text.txt")
    prompt_path = os.path.join(_OUT_DIR, f"{stem}.opus_prompt.txt")
    opus_path = os.path.join(_OUT_DIR, f"{stem}.opus.json")

    with open(text_path, "w", encoding="utf-8") as fh:
        fh.write(text)
    with open(prompt_path, "w", encoding="utf-8") as fh:
        fh.write(judges.JUDGE_PROMPT.format(document="<see " + text_path + ">"))

    print(f"Extracted {len(text)} chars -> {text_path}")
    print(f"Judge prompt written       -> {prompt_path}")
    print("Next: have Opus judge the text and save the JSON array to:")
    print(f"  {opus_path}")
    print("Then re-run with:")
    print(f"  python benchmarks/benchmark_anonymization.py --file {file_path} "
          f"--opus-judge {opus_path}")


def _fields_str(fields: list) -> str:
    return "; ".join(f["value"] for f in fields)


def _full_run(args) -> None:
    fp = bootstrap.build_file_processor()
    text = extraction.extract_text(args.file, fp)
    truncated = len(text) > args.max_chars

    opus = judges.load_opus_judge(args.opus_judge)
    smart, fast = bootstrap.build_llm_clients()
    anonymizer = bootstrap.build_anonymizer()

    # System detection (off / on) + redaction
    modes = {"off": False, "on": True} if args.detect == "both" \
        else {args.detect: args.detect == "on"}
    detected = {name: detection.run_system_detection(text, anonymizer, fast, flag)
                for name, flag in modes.items()}
    redaction = {name: detection.run_redaction(text, detected[name], anonymizer)
                 for name in detected}

    # OpenAI judges
    gpt4 = judges.run_openai_judge(text, smart, args.max_chars) \
        if args.judge in ("gpt4", "both") else []
    gpt35 = judges.run_openai_judge(text, fast, args.max_chars) \
        if args.judge in ("gpt35", "both") else []

    # Recall of system detection (detect=on preferred, else the single mode run)
    primary = "on" if "on" in detected else next(iter(detected))
    sys_recall = matching.compute_recall(opus, detected[primary])

    sections = _build_sections(args.file, text, truncated, detected, redaction,
                               opus, gpt4, gpt35, primary, sys_recall)
    output = report.render_report(sections)

    if args.out:
        with open(args.out, "w", encoding="utf-8") as fh:
            fh.write(output)
        print(f"Report written to {args.out}")
    else:
        print(output)


def _build_sections(file_path, text, truncated, detected, redaction,
                    opus, gpt4, gpt35, primary, sys_recall) -> list:
    entity_types = matching.ENTITY_TYPES
    fin_types = matching.FINANCIAL_TYPES

    # SUMMARY
    summary = {
        "title": "SUMMARY",
        "header": ["File Name", "List of Containing Fields",
                   "List of Discovered Fields", "Recall %"],
        "rows": [[
            os.path.basename(file_path),
            _fields_str([f for f in opus if f["type"] in entity_types]),
            _fields_str(detected[primary]),
            "N/A" if sys_recall["pct"] is None else sys_recall["pct"],
        ]],
    }

    meta = {
        "title": "META",
        "header": ["key", "value"],
        "rows": [
            ["file", file_path],
            ["chars", len(text)],
            ["truncated_for_judges", truncated],
            ["detect_modes", ",".join(detected.keys())],
            ["primary_detect_mode", primary],
        ],
    }

    containing = {
        "title": "CONTAINING FIELDS (Opus ref)",
        "header": ["value", "type"],
        "rows": [[f["value"], f["type"]] for f in opus],
    }

    discovered_rows = []
    for mode, fields in detected.items():
        for f in fields:
            discovered_rows.append([f["value"], f["type"], f.get("confidence"),
                                    f.get("source"), mode])
    discovered = {
        "title": "DISCOVERED FIELDS (system)",
        "header": ["entity", "type", "confidence", "source", "detect_mode"],
        "rows": discovered_rows,
    }

    def judge_recall(fields):
        r = matching.compute_recall(opus, fields)
        return "N/A" if r["pct"] is None else r["pct"]

    judge_cmp = {
        "title": "JUDGE COMPARISON",
        "header": ["judge", "count", "recall_vs_opus"],
        "rows": [
            ["opus", len(opus), 100.0],
            ["gpt4", len(gpt4), judge_recall(gpt4)],
            ["gpt35", len(gpt35), judge_recall(gpt35)],
        ],
    }

    gpt4_vals = [f["value"] for f in gpt4]
    gpt35_vals = [f["value"] for f in gpt35]
    off_vals = [f["value"] for f in detected.get("off", [])]
    on_vals = [f["value"] for f in detected.get("on", [])]
    recall_rows = []
    for f in opus:
        if f["type"] not in entity_types:
            continue
        m_on, score = matching.is_match(f["value"], on_vals) if on_vals else (False, 0.0)
        m_off, _ = matching.is_match(f["value"], off_vals) if off_vals else (False, 0.0)
        m_g4, _ = matching.is_match(f["value"], gpt4_vals) if gpt4_vals else (False, 0.0)
        m_g35, _ = matching.is_match(f["value"], gpt35_vals) if gpt35_vals else (False, 0.0)
        recall_rows.append([f["value"], f["type"],
                            "Y" if m_off else "N", "Y" if m_on else "N",
                            "Y" if m_g4 else "N", "Y" if m_g35 else "N", round(score, 1)])
    recall_detail = {
        "title": "RECALL DETAIL",
        "header": ["value", "type", "detected_off", "detected_on",
                   "gpt4", "gpt35", "best_match_score"],
        "rows": recall_rows,
    }

    opus_vals = [f["value"] for f in opus]
    fp_rows = []
    for f in detected[primary]:
        matched, _ = matching.is_match(f["value"], opus_vals) if opus_vals else (False, 0.0)
        if not matched:
            fp_rows.append([f["value"], f["type"]])
    false_pos = {
        "title": "POTENTIAL FALSE POSITIVES",
        "header": ["entity", "type"],
        "rows": fp_rows,
    }

    opus_fin = sum(1 for f in opus if f["type"] in fin_types)
    redact_rows = []
    for mode, (_, stats) in redaction.items():
        redact_rows.append([mode, stats["exact_matches"], stats["fuzzy_matches"],
                            stats["financial_values_redacted"],
                            stats["total_redactions"], opus_fin])
    redact_stats = {
        "title": "REDACTION STATS",
        "header": ["detect_mode", "exact", "fuzzy", "financial_redacted",
                   "total", "opus_financial_count"],
        "rows": redact_rows,
    }

    redacted_primary, _ = redaction[primary]
    surv_rows = [[s["value"], s["type"], "Y" if s["survived"] else "N"]
                 for s in detection.survival_check(detected[primary], redacted_primary)]
    survival = {
        "title": "SURVIVAL CHECK",
        "header": ["entity", "type", "survived_in_redacted"],
        "rows": surv_rows,
    }

    return [summary, meta, containing, discovered, judge_cmp,
            recall_detail, false_pos, redact_stats, survival]


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Anonymization pipeline benchmark.")
    parser.add_argument("--file", required=True, help="Path to the document.")
    parser.add_argument("--emit-text", action="store_true",
                        help="Pass 1: extract text + prompt for the Opus judge, then exit.")
    parser.add_argument("--opus-judge", help="Path to the Opus judgment JSON (Pass 2).")
    parser.add_argument("--detect", choices=["off", "on", "both"], default="both")
    parser.add_argument("--judge", choices=["gpt4", "gpt35", "both"], default="both")
    parser.add_argument("--max-chars", type=int, default=30000)
    parser.add_argument("--out", help="Write the TSV report here (default: stdout).")
    args = parser.parse_args(argv)

    if not os.path.exists(args.file):
        print(f"ERROR: file not found: {args.file}", file=sys.stderr)
        return 2

    if args.emit_text:
        _emit_text(args.file)
        return 0

    if not args.opus_judge:
        print("ERROR: --opus-judge is required for a full run (or use --emit-text "
              "first).", file=sys.stderr)
        return 2

    _full_run(args)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
```

- [ ] **Step 2: Verify the CLI argument errors work (no Azure needed)**

Run: `.venv/Scripts/python benchmarks/benchmark_anonymization.py --file does_not_exist.pdf`
Expected: prints `ERROR: file not found: does_not_exist.pdf` and exits non-zero.

- [ ] **Step 3: Verify Pass 1 (text extraction) on a tiny sample**

Create a tiny text fixture and emit:
```bash
printf 'Acme Corporation signed with Jane Doe (jane@acme.com) for $1,000,000 on 2024-01-15.' > benchmarks/sample_docs/smoke.txt
.venv/Scripts/python benchmarks/benchmark_anonymization.py --file benchmarks/sample_docs/smoke.txt --emit-text
```
Expected: prints `Extracted ... chars -> benchmarks/out/smoke.text.txt` and writes `benchmarks/out/smoke.text.txt` containing the sentence.

- [ ] **Step 4: Confirm the full suite still passes**

Run: `.venv/Scripts/python -m pytest benchmarks/tests/ -v`
Expected: PASS (all green).

- [ ] **Step 5: Commit**

```bash
git add benchmarks/benchmark_anonymization.py
git commit -m "feat: add anonymization benchmark CLI with two-pass workflow

Co-Authored-By: Claude Sonnet 4.6 <noreply@anthropic.com>"
```

---

### Task 7: End-to-end manual run (requires Azure OpenAI access)

**Files:** none (operational verification only).

This task confirms the whole flow against live Azure OpenAI using the `smoke.txt` fixture from Task 6. It is manual because it needs network + credentials and produces non-deterministic LLM output.

- [ ] **Step 1: Pass 1 — extract text (already done for smoke.txt, re-run to be sure)**

Run: `.venv/Scripts/python benchmarks/benchmark_anonymization.py --file benchmarks/sample_docs/smoke.txt --emit-text`
Expected: `benchmarks/out/smoke.text.txt` exists and contains the sentence.

- [ ] **Step 2: Opus judges in-session**

The implementing agent reads `benchmarks/out/smoke.text.txt`, applies the PII prompt, and writes `benchmarks/out/smoke.opus.json`, for example:
```json
[
  {"value": "Acme Corporation", "type": "ORG"},
  {"value": "Jane Doe", "type": "PERSON"},
  {"value": "jane@acme.com", "type": "EMAIL"},
  {"value": "$1,000,000", "type": "FINANCIAL"},
  {"value": "2024-01-15", "type": "DATE"}
]
```

- [ ] **Step 3: Pass 2 — full benchmark run**

Run:
```bash
.venv/Scripts/python benchmarks/benchmark_anonymization.py --file benchmarks/sample_docs/smoke.txt --opus-judge benchmarks/out/smoke.opus.json --out benchmarks/out/smoke.report.tsv
```
Expected: `benchmarks/out/smoke.report.tsv` is written. Open it and confirm:
- A `# SUMMARY` section with columns `File Name`, `List of Containing Fields`, `List of Discovered Fields`, `Recall %`.
- `# CONTAINING FIELDS (Opus ref)` lists the 5 items above.
- `# JUDGE COMPARISON` shows `opus` recall 100.0 and numeric/`N/A` recall for `gpt4`/`gpt35`.
- `# REDACTION STATS` shows a non-zero `financial_redacted` (the `$1,000,000`) and `opus_financial_count` = 1.
- `# SURVIVAL CHECK` shows `N` (not surviving) for entities that were redacted.

- [ ] **Step 4: Sanity-check the financial reconciliation**

Confirm in the report that `$1,000,000` does NOT appear in the `RECALL DETAIL` rows (financial type excluded from recall) but IS reflected in `REDACTION STATS.financial_redacted`. This validates the §9 financial handling.

There is no commit for this task (no files change; `out/` artifacts are gitignored).

---

## Notes for the implementer

- If `.venv/Scripts/python` does not exist on your machine, use the project's documented venv activation (`source .venv/bin/activate` per CLAUDE.md) and call `python` directly.
- The spaCy model `en_core_web_lg` is already installed in `.venv`. If a clean environment is missing it, install with `.venv/Scripts/python -m spacy download en_core_web_lg`.
- Tasks 1–6 are fully offline (no Azure calls) thanks to dependency injection with fakes. Only Task 7 needs live Azure OpenAI.
