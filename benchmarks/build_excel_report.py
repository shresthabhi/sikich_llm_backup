"""Build a customized Excel anonymization report.

Runs the same pipeline as benchmark_anonymization.py (Pass 2) but writes a
formatted .xlsx instead of TSV, with these tabs:

  - CONTAINING FIELDS (Opus 4.8 ref)     : ground truth, type-sorted
  - DISCOVERED FIELDS (gpt-4o-mini)      : detect=on, verifier = production
                                           gpt-4o-mini, type-sorted
  - DISCOVERED FIELDS (gpt-5-mini)       : same pipeline, LLM-verification step
                                           swapped to the newest model (gpt-5-mini)
  - COMPARISON                           : count, accuracy% vs Opus (identity-only
                                           and incl. financial), recall gaps,
                                           possible false positives — production
                                           verifier vs newer verifier

Usage:
  python benchmarks/build_excel_report.py --file F --opus-judge out/F.opus.json --out out/F.xlsx
"""

import argparse
import os
import sys

_REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)

import openpyxl
from openpyxl.styles import Font, PatternFill, Alignment

from benchmarks.lib import bootstrap, detection, extraction, judges, matching

# Requested display order; anything else sorts last as "OTHER".
_TYPE_ORDER = ["ORG", "PERSON", "EMAIL", "PHONE", "DATE", "ADDRESS",
               "FINANCIAL", "PERCENTAGE", "OTHER"]
_ALIASES = {"MONEY": "FINANCIAL"}

# Newest available GPT deployment, used as an alternative LLM-verification model
# to show the effect of upgrading from the production gpt-4o-mini verifier.
_NEW_VERIFY_DEPLOYMENT = "gpt-5-mini"

_HEADER_FILL = PatternFill("solid", fgColor="1F4E78")
_HEADER_FONT = Font(bold=True, color="FFFFFF")


def _canon_type(t: str) -> str:
    t = (t or "").upper().strip()
    return _ALIASES.get(t, t)


def _type_rank(t: str) -> int:
    t = _canon_type(t)
    return _TYPE_ORDER.index(t) if t in _TYPE_ORDER else _TYPE_ORDER.index("OTHER")


def _sort_fields(fields: list) -> list:
    return sorted(fields, key=lambda f: (_type_rank(f.get("type", "")),
                                         f.get("value", "").lower()))


def _add_sheet(wb, title, headers, rows):
    ws = wb.create_sheet(title[:31])
    ws.append(headers)
    for c in ws[1]:
        c.fill = _HEADER_FILL
        c.font = _HEADER_FONT
        c.alignment = Alignment(vertical="center")
    for row in rows:
        ws.append(row)
    for col in ws.columns:
        width = min(70, max((len(str(c.value)) for c in col if c.value is not None),
                            default=10) + 2)
        ws.column_dimensions[col[0].column_letter].width = width
    ws.freeze_panes = "A2"
    return ws


def _recall_gaps(opus_entity_vals, fields) -> str:
    """Opus entity-type values that this source failed to find."""
    cand = [f["value"] for f in fields]
    missed = [v for v in opus_entity_vals
              if not (matching.is_match(v, cand)[0] if cand else False)]
    return "; ".join(missed)


def _possible_fps(opus_all_vals, fields) -> str:
    """Source values that match nothing in the Opus reference."""
    fps = [f["value"] for f in fields
           if not (matching.is_match(f["value"], opus_all_vals)[0] if opus_all_vals else False)]
    return "; ".join(fps)


def _accuracy(opus, fields, types=matching.ENTITY_TYPES):
    pct = matching.compute_recall(opus, fields, types=types)["pct"]
    return "N/A" if pct is None else pct


