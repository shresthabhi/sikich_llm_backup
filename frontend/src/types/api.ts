/* ── API Response Envelope ─────────────────────────────── */

export interface APIResponse<T = unknown> {
  success: boolean;
  data: T | null;
  error: string | null;
}

/* ── Documents ────────────────────────────────────────── */

export interface DocumentMeta {
  file_hash: string;
  original_filename: string;
  file_type: string | null;
  file_size: number | null;
  tags: string[];
  status: string | null;
  upload_timestamp: string | null;
  short_summary: string | null;
  long_summary: string | null;
  extracted_entities: Record<string, unknown> | null;
  custom_fields: Record<string, unknown> | null;
  client_name: string | null;
  document_category: string | null;
  processing_versions: Record<string, string> | null;
  anonymized_blob_name?: string;
  anonymized_chunk_ids?: string[];
  anonymization_stats?: Record<string, unknown>;
}

export interface UploadResult {
  processed: number;
  skipped: number;
  failed: number;
  details: string[];
  duplicates: Array<Record<string, unknown>>;
}

export interface PaginatedDocuments {
  items: DocumentMeta[];
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
}

export interface BulkOperationResult {
  deleted: string[];
  failed: Array<Record<string, unknown>>;
  updated: string[];
}

/* ── Document Search Params ───────────────────────────── */

export interface SearchParams {
  q?: string;
  tags?: string;
  file_type?: string;
  status?: string;
  date_from?: string;
  date_to?: string;
  sort_by?: string;
  sort_order?: "asc" | "desc";
  page?: number;
  page_size?: number;
}

/* ── Document Requests ────────────────────────────────── */

export interface TagsUpdateRequest {
  tags: string[];
}

export interface BulkDeleteRequest {
  file_hashes: string[];
}

export interface BulkTagRequest {
  file_hashes: string[];
  tags: string[];
}

export interface CustomFieldsUpdateRequest {
  custom_fields: Record<string, unknown>;
}

export interface GenerateDocumentRequest {
  template_id: string;
  variables: Record<string, unknown>;
  output_format?: string;
}

export interface GenerateDocumentResult {
  success: boolean;
  filename: string;
  generation_date: string;
  template_id: string;
  variables_used: Record<string, unknown>;
}

/* ── Reprocessing ────────────────────────────────────── */

export interface ReprocessRequest {
  process_name: string;
  target_version: string;
  file_hashes?: string[] | null;
}

export interface ReprocessResult {
  job_id: string;
  status: string;
  succeeded: string[];
  failed: Array<{ file_hash: string; reason: string }>;
}

/* ── Query ────────────────────────────────────────────── */

export interface QueryRequest {
  question: string;
  file_hashes?: string[];
  tags?: string[];
  top_k?: number;
  chat_history?: Array<{ role: string; content: string }>;
  anonymized?: boolean;
}

export interface SourceItem {
  filename: string;
  page: number | string | null;
  snippet: string;
  file_hash: string;
  view_url: string | null;
  source_index?: number;
}

export interface QueryResult {
  answer: string;
  sources: SourceItem[];
  cited_indices?: number[];
}

/* ── Templates (legacy) ───────────────────────────────── */

export interface TemplateInfo {
  template_id: string;
  name: string;
  description: string;
  variables: Array<{
    name: string;
    label: string;
    type: string;
    required: boolean;
    default?: string;
  }>;
}

export interface TemplatesResponse {
  templates: TemplateInfo[];
  count: number;
}

/* ── Templates (new — upload-based) ──────────────────── */

export interface TemplateVariable {
  variable_id: string;
  display_name: string;
  type: string;
  description: string;
  prompt: string;
  required: boolean;
  options?: string[] | null;
  default_value?: string | null;
  format_hint?: string | null;
  raw_placeholders: string[];
  context_snippet?: string | null;
  contained_variables?: string[] | null;
  table_columns?: string[] | null;
}

export interface TemplateListItem {
  template_id: string;
  name: string;
  description: string;
  version: number;
  variable_count: number;
  original_filename: string;
  upload_timestamp: string;
}

export interface TemplateDetail {
  template_id: string;
  name: string;
  description: string;
  version: number;
  variables_schema: TemplateVariable[];
  placeholder_map: Record<string, string[]>;
  original_filename: string;
  upload_timestamp: string;
  status: string;
  blob_name: string;
}

export interface UploadTemplateResponse {
  template_id: string;
  name: string;
  description: string;
  variables: TemplateVariable[];
  variable_count: number;
}

/** Multi-value (table) variable: dynamic rows of free-text string cells. */
export interface TableValue {
  headers: string[];
  rows: string[][];
}

/** Canonical value a variable can hold: scalar string or a table object. */
export type VariableValue = string | TableValue;

export interface VariableConflict {
  variable_id: string;
  display_name: string;
  old_value: unknown;
  new_value: unknown;
}

export interface InterpretResponse {
  response: string;
  updated_variables: Record<string, unknown>;
  newly_filled: string[];
  conflicts: VariableConflict[];
}

export interface GenerateFromTemplateResult {
  success: boolean;
  filename?: string;
  blob_url?: string;
  template_id?: string;
  generation_date?: string;
  variables_used?: Record<string, unknown>;
  unfilled_variables: string[];
  error?: string;
}

/* ── Upload Progress ─────────────────────────────────── */

export type UploadStepId =
  | "hash"
  | "extract"
  | "upload"
  | "chunk"
  | "summary"
  | "entities"
  | "classify"
  | "graph";

