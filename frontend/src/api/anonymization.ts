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
