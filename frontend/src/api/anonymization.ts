import { apiFetch } from "./client";
import type {
  RedactName,
  DnrName,
  ExtractResult,
  AnonymizationStatus,
  RunAnonymizationResult,
  CleanupResult,
} from "@/types/anonymization";

/* ── Redact Names ──────────────────────────────────── */

export function listRedactNames(status?: string): Promise<RedactName[]> {
  const qs = status ? `?status=${encodeURIComponent(status)}` : "";
  return apiFetch<RedactName[]>(`/anonymization/redact-names${qs}`);
}

export function addRedactName(
  name: string,
  opts?: { status?: string; source_type?: string },
): Promise<{ name: string; status: string; source_type: string }> {
  return apiFetch(`/anonymization/redact-names`, {
    method: "POST",
    body: JSON.stringify({ name, ...opts }),
  });
}

export function approveRedactNames(
  names: string[],
): Promise<{ approved: string[]; failed: Array<{ name: string; reason: string }> }> {
  return apiFetch(`/anonymization/redact-names/approve`, {
    method: "POST",
    body: JSON.stringify({ names }),
  });
}

export function deleteRedactName(name: string): Promise<{ deleted: string }> {
  return apiFetch(`/anonymization/redact-names/${encodeURIComponent(name)}`, {
    method: "DELETE",
  });
}

export function bulkDeleteRedactNames(
  names: string[],
): Promise<{ deleted: string[]; failed: string[] }> {
  return apiFetch(`/anonymization/redact-names/bulk-delete`, {
    method: "POST",
    body: JSON.stringify({ names }),
  });
}

export function bulkMoveToDnr(
  names: string[],
): Promise<{ moved: string[]; failed: Array<{ name: string; reason: string }> }> {
  return apiFetch(`/anonymization/redact-names/bulk-dnr`, {
    method: "POST",
    body: JSON.stringify({ names }),
  });
}

export function updateRedactNameLabel(
  name: string,
  entityLabel: string,
): Promise<{ name: string; entity_label: string }> {
  return apiFetch(`/anonymization/redact-names/${encodeURIComponent(name)}`, {
    method: "PATCH",
    body: JSON.stringify({ name, entity_label: entityLabel }),
  });
}

/* ── Do Not Redact Names ───────────────────────────── */

export function listDnrNames(): Promise<DnrName[]> {
  return apiFetch<DnrName[]>(`/anonymization/dnr-names`);
}

export function addDnrName(
  name: string,
  reason?: string,
): Promise<{ name: string; reason: string }> {
  return apiFetch(`/anonymization/dnr-names`, {
    method: "POST",
    body: JSON.stringify({ name, reason: reason ?? "" }),
  });
}

export function deleteDnrName(name: string): Promise<{ deleted: string }> {
  return apiFetch(`/anonymization/dnr-names/${encodeURIComponent(name)}`, {
    method: "DELETE",
  });
}

/* ── Extraction ────────────────────────────────────── */

export function extractCandidates(
  fileHashes: string[],
  force?: boolean,
): Promise<ExtractResult> {
  return apiFetch<ExtractResult>(`/anonymization/extract-candidates`, {
    method: "POST",
    body: JSON.stringify({ file_hashes: fileHashes, force: force ?? false }),
  });
}

export function getExtractionProgress(): Promise<Record<string, unknown>> {
  return apiFetch<Record<string, unknown>>(`/anonymization/extraction-progress`);
}

/* ── Run Anonymization ─────────────────────────────── */

export function runAnonymization(
  fileHashes?: string[],
  version?: string,
): Promise<RunAnonymizationResult> {
  return apiFetch<RunAnonymizationResult>(`/anonymization/run`, {
    method: "POST",
    body: JSON.stringify({
      file_hashes: fileHashes ?? null,
      version: version || null,
    }),
  });
}

export function getAnonymizationProgress(): Promise<Record<string, unknown>> {
  return apiFetch<Record<string, unknown>>(`/anonymization/anonymization-progress`);
}

/* ── Status ────────────────────────────────────────── */

export function getAnonymizationStatus(): Promise<AnonymizationStatus> {
  return apiFetch<AnonymizationStatus>(`/anonymization/status`);
}

/* ── Cleanup ───────────────────────────────────────── */

export function cleanupAnonymization(): Promise<CleanupResult> {
  return apiFetch<CleanupResult>(`/anonymization/cleanup`, {
    method: "POST",
  });
}
