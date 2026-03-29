/* ── Anonymization Types ─────────────────────────────── */

export interface RedactName {
  name: string;
  status: "pending" | "approved";
  source_type: string;
  entity_label: string;
  source_file_hashes: string[];
  added_timestamp: string;
  approved_timestamp: string;
}

export interface DnrName {
  name: string;
  reason: string;
  added_timestamp: string;
}

export interface CandidateInfo {
  name: string;
  source_type: string;
  entity_label: string;
  confidence: number;
  source_file_hashes: string[];
}

export interface ExtractResult {
  candidates: CandidateInfo[];
  total_candidates: number;
  per_file: Array<Record<string, unknown>>;
}

export interface AnonymizationStatus {
  pending_count: number;
  approved_count: number;
  dnr_count: number;
  current_version: string;
}

export interface RunAnonymizationResult {
  version: string;
  files_processed: number;
  files_skipped: number;
  files_failed: number;
  details: Array<Record<string, unknown>>;
}

export interface CleanupResult {
  chunks_deleted: number;
  blobs_deleted: number;
  files_cleaned: number;
  old_table_cleared: boolean;
  redact_table_cleared: boolean;
  dnr_table_cleared: boolean;
}
