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
} from "@/types/api";

/* ── List & Get ───────────────────────────────────────── */

export function listDocuments(tags?: string): Promise<DocumentMeta[]> {
  const params = tags ? `?tags=${encodeURIComponent(tags)}` : "";
  return apiFetch<DocumentMeta[]>(`/api/documents${params}`);
}

export function getDocument(fileHash: string): Promise<DocumentMeta> {
  return apiFetch<DocumentMeta>(`/api/documents/${fileHash}`);
}

/* ── Search ───────────────────────────────────────────── */

export function searchDocuments(
  params: SearchParams,
): Promise<PaginatedDocuments> {
  const qs = new URLSearchParams();
  for (const [k, v] of Object.entries(params)) {
    if (v !== undefined && v !== "") qs.set(k, String(v));
  }
  return apiFetch<PaginatedDocuments>(`/api/documents/search?${qs}`);
}

/* ── Upload ───────────────────────────────────────────── */

export function uploadDocuments(
  files: File[],
  tags?: string,
): Promise<UploadResult> {
  const form = new FormData();
  files.forEach((f) => form.append("files", f));
  if (tags) form.append("tags", tags);
  return apiUpload<UploadResult>("/api/documents/upload", form);
}

/* ── Delete ───────────────────────────────────────────── */

export function deleteDocument(fileHash: string): Promise<{ deleted: boolean }> {
  return apiFetch<{ deleted: boolean }>(`/api/documents/${fileHash}`, {
    method: "DELETE",
  });
}

/* ── Tags ─────────────────────────────────────────────── */

export function updateTags(
  fileHash: string,
  body: TagsUpdateRequest,
): Promise<DocumentMeta> {
  return apiFetch<DocumentMeta>(`/api/documents/${fileHash}/tags`, {
    method: "PATCH",
    body: JSON.stringify(body),
  });
}

/* ── Bulk Ops ─────────────────────────────────────────── */

export function bulkDelete(
  body: BulkDeleteRequest,
): Promise<BulkOperationResult> {
  return apiFetch<BulkOperationResult>("/api/documents/bulk-delete", {
    method: "POST",
    body: JSON.stringify(body),
  });
}

export function bulkTag(body: BulkTagRequest): Promise<BulkOperationResult> {
  return apiFetch<BulkOperationResult>("/api/documents/bulk-tag", {
    method: "POST",
    body: JSON.stringify(body),
  });
}

/* ── Generate ─────────────────────────────────────────── */

export function generateDocument(
  body: GenerateDocumentRequest,
): Promise<GenerateDocumentResult> {
  return apiFetch<GenerateDocumentResult>("/api/documents/generate", {
    method: "POST",
    body: JSON.stringify(body),
  });
}
