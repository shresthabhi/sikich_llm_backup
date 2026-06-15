import { apiFetch, apiUpload } from "./client";
import type {
  DocumentMeta,
  UploadResult,
  PaginatedDocuments,
  BulkOperationResult,
  SearchParams,
  TagsUpdateRequest,
  BulkDeleteRequest,
  BulkTagRequest,
  GenerateDocumentRequest,
  GenerateDocumentResult,
  ReprocessRequest,
  ReprocessResult,
  UploadEventHandler,
  UploadJob,
} from "@/types/api";

/* ── List & Get ───────────────────────────────────────── */

export function listDocuments(tags?: string): Promise<DocumentMeta[]> {
  const params = tags ? `?tags=${encodeURIComponent(tags)}` : "";
  return apiFetch<DocumentMeta[]>(`/documents${params}`);
}

export function getDocument(fileHash: string): Promise<DocumentMeta> {
  return apiFetch<DocumentMeta>(`/documents/${fileHash}`);
}

/* ── Search ───────────────────────────────────────────── */

export function searchDocuments(
  params: SearchParams,
): Promise<PaginatedDocuments> {
  const qs = new URLSearchParams();
  for (const [k, v] of Object.entries(params)) {
    if (v !== undefined && v !== "") qs.set(k, String(v));
  }
  return apiFetch<PaginatedDocuments>(`/documents/search?${qs}`);
}

/* ── Tags ─────────────────────────────────────────────── */

export function listAllTags(): Promise<string[]> {
  return apiFetch<string[]>("/documents/tags");
}

/* ── Upload ───────────────────────────────────────────── */

export function uploadDocuments(
  files: File[],
  tags?: string,
): Promise<UploadResult> {
  const form = new FormData();
  files.forEach((f) => form.append("files", f));
  if (tags) form.append("tags", tags);
  return apiUpload<UploadResult>("/documents/upload", form);
}

/* ── Delete ───────────────────────────────────────────── */

export function deleteDocument(fileHash: string): Promise<{ deleted: boolean }> {
  return apiFetch<{ deleted: boolean }>(`/documents/${fileHash}`, {
    method: "DELETE",
  });
}

/* ── Tags ─────────────────────────────────────────────── */

export function updateTags(
  fileHash: string,
  body: TagsUpdateRequest,
): Promise<DocumentMeta> {
  return apiFetch<DocumentMeta>(`/documents/${fileHash}/tags`, {
    method: "PATCH",
    body: JSON.stringify(body),
  });
}

/* ── Bulk Ops ─────────────────────────────────────────── */

export function bulkDelete(
  body: BulkDeleteRequest,
): Promise<BulkOperationResult> {
  return apiFetch<BulkOperationResult>("/documents/bulk-delete", {
    method: "POST",
    body: JSON.stringify(body),
  });
}

export function bulkTag(body: BulkTagRequest): Promise<BulkOperationResult> {
  return apiFetch<BulkOperationResult>("/documents/bulk-tag", {
    method: "POST",
    body: JSON.stringify(body),
  });
}

/* ── Generate ─────────────────────────────────────────── */

export function generateDocument(
  body: GenerateDocumentRequest,
): Promise<GenerateDocumentResult> {
  return apiFetch<GenerateDocumentResult>("/documents/generate", {
    method: "POST",
    body: JSON.stringify(body),
  });
}

/* ── Upload Stream ───────────────────────────────────── */

