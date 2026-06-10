import type { UploadReasonCode, UploadSeverity } from "@/types/api";

/**
 * Reason chip for upload outcomes. Mirrors core/models/upload_result.py.
 *
 * Accessibility:
 *  - Color is NOT the only signal: every chip carries an icon + text label.
 *  - Text uses *-700 weights on *-50 backgrounds + a *-200 border, clearing
 *    WCAG AA 4.5:1 (the -500 weights of the first draft do not).
 */

type Tone = "success" | "info" | "warn" | "error";

const TONE_CLASSES: Record<Tone, string> = {
  success: "text-green-700 bg-green-50 border-green-200",
  info: "text-slate-700 bg-slate-50 border-slate-200",
  warn: "text-amber-700 bg-amber-50 border-amber-200",
  error: "text-red-700 bg-red-50 border-red-200",
};

const ICON: Record<Tone, string> = {
  success: "✓",
  info: "↻",
  warn: "⚠",
  error: "✗",
};

const CODE_TONE: Partial<Record<UploadReasonCode, Tone>> = {
  indexed: "success",
  duplicate_existing: "info",
  duplicate_in_batch: "warn",
  unsupported_type: "warn",
  empty_file: "warn",
  blob_upload_failed: "error",
  chunking_failed: "error",
  indexing_failed: "error",
  metadata_save_failed: "error",
  ingest_failed_unknown: "error",
};

function toneFor(code?: UploadReasonCode, severity?: UploadSeverity): Tone {
  if (severity === "success") return "success";
  if (severity === "info") return "info";
  if (severity === "warn") return "warn";
  if (severity === "error") return "error";
  if (code && CODE_TONE[code]) return CODE_TONE[code]!;
  return "info";
}

export default function ReasonChip({
  code,
  label,
  severity,
  className = "",
}: {
  code?: UploadReasonCode;
  label?: string;
  severity?: UploadSeverity;
  className?: string;
}) {
  const tone = toneFor(code, severity);
  const text = label || code || "—";
  return (
    <span
      className={`inline-flex items-center gap-1 rounded-full border px-2 py-0.5 text-xs font-medium ${TONE_CLASSES[tone]} ${className}`}
      title={text}
    >
      <span aria-hidden="true">{ICON[tone]}</span>
      <span>{text}</span>
    </span>
  );
}

export { toneFor };
export type { Tone };
