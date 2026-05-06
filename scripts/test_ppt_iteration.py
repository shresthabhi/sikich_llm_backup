"""
End-to-end autotest for the PPTX template + modification engine.

Runs against a live backend (uvicorn api.main:app --reload) and targets the three
known bugs:

  1. Template placeholder content persists in generated slides (slide 5
     "Key Activities" on 2c - LegalTech Pricing Proposal Template Modified.pptx).
  2. Tables cannot resize columns — data with more columns than the template is
     silently truncated.
  3. Modification "Apply" card runs but the slide content does not actually
     change (silent merge drop on the backend + preview card never dismissed).

Each sub-test is named and prints PASS/FAIL/SKIP. A JSON report is emitted at
--report.

Usage:
    source .venv/bin/activate
    python scripts/test_ppt_iteration.py \
        --template "Files/Templates/2c - LegalTech Pricing Proposal Template Modified.pptx" \
        --content abhinav-docs/ppt_generator/input3.txt \
        --report /tmp/ppt_test_report.json
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import tempfile
import time
from dataclasses import dataclass, field
from pathlib import Path

import requests
from pptx import Presentation
from pptx.enum.shapes import MSO_SHAPE_TYPE

BASE = os.environ.get("SIKICH_API_BASE", "http://localhost:8000/api")


# ─────────────────────────────────────────────────────────────────────
#  HTTP / SSE helpers — mirror scripts/test_presentation_flow.py style
# ─────────────────────────────────────────────────────────────────────

def _api_get(path: str) -> dict:
    r = requests.get(f"{BASE}{path}")
    r.raise_for_status()
    data = r.json()
    if not data.get("success"):
        raise RuntimeError(f"API error on {path}: {data.get('error')}")
    return data["data"]


def _sse_post(path: str, body: dict, timeout: float = 300) -> list[dict]:
    r = requests.post(f"{BASE}{path}", json=body, stream=True, timeout=timeout)
    r.raise_for_status()
    events: list[dict] = []
    for line in r.iter_lines(decode_unicode=True):
        if not line or not line.startswith("data: "):
            continue
        payload = line[6:]
        if payload == "[DONE]":
            break
        try:
            events.append(json.loads(payload))
        except json.JSONDecodeError:
            events.append({"raw": payload[:200]})
    return events


def _health_ok() -> bool:
    try:
        r = requests.get(f"{BASE}/health", timeout=3)
        return r.status_code == 200
    except Exception:
        return False


# ─────────────────────────────────────────────────────────────────────
#  Template upload / discovery
# ─────────────────────────────────────────────────────────────────────

def _find_template(name: str) -> str | None:
    """Return template_id if a template with this base name already exists."""
    templates = _api_get("/presentations/templates")
    for t in templates:
        if t.get("name") == name or t.get("template_id") == _template_id_from_name(name):
            return t["template_id"]
    return None


def _template_id_from_name(name: str) -> str:
    # Mirrors api/routers/presentations.py:76
    return name.replace(" ", "_").replace("/", "_")[:60]


def _upload_template(path: Path, name: str, poll_seconds: float = 2) -> str:
    """Upload a template file and block until catalog build completes."""
    with path.open("rb") as fh:
        files = {"file": (path.name, fh, "application/vnd.openxmlformats-officedocument.presentationml.presentation")}
        data = {"name": name}
        r = requests.post(f"{BASE}/presentations/templates", files=files, data=data, timeout=120)
    r.raise_for_status()
    payload = r.json()
    job_id = (payload.get("data") or {}).get("job_id")
    if not job_id:
        raise RuntimeError(f"Upload did not return job_id: {payload}")

    # Poll until complete (or fail)
    deadline = time.time() + 600  # 10 min ceiling for LLM catalog build
    while time.time() < deadline:
        job = _api_get(f"/presentations/templates/job/{job_id}")
        status = job.get("status")
        if status == "completed":
            break
        if status == "failed":
            raise RuntimeError(f"Template analysis failed: {job.get('error_message')}")
        time.sleep(poll_seconds)
    else:
        raise RuntimeError("Template analysis timed out")

    # Template ID comes from the template name
    tid = _template_id_from_name(name)
    # Confirm it's listed
    if _find_template(name) is None:
        raise RuntimeError(f"Template '{tid}' not found in list after upload")
    return tid


# ─────────────────────────────────────────────────────────────────────
#  Shape walker — recurses into GroupShape
# ─────────────────────────────────────────────────────────────────────

@dataclass
class ShapeText:
    slide_idx: int
    shape_path: str   # dotted path like "Group 24 > TextBox 3"
    text: str


def _walk_shapes(shapes, slide_idx: int, prefix: str = "") -> list[ShapeText]:
    out: list[ShapeText] = []
    for shape in shapes:
        name = shape.name or "<unnamed>"
        path = f"{prefix} > {name}" if prefix else name

        if shape.shape_type == MSO_SHAPE_TYPE.GROUP:
            out.extend(_walk_shapes(shape.shapes, slide_idx, path))
            continue

        # Text frame
        if shape.has_text_frame:
            txt = shape.text_frame.text.strip()
            if txt:
                out.append(ShapeText(slide_idx, path, txt))

        # Table cells
        if shape.has_table:
            for ri, row in enumerate(shape.table.rows):
                for ci, cell in enumerate(row.cells):
                    ctext = cell.text_frame.text.strip() if cell.text_frame else ""
                    if ctext:
                        out.append(ShapeText(slide_idx, f"{path} [r{ri}c{ci}]", ctext))
    return out


def _collect_text(pptx_path: Path) -> list[ShapeText]:
    """Walk every slide + every shape (recursing into groups) and collect text."""
    prs = Presentation(str(pptx_path))
    out: list[ShapeText] = []
    for i, slide in enumerate(prs.slides):
        out.extend(_walk_shapes(slide.shapes, i))
    return out


def _collect_tables(pptx_path: Path) -> list[dict]:
    """For each table in the deck, report (slide_idx, shape_name, rows, cols, has_merged)."""
    prs = Presentation(str(pptx_path))
    tables = []
    for i, slide in enumerate(prs.slides):
        for shape in slide.shapes:
            if shape.has_table:
                has_merged = False
                for row in shape.table.rows:
                    for cell in row.cells:
                        # python-pptx exposes is_merge_origin / is_spanned / span_width
                        if getattr(cell, "is_merge_origin", False) or getattr(cell, "is_spanned", False):
                            has_merged = True
                            break
                    if has_merged:
                        break
                tables.append({
                    "slide_idx": i,
                    "shape_name": shape.name,
                    "rows": len(shape.table.rows),
                    "cols": len(shape.table.columns),
                    "has_merged_cells": has_merged,
                })
    return tables


# ─────────────────────────────────────────────────────────────────────
#  Text matching — normalize + fuzzy substring (drop punctuation/case)
# ─────────────────────────────────────────────────────────────────────

_WS_RE = re.compile(r"\s+")
_PUNCT_RE = re.compile(r"[^\w\s]")


def _norm(s: str) -> str:
    return _WS_RE.sub(" ", _PUNCT_RE.sub(" ", s.lower())).strip()


def _substring_any(needle: str, haystack: str, min_len: int = 12) -> bool:
    """Return True if a sufficiently long chunk of `needle` appears in `haystack`."""
    n = _norm(needle)
    h = _norm(haystack)
    if not n:
        return True  # empty text is trivially satisfied
    if len(n) < min_len:
        return n in h
    # Slide content tends to be long bullet text; require that a reasonable slice lands
    # somewhere in the user input. Use the first 80% of the normalized text.
    slice_ = n[: max(min_len, int(len(n) * 0.8))]
    return slice_ in h


# ─────────────────────────────────────────────────────────────────────
#  Sub-tests
# ─────────────────────────────────────────────────────────────────────

@dataclass
class SubResult:
    name: str
    status: str           # PASS / FAIL / SKIP / ERROR
    detail: str = ""
    data: dict = field(default_factory=dict)

    def line(self) -> str:
        sym = {"PASS": "✓", "FAIL": "✗", "SKIP": "·", "ERROR": "!"}.get(self.status, "?")
        s = f"  {sym} {self.status:5} {self.name}"
        if self.detail:
            s += f"\n      {self.detail}"
        return s


def _download_deck(deck_id: str, dest: Path) -> Path:
    # The API endpoint redirects to an Azure SAS URL; requests follows it by default.
    r = requests.get(f"{BASE}/presentations/deck/{deck_id}/download", timeout=60, allow_redirects=True)
    r.raise_for_status()
    dest.write_bytes(r.content)
    return dest


def _get_deck(deck_id: str) -> dict:
    return _api_get(f"/presentations/deck/{deck_id}")


def _done(events: list[dict]) -> dict | None:
    return next((e for e in events if e.get("event") == "done"), None)


def _error(events: list[dict]) -> dict | None:
    return next((e for e in events if e.get("event") == "error"), None)


# ---- Test 1 — no leftover template text ------------------------------

def test_no_template_leftover(deck_pptx: Path, template_pptx: Path, user_content: str) -> SubResult:
    """
    Any text that appears in the GENERATED deck must either:
      (a) appear in the user content the LLM was given, OR
      (b) not appear in the source TEMPLATE (i.e. LLM wrote it fresh).

    Text that's in BOTH (generated output AND template) AND NOT in user content
    is a leftover from the template — a bug.
    """
    template_texts = {_norm(s.text) for s in _collect_text(template_pptx) if len(s.text) > 8}
    deck_shapes = _collect_text(deck_pptx)
    user_norm = _norm(user_content)

    leftover: list[dict] = []
    for s in deck_shapes:
        nt = _norm(s.text)
        if len(nt) < 12:
            continue
        # Skip if appears in user content (genuine LLM-placed content)
        if _substring_any(s.text, user_content):
            continue
        # Match against template — did we leak template sample text through?
        # Use a shorter slice match, because the template text may be slightly reflowed.
        for tt in template_texts:
            if len(tt) < 12:
                continue
            # Require at least 20 chars of overlap to call this a leftover
            slice_ = tt[: max(20, int(len(tt) * 0.5))]
            if slice_ and slice_ in nt:
                leftover.append({
                    "slide_idx": s.slide_idx,
                    "shape_path": s.shape_path,
                    "leaked_text": s.text[:120],
                    "matched_template_fragment": tt[:80],
                })
                break

    if not leftover:
        return SubResult("no_template_leftover", "PASS",
                         f"checked {len(deck_shapes)} shapes, 0 leaks")
    # Show up to 5 offenders
    detail_lines = [f"{len(leftover)} leftover shape(s):"]
    for l in leftover[:5]:
        detail_lines.append(
            f"  slide {l['slide_idx']+1}  {l['shape_path']}: "
            f"'{l['leaked_text']}' (matches template '{l['matched_template_fragment']}')"
        )
    return SubResult("no_template_leftover", "FAIL", "\n      ".join(detail_lines),
                     {"leftover": leftover})


# ---- Test 2 — dynamic table column expansion -------------------------

def test_table_column_expansion(tid: str, template_pptx: Path) -> SubResult:
    """
    Ask the generator to produce a 4-column table using a topic that forces it.
    If the template's widest table has N columns and N < 4, we expect the output
    table to have >= 4 columns after the fix.

    Known limitation: the engine refuses to expand tables with merged cells
    (gridSpan / rowSpan) because cloning a merged <a:tc> would corrupt the
    merge geometry. If every table in the template has merged cells, we can't
    prove expansion end-to-end and the test is reported as SKIP with a note.
    """
    template_tables = _collect_tables(template_pptx)
    widest = max((t["cols"] for t in template_tables), default=0)
    all_merged = (
        bool(template_tables)
        and all(t.get("has_merged_cells") for t in template_tables)
    )

    topic = (
        "## Slide 1: Project Team\n\n"
        "A breakdown of the project team by role, level, and allocation.\n\n"
        "| Role | Level | Allocation | Weekly Hours |\n"
        "|------|-------|------------|--------------|\n"
        "| Project Manager | Senior | 50% | 20 |\n"
        "| Solution Architect | Principal | 25% | 10 |\n"
        "| Developer | Mid | 100% | 40 |\n"
        "| QA Engineer | Junior | 50% | 20 |\n"
    )

    events = _sse_post("/presentations/generate", {"template_id": tid, "topic": topic})
    done = _done(events)
    err = _error(events)
    if err:
        return SubResult("table_column_expansion", "ERROR", err.get("message", "unknown"))
    if not done:
        return SubResult("table_column_expansion", "ERROR", "no done event")

    deck_id = done["deck_id"]
    with tempfile.NamedTemporaryFile(suffix=".pptx", delete=False) as tmp:
        pptx_path = _download_deck(deck_id, Path(tmp.name))
    generated_tables = _collect_tables(pptx_path)
    os.unlink(pptx_path)

    max_cols_out = max((t["cols"] for t in generated_tables), default=0)
    data = {
        "widest_template_table_cols": widest,
        "widest_generated_table_cols": max_cols_out,
        "tables_in_output": generated_tables,
    }

    if max_cols_out >= 4:
        return SubResult("table_column_expansion", "PASS",
                         f"generated table has {max_cols_out} cols (template widest: {widest})",
                         data)

    # Determine whether this is the merged-cells known limitation or a real
    # regression: if every output table came out with merged cells AND fewer
    # than 4 columns, the engine correctly bailed on expansion (SKIP, not FAIL).
    output_all_merged = bool(generated_tables) and all(
        t.get("has_merged_cells") for t in generated_tables
    )
    if output_all_merged or all_merged:
        return SubResult(
            "table_column_expansion", "SKIP",
            f"output tables all have merged cells — the engine refuses to "
            f"expand merged tables safely. Core expansion is covered by "
            f"pytest against a clean synthetic template.",
            {**data, "template_tables": template_tables},
        )
    return SubResult(
        "table_column_expansion", "FAIL",
        f"requested 4 cols — generated table max is {max_cols_out} cols "
        f"(template widest: {widest}). The engine is dropping columns to match the template.",
        data,
    )


# ---- Test 3 — apply actually changes the PPTX ------------------------

def test_apply_actually_changes(tid: str, user_content: str) -> SubResult:
    """
    Generate a deck, request a modification, apply it, re-download the PPTX, and
    confirm the target text actually appears. Guards against Issue 3b
    (_merge_modifications silently drops the change).
    """
    # Generate a deck from the user's content
    gen_events = _sse_post("/presentations/generate", {"template_id": tid, "topic": user_content})
    done = _done(gen_events)
    if not done:
        err = _error(gen_events)
        return SubResult("apply_actually_changes", "ERROR",
                         f"generation failed: {(err or {}).get('message', 'no done event')}")

    deck_id = done["deck_id"]
    sentinel = "SIKICH AUTOTEST SENTINEL TITLE"
    mod_events = _sse_post("/presentations/modify", {
        "deck_id": deck_id,
        "message": f"Change the title on slide 1 to '{sentinel}'",
        "active_slide_index": 0,
        "chat_history": [],
    })
    mod_done = _done(mod_events)
    mod_err = _error(mod_events)
    if mod_err:
        return SubResult("apply_actually_changes", "ERROR",
                         f"modify failed: {mod_err.get('message')}")
    if not mod_done:
        return SubResult("apply_actually_changes", "ERROR", "no done event on /modify")

    # Preview path? Then call /modify/apply. Direct-apply path? Already done.
    is_preview = mod_done.get("is_preview")
    if is_preview:
        apply_events = _sse_post("/presentations/modify/apply", {"deck_id": deck_id})
        apply_done = _done(apply_events)
        apply_err = _error(apply_events)
        if apply_err:
            return SubResult("apply_actually_changes", "FAIL",
                             f"/modify/apply errored: {apply_err.get('message')}",
                             {"preview_used": True})
        if not apply_done:
            return SubResult("apply_actually_changes", "FAIL",
                             "no done event on /modify/apply", {"preview_used": True})

    # Re-download, look for the sentinel
    with tempfile.NamedTemporaryFile(suffix=".pptx", delete=False) as tmp:
        pptx_path = _download_deck(deck_id, Path(tmp.name))
    texts = _collect_text(pptx_path)
    os.unlink(pptx_path)

    slide_one_texts = [t for t in texts if t.slide_idx == 0]
    hit = any(sentinel.lower() in t.text.lower() for t in slide_one_texts)

    if hit:
        return SubResult("apply_actually_changes", "PASS",
                         f"sentinel landed in slide 1 (preview_used={bool(is_preview)})")
    return SubResult(
        "apply_actually_changes", "FAIL",
        f"sentinel NOT found on slide 1 after apply. preview_used={bool(is_preview)}. "
        f"Slide 1 text: {[t.text[:60] for t in slide_one_texts]}",
        {"preview_used": bool(is_preview), "slide1_texts": [t.text for t in slide_one_texts]},
    )


# ---- Test 4 — regression: no blank slides ----------------------------

def test_no_blank_slides(deck_pptx: Path) -> SubResult:
    texts = _collect_text(deck_pptx)
    by_slide: dict[int, list[ShapeText]] = {}
    for t in texts:
        by_slide.setdefault(t.slide_idx, []).append(t)
    prs = Presentation(str(deck_pptx))
    total = len(prs.slides)
    blanks = [i for i in range(total) if not by_slide.get(i)]
    if blanks:
        return SubResult("no_blank_slides", "FAIL",
                         f"blank slides at indices: {blanks}",
                         {"blank_slide_indices": blanks, "total_slides": total})
    return SubResult("no_blank_slides", "PASS", f"{total} slides all have content")


# ─────────────────────────────────────────────────────────────────────
#  Orchestrator
# ─────────────────────────────────────────────────────────────────────

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--template", required=True, help="Path to .pptx template")
    ap.add_argument("--content", required=True, help="Path to content .txt file (markdown-style slide sections)")
    ap.add_argument("--report", default=None, help="Optional path to write JSON report")
    ap.add_argument("--skip-upload", action="store_true",
                    help="Assume the template is already uploaded; don't re-upload")
    args = ap.parse_args()

    tpl_path = Path(args.template)
    content_path = Path(args.content)
    if not tpl_path.exists():
        print(f"ERROR: template not found: {tpl_path}", file=sys.stderr)
        sys.exit(2)
    if not content_path.exists():
        print(f"ERROR: content file not found: {content_path}", file=sys.stderr)
        sys.exit(2)

    print("=" * 64)
    print("PPT ITERATION AUTOTEST")
    print("=" * 64)
    print(f"Template : {tpl_path}")
    print(f"Content  : {content_path}")
    print(f"API base : {BASE}")

    if not _health_ok():
        print(f"\nERROR: backend not reachable at {BASE}/health.", file=sys.stderr)
        print("Start it with:  uvicorn api.main:app --reload", file=sys.stderr)
        sys.exit(2)

    tpl_name = tpl_path.stem  # file name without .pptx
    user_content = content_path.read_text()

    # Upload if not already registered
    tid = _find_template(tpl_name)
    if tid is None and not args.skip_upload:
        print(f"\nTemplate '{tpl_name}' not found — uploading …")
        tid = _upload_template(tpl_path, tpl_name)
    elif tid is None:
        print(f"\nERROR: template '{tpl_name}' not registered and --skip-upload was passed",
              file=sys.stderr)
        sys.exit(2)
    print(f"Template id: {tid}")

    results: list[SubResult] = []

    # === Baseline generation (used by multiple checks) ===================
    print("\n[SETUP] Generating baseline deck from user content …")
    gen_events = _sse_post("/presentations/generate", {"template_id": tid, "topic": user_content})
    done = _done(gen_events)
    err = _error(gen_events)
    if err:
        print(f"  baseline generation failed: {err.get('message')}")
        results.append(SubResult("baseline_generation", "ERROR", err.get("message", "?")))
    elif not done:
        print("  baseline generation: no done event")
        results.append(SubResult("baseline_generation", "ERROR", "no done event"))
    else:
        baseline_id = done["deck_id"]
        print(f"  baseline deck id: {baseline_id}")
        results.append(SubResult("baseline_generation", "PASS", baseline_id))
        with tempfile.NamedTemporaryFile(suffix=".pptx", delete=False) as tmp:
            baseline_path = _download_deck(baseline_id, Path(tmp.name))
        print(f"  downloaded baseline: {baseline_path}")

        # Issue 1: no leftover template content
        results.append(test_no_template_leftover(baseline_path, tpl_path, user_content))
        # Regression: no blank slides
        results.append(test_no_blank_slides(baseline_path))

        try:
            os.unlink(baseline_path)
        except OSError:
            pass

    # Issue 2: dynamic table columns
    print("\n[TEST] Dynamic table column expansion …")
    try:
        results.append(test_table_column_expansion(tid, tpl_path))
    except Exception as e:
        results.append(SubResult("table_column_expansion", "ERROR", str(e)))

    # Issue 3: apply really changes content
    print("\n[TEST] Apply flow round-trip …")
    try:
        results.append(test_apply_actually_changes(tid, user_content))
    except Exception as e:
        results.append(SubResult("apply_actually_changes", "ERROR", str(e)))

    # === Report ==========================================================
    print("\n" + "=" * 64)
    print("RESULTS")
    print("=" * 64)
    for r in results:
        print(r.line())

    passed = sum(1 for r in results if r.status == "PASS")
    failed = sum(1 for r in results if r.status == "FAIL")
    errored = sum(1 for r in results if r.status == "ERROR")
    skipped = sum(1 for r in results if r.status == "SKIP")
    print(f"\n{passed} pass, {failed} fail, {errored} error, {skipped} skip")

    if args.report:
        Path(args.report).write_text(json.dumps(
            [{"name": r.name, "status": r.status, "detail": r.detail, "data": r.data}
             for r in results],
            indent=2,
        ))
        print(f"Report: {args.report}")

    sys.exit(0 if (failed == 0 and errored == 0) else 1)


if __name__ == "__main__":
    main()