export interface UploadStep {
  id: UploadStepId;
  label: string;
  state: "pending" | "active" | "done";
  output?: string;
}

export type UploadFileStage = "queued" | "active" | "done" | "skipped" | "failed";

// Mirrors core/models/upload_result.py ReasonCode. Keep in sync.
export type UploadReasonCode =
  | "indexed"
  | "duplicate_existing"
  | "duplicate_in_batch"
  | "unsupported_type"
  | "empty_file"
  | "blob_upload_failed"
  | "chunking_failed"
  | "indexing_failed"
  | "metadata_save_failed"
  | "ingest_failed_unknown";

// Mirrors core/models/upload_result.py Severity.
export type UploadSeverity = "success" | "info" | "warn" | "error";

export interface UploadDuplicateRef {
  fileHash: string;
  filename: string;
}

export interface UploadFileState {
  /** Client-generated stable id for keying. Distinct even when two files share `name`. */
  id: string;
  /** Optional server-confirmed file id (matches backend file_id). */
  fileId?: string;
  name: string;
  stage: UploadFileStage;
  steps: UploadStep[];
  chunks?: number;
  /** Legacy free-text error (kept for back-compat). Prefer reasonDetail. */
  error?: string;
  /** Legacy free-text skip reason. Prefer reasonLabel. */
  reason?: string;
  reasonCode?: UploadReasonCode;
  reasonLabel?: string;
  reasonDetail?: string;
  severity?: UploadSeverity;
  hint?: string;
  fileHash?: string;
  duplicateOf?: UploadDuplicateRef;
  errorClass?: string;
}

export interface UploadSessionState {
  total: number;
  processed: number;
  skipped: number;
  failed: number;
  files: UploadFileState[];
  done: boolean;
  /** Server-issued id for the persistent ingest-history row. */
  ingestJobId?: string | null;
}

export interface UploadEventHandler {
  onStart: (
    total: number,
    fileNames: string[],
    jobId?: string | null,
    ingestJobId?: string | null,
  ) => void;
  onFileStart: (id: string, name: string, index: number, total: number) => void;
  onStepStart: (id: string, name: string, step: string, label: string) => void;
  onStepDone: (id: string, name: string, step: string, output: string) => void;
  onFileDone: (
    id: string,
    name: string,
    status: string,
    extra?: {
      error?: string;
      chunks?: number;
      reason?: string;
      reasonCode?: UploadReasonCode;
      reasonLabel?: string;
      reasonDetail?: string;
      severity?: UploadSeverity;
      hint?: string;
      fileHash?: string;
      duplicateOf?: UploadDuplicateRef;
      errorClass?: string;
    },
  ) => void;
  onSummary: (processed: number, skipped: number, failed: number) => void;
}

export interface UploadJob {
  job_id: string;
  job_type: string;
  status: "running" | "completed" | "failed";
  description: string;
  started_at: string;
  updated_at: string;
  completed_at: string;
  progress_current: number;
  progress_total: number;
  current_item: string;
  items_processed: number;
  items_failed: number;
  items_skipped: number;
  error_message: string;
  result_summary: Record<string, number>;
}

/* ── Agent Observability ──────────────────────────────── */

export type AgentStepType =
  | "classification"
  | "tool_call"
  | "tool_result"
  | "thinking"
  | "error";

export interface AgentStep {
  type: AgentStepType;
  timestamp: number;
  categories?: string[];
  tools_selected?: string[];
  tool_name?: string;
  tool_args?: Record<string, unknown>;
  tool_call_index?: number;
  result_summary?: string;
  result_full?: string;
  duration_ms?: number;
  thinking_text?: string;
  error_message?: string;
}

/* ── Chat ─────────────────────────────────────────────── */

export interface ChatMessage {
  id: string;
  role: "user" | "assistant";
  content: string;
  sources?: SourceItem[];
  cited_indices?: number[];
  steps?: AgentStep[];
  timestamp: number;
  /** True while showing a placeholder (e.g. anonymized-mode "Generating secure
   *  answer..." text shown until the redacted answer_patch arrives). Replaced
   *  on first appendToken or patchMessageContent. */
  isPlaceholder?: boolean;
}

// =========================================================================
// Ingestion history (T14 backend, T18 frontend).
// Mirrors api/routers/ingestion.py response shapes.
// =========================================================================

export interface IngestionJobFileRef {
  file_id: string;
  filename: string;
  size?: number;
}

export interface IngestionJob {
  job_id: string;
  created_at: string;
  completed_at: string | null;
  status: "running" | "completed" | "cancelled";
  total: number;
  processed: number;
  skipped: number;
  failed: number;
  tags: string[];
  files: IngestionJobFileRef[];
}

export interface IngestionFileRecord {
  file_id: string;
  filename: string;
  file_hash: string | null;
  status: "processed" | "skipped" | "failed";
  reason_code: UploadReasonCode | string;
  reason_label: string;
  reason_detail: string;
  /** True only when a server-side retry-from-blob can succeed (downstream
   *  failure with the original blob stored). Drives the Retry button. */
  is_retryable: boolean;
  chunks: number;
  error_class: string | null;
  duplicate_of: UploadDuplicateRef | { file_hash: string; filename: string } | null;
  recorded_at: string;
}

export interface IngestionSummary {
  active: number;
  recent: number;
  failed_files: number;
  skipped_files: number;
}
