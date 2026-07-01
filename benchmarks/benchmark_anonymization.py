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
    if args.judge in ("gpt4", "both"):
        gpt4, gpt4_available = judges.run_openai_judge_safe(text, smart, args.max_chars)
    else:
        gpt4, gpt4_available = [], True

    if args.judge in ("gpt35", "both"):
        gpt35, gpt35_available = judges.run_openai_judge_safe(text, fast, args.max_chars)
    else:
        gpt35, gpt35_available = [], True

    # Recall of system detection (detect=on preferred, else the single mode run)
    primary = "on" if "on" in detected else next(iter(detected))
    sys_recall = matching.compute_recall(opus, detected[primary])

    sections = _build_sections(args.file, text, truncated, detected, redaction,
                               opus, gpt4, gpt35, primary, sys_recall,
                               gpt4_available, gpt35_available)
    output = report.render_report(sections)

    if args.out:
        with open(args.out, "w", encoding="utf-8") as fh:
            fh.write(output)
        print(f"Report written to {args.out}")
    else:
        print(output)


def _build_sections(file_path, text, truncated, detected, redaction,
                    opus, gpt4, gpt35, primary, sys_recall,
                    gpt4_available=True, gpt35_available=True) -> list:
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
            ["gpt4", len(gpt4) if gpt4_available else 0,
             judge_recall(gpt4) if gpt4_available else "unavailable"],
            ["gpt35", len(gpt35) if gpt35_available else 0,
             judge_recall(gpt35) if gpt35_available else "unavailable"],
        ],
    }

    gpt4_vals = [f["value"] for f in gpt4]
    gpt35_vals = [f["value"] for f in gpt35]
    off_vals = [f["value"] for f in detected.get("off", [])]
    on_vals = [f["value"] for f in detected.get("on", [])]
    recall_rows = []
    primary_vals = [v["value"] for v in detected[primary]]
    for f in opus:
        if f["type"] not in entity_types:
            continue
        m_on, _ = matching.is_match(f["value"], on_vals) if on_vals else (False, 0.0)
        m_off, _ = matching.is_match(f["value"], off_vals) if off_vals else (False, 0.0)
        m_g4, _ = matching.is_match(f["value"], gpt4_vals) if gpt4_vals else (False, 0.0)
        m_g35, _ = matching.is_match(f["value"], gpt35_vals) if gpt35_vals else (False, 0.0)
        _, primary_score = matching.is_match(f["value"], primary_vals) if primary_vals else (False, 0.0)
        recall_rows.append([f["value"], f["type"],
                            "Y" if m_off else "N", "Y" if m_on else "N",
                            "Y" if m_g4 else "N", "Y" if m_g35 else "N", round(primary_score, 1)])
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
        sys_fin = sum(1 for f in detected[mode] if f.get("type") in fin_types)
        redact_rows.append([mode, stats["exact_matches"], stats["fuzzy_matches"],
                            stats["financial_values_redacted"],
                            sys_fin,
                            stats["total_redactions"], opus_fin])
    redact_stats = {
        "title": "REDACTION STATS",
        "header": ["detect_mode", "exact", "fuzzy", "financial_redacted",
                   "system_financial_detected", "total", "opus_financial_count"],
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

    try:
        _full_run(args)
    except (ValueError, FileNotFoundError) as e:
        print(f"ERROR: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
