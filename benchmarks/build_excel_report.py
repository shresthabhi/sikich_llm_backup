"""Build a customized Excel anonymization report.

Runs the same pipeline as benchmark_anonymization.py (Pass 2) but writes a
formatted .xlsx instead of TSV, with these tabs:

  - CONTAINING FIELDS (Opus ref)   : ground truth, type-sorted
  - DISCOVERED FIELDS (system)      : detect=on only, type-sorted
  - GPT4 (chat-model)               : that judge's discovered PII, type-sorted
  - GPT35 (gpt-4o-mini)             : that judge's discovered PII, type-sorted
  - JUDGE COMPARISON                : count, accuracy% vs Opus, recall gaps,
                                      possible false positives
  - REDACTION STATS / SURVIVAL CHECK: carried over from the standard report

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


def _accuracy(opus, fields):
    pct = matching.compute_recall(opus, fields)["pct"]
    return "N/A" if pct is None else pct


def build(file_path, opus_path, out_path, max_chars=30000):
    fp = bootstrap.build_file_processor()
    text = extraction.extract_text(file_path, fp)

    opus = judges.load_opus_judge(opus_path)
    smart, fast = bootstrap.build_llm_clients()
    anonymizer = bootstrap.build_anonymizer()

    detected_on = detection.run_system_detection(text, anonymizer, fast, True)
    redacted_on, stats_on = detection.run_redaction(text, detected_on, anonymizer)

    gpt4, gpt4_ok = judges.run_openai_judge_safe(text, smart, max_chars)
    gpt35, gpt35_ok = judges.run_openai_judge_safe(text, fast, max_chars)

    entity_types = matching.ENTITY_TYPES
    fin_types = matching.FINANCIAL_TYPES
    opus_entity_vals = [f["value"] for f in opus if _canon_type(f["type"]) in entity_types]
    opus_all_vals = [f["value"] for f in opus]

    wb = openpyxl.Workbook()
    wb.remove(wb.active)

    # 1. CONTAINING FIELDS (Opus ref) — sorted
    _add_sheet(wb, "CONTAINING FIELDS (Opus ref)", ["value", "type"],
               [[f["value"], _canon_type(f["type"])] for f in _sort_fields(opus)])

    # 2. DISCOVERED FIELDS (system) — detect on only, sorted
    _add_sheet(wb, "DISCOVERED FIELDS (system)",
               ["entity", "type", "confidence", "source"],
               [[f["value"], _canon_type(f["type"]), f.get("confidence"), f.get("source")]
                for f in _sort_fields(detected_on)])

    # 3 & 4. Judge discovered fields, sorted
    g4_rows = [[f["value"], _canon_type(f["type"])] for f in _sort_fields(gpt4)]
    g35_rows = [[f["value"], _canon_type(f["type"])] for f in _sort_fields(gpt35)]
    _add_sheet(wb, "GPT4 (chat-model)", ["value", "type"],
               g4_rows if gpt4_ok else [["(judge unavailable)", ""]])
    _add_sheet(wb, "GPT35 (gpt-4o-mini)", ["value", "type"],
               g35_rows if gpt35_ok else [["(judge unavailable)", ""]])

    # 5. JUDGE COMPARISON — accuracy, recall gaps, possible false positives
    comp_rows = [
        ["opus (reference)", len(opus), 100.0, "", ""],
        ["system (detect on)", len(detected_on), _accuracy(opus, detected_on),
         _recall_gaps(opus_entity_vals, detected_on),
         _possible_fps(opus_all_vals, detected_on)],
        ["gpt4 (chat-model)", len(gpt4) if gpt4_ok else 0,
         _accuracy(opus, gpt4) if gpt4_ok else "unavailable",
         _recall_gaps(opus_entity_vals, gpt4) if gpt4_ok else "",
         _possible_fps(opus_all_vals, gpt4) if gpt4_ok else ""],
        ["gpt35 (gpt-4o-mini)", len(gpt35) if gpt35_ok else 0,
         _accuracy(opus, gpt35) if gpt35_ok else "unavailable",
         _recall_gaps(opus_entity_vals, gpt35) if gpt35_ok else "",
         _possible_fps(opus_all_vals, gpt35) if gpt35_ok else ""],
    ]
    ws = _add_sheet(wb, "JUDGE COMPARISON",
                    ["source", "count", "accuracy_%_vs_opus",
                     "what_was_missed (recall gaps)", "possible_false_positives"],
                    comp_rows)
    for col in ("D", "E"):
        ws.column_dimensions[col].width = 60
        for cell in ws[col]:
            cell.alignment = Alignment(wrap_text=True, vertical="top")

    # 6. REDACTION STATS (detect on)
    opus_fin = sum(1 for f in opus if _canon_type(f["type"]) in fin_types)
    sys_fin = sum(1 for f in detected_on if _canon_type(f.get("type", "")) in fin_types)
    _add_sheet(wb, "REDACTION STATS",
               ["exact", "fuzzy", "financial_redacted",
                "system_financial_detected", "total", "opus_financial_count"],
               [[stats_on["exact_matches"], stats_on["fuzzy_matches"],
                 stats_on["financial_values_redacted"], sys_fin,
                 stats_on["total_redactions"], opus_fin]])

    # 7. SURVIVAL CHECK (detect on) — Y = leak
    surv = detection.survival_check(detected_on, redacted_on)
    _add_sheet(wb, "SURVIVAL CHECK", ["entity", "type", "survived_in_redacted (Y=leak)"],
               [[s["value"], _canon_type(s["type"]), "Y" if s["survived"] else "N"]
                for s in _sort_fields([{"value": s["value"], "type": s["type"],
                                        "survived": s["survived"]} for s in surv])])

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