/** Stream upload progress via SSE. Mirrors the streamQuery() pattern. */
export async function uploadDocumentsStream(
  files: File[],
  tags: string | undefined,
  handlers: UploadEventHandler,
  fileIds?: string[],
): Promise<void> {
  const form = new FormData();
  files.forEach((f) => form.append("files", f));
  if (tags) form.append("tags", tags);
  if (fileIds && fileIds.length === files.length) {
    form.append("file_ids", fileIds.join(","));
  }

  const res = await fetch("/api/documents/upload/stream", {
    method: "POST",
    body: form,
  });
  if (!res.ok) throw new Error(`Upload stream failed: ${res.status}`);

  const reader = res.body!.getReader();
  const decoder = new TextDecoder();
  let buffer = "";

  const camelDup = (d: unknown) => {
    if (!d || typeof d !== "object") return undefined;
    const o = d as { file_hash?: string; filename?: string };
    return o.file_hash ? { fileHash: o.file_hash, filename: o.filename ?? "" } : undefined;
  };

  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    const lines = buffer.split("\n");
    buffer = lines.pop() ?? "";

    for (const line of lines) {
      const trimmed = line.trim();
      if (!trimmed.startsWith("data: ")) continue;
      const data = trimmed.slice(6);
      if (data === "[DONE]") return;
      try {
        const ev = JSON.parse(data);
        if (ev.type === "start") {
          handlers.onStart(ev.total, [], ev.job_id ?? null, ev.ingest_job_id ?? null);
        } else if (ev.type === "file_start") {
          handlers.onFileStart(ev.file_id ?? ev.name, ev.name, ev.index, ev.total);
        } else if (ev.type === "step_start") {
          handlers.onStepStart(ev.file_id ?? ev.name, ev.name, ev.step, ev.label);
        } else if (ev.type === "step_done") {
          handlers.onStepDone(ev.file_id ?? ev.name, ev.name, ev.step, ev.output);
        } else if (ev.type === "file_done") {
          handlers.onFileDone(ev.file_id ?? ev.name, ev.name, ev.status, {
            error: ev.error,
            chunks: ev.chunks,
            reason: ev.reason,
            reasonCode: ev.reason_code,
            reasonLabel: ev.reason_label,
            reasonDetail: ev.reason_detail,
            severity: ev.severity,
            hint: ev.hint,
            fileHash: ev.file_hash,
            duplicateOf: camelDup(ev.duplicate_of),
            errorClass: ev.error_class,
          });
        } else if (ev.type === "summary") {
          handlers.onSummary(ev.processed, ev.skipped, ev.failed);
        }
      } catch {
        /* skip malformed SSE lines */
      }
    }
  }
}

/* ── Ingestion history (T14 backend) ─────────────────── */

export function fetchIngestionSummary(): Promise<import("@/types/api").IngestionSummary> {
  return apiFetch("/ingestion/summary");
}

export function fetchIngestionJobs(
  status?: string,
  limit = 50,
): Promise<import("@/types/api").IngestionJob[]> {
  const params = new URLSearchParams();
  if (status) params.set("status", status);
  params.set("limit", String(limit));
  return apiFetch(`/ingestion/jobs?${params.toString()}`);
}

export function fetchIngestionJob(
  jobId: string,
): Promise<import("@/types/api").IngestionJob> {
  return apiFetch(`/ingestion/jobs/${encodeURIComponent(jobId)}`);
}

export function fetchIngestionJobFiles(
  jobId: string,
  status?: string,
): Promise<import("@/types/api").IngestionFileRecord[]> {
  const qs = status ? `?status=${encodeURIComponent(status)}` : "";
  return apiFetch(`/ingestion/jobs/${encodeURIComponent(jobId)}/files${qs}`);
}

export function retryIngestionFile(
  jobId: string,
  fileId: string,
): Promise<import("@/types/api").IngestionFileRecord> {
  return apiFetch(
    `/ingestion/jobs/${encodeURIComponent(jobId)}/files/${encodeURIComponent(fileId)}/retry`,
    { method: "POST" },
  );
}

export function retryIngestionJob(
  jobId: string,
): Promise<{ retried: number; results: unknown[] }> {
  return apiFetch(`/ingestion/jobs/${encodeURIComponent(jobId)}/retry`, {
    method: "POST",
  });
}

export function ingestionJobCsvUrl(jobId: string): string {
  return `/api/ingestion/jobs/${encodeURIComponent(jobId)}/csv`;
}

/* ── Upload Jobs ─────────────────────────────────────── */

export function fetchUploadJob(jobId: string): Promise<UploadJob> {
  return apiFetch<UploadJob>(`/jobs/upload/${jobId}`);
}

export function fetchRunningUploadJobs(): Promise<{ jobs: UploadJob[]; count: number }> {
  return apiFetch<{ jobs: UploadJob[]; count: number }>("/jobs?job_type=upload&status=running");
}

/* ── Reprocess ───────────────────────────────────────── */

export function submitReprocess(
  body: ReprocessRequest,
): Promise<ReprocessResult> {
  return apiFetch<ReprocessResult>("/reprocess", {
    method: "POST",
    body: JSON.stringify(body),
  });
}