def build(file_path, opus_path, out_path, max_chars=30000):
    fp = bootstrap.build_file_processor()
    text = extraction.extract_text(file_path, fp)

    opus = judges.load_opus_judge(opus_path)
    smart, fast = bootstrap.build_llm_clients()
    anonymizer = bootstrap.build_anonymizer()

    # Production run: LLM-verification uses the system's fast model (gpt-4o-mini).
    detected_on = detection.run_system_detection(text, anonymizer, fast, True)

    # Upgraded run: same pipeline, LLM-verification swapped to the newest model.
    new_verifier = bootstrap.build_chat_client(_NEW_VERIFY_DEPLOYMENT)
    detected_new = detection.run_system_detection(text, anonymizer, new_verifier, True)

    entity_types = matching.ENTITY_TYPES
    opus_entity_vals = [f["value"] for f in opus if _canon_type(f["type"]) in entity_types]
    opus_all_vals = [f["value"] for f in opus]

    wb = openpyxl.Workbook()
    wb.remove(wb.active)

    # 1. CONTAINING FIELDS (Opus 4.8 ref) — sorted
    _add_sheet(wb, "CONTAINING FIELDS (Opus 4.8 ref)", ["value", "type"],
               [[f["value"], _canon_type(f["type"])] for f in _sort_fields(opus)])

    # 2. DISCOVERED FIELDS (gpt-4o-mini) — production verifier, sorted
    _add_sheet(wb, "DISCOVERED FIELDS (gpt-4o-mini)",
               ["entity", "type", "confidence", "source"],
               [[f["value"], _canon_type(f["type"]), f.get("confidence"), f.get("source")]
                for f in _sort_fields(detected_on)])

    # 3. DISCOVERED FIELDS (system + gpt-5-mini) — upgraded verifier, sorted
    _add_sheet(wb, f"DISCOVERED FIELDS ({_NEW_VERIFY_DEPLOYMENT})",
               ["entity", "type", "confidence", "source"],
               [[f["value"], _canon_type(f["type"]), f.get("confidence"), f.get("source")]
                for f in _sort_fields(detected_new)])

    # 4. COMPARISON — accuracy (identity-only and incl. financial),
    #    recall gaps, possible false positives.
    fin_types = matching.ENTITY_TYPES_WITH_FINANCIAL
    comp_rows = [
        ["opus (reference)", len(opus), 100.0, 100.0, "", ""],
        ["system (gpt-4o-mini verifier)", len(detected_on),
         _accuracy(opus, detected_on),
         _accuracy(opus, detected_on, fin_types),
         _recall_gaps(opus_entity_vals, detected_on),
         _possible_fps(opus_all_vals, detected_on)],
        [f"system ({_NEW_VERIFY_DEPLOYMENT} verifier)", len(detected_new),
         _accuracy(opus, detected_new),
         _accuracy(opus, detected_new, fin_types),
         _recall_gaps(opus_entity_vals, detected_new),
         _possible_fps(opus_all_vals, detected_new)],
    ]
    ws = _add_sheet(wb, "COMPARISON",
                    ["source", "count",
                     "accuracy_%_vs_opus (identity)",
                     "accuracy_%_vs_opus (incl. financial)",
                     "what_was_missed (recall gaps)", "possible_false_positives"],
                    comp_rows)
    for col in ("E", "F"):
        ws.column_dimensions[col].width = 60
        for cell in ws[col]:
            cell.alignment = Alignment(wrap_text=True, vertical="top")

    wb.save(out_path)
    return out_path


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description="Build customized Excel anonymization report.")
    p.add_argument("--file", required=True)
    p.add_argument("--opus-judge", required=True)
    p.add_argument("--out", required=True)
    p.add_argument("--max-chars", type=int, default=30000)
    args = p.parse_args(argv)

    if not os.path.exists(args.file):
        print(f"ERROR: file not found: {args.file}", file=sys.stderr)
        return 2
    try:
        out = build(args.file, args.opus_judge, args.out, args.max_chars)
    except (ValueError, FileNotFoundError, PermissionError) as e:
        print(f"ERROR: {e}", file=sys.stderr)
        return 1
    print(f"Excel report written to {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
