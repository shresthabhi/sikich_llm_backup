import { apiFetch, apiUpload } from "./client";
import type {
  TemplatesResponse,
  TemplateListItem,
  TemplateDetail,
  UploadTemplateResponse,
  InterpretResponse,
  GenerateFromTemplateResult,
} from "@/types/api";

/* ── Legacy ──────────────────────────────────────────── */

export function listLegacyTemplates(): Promise<TemplatesResponse> {
  return apiFetch<TemplatesResponse>("/templates");
}

/* ── List ─────────────────────────────────────────────── */

export function listTemplates(): Promise<{
  templates: TemplateListItem[];
  count: number;
}> {
  return apiFetch("/templates");
}

/* ── Upload ───────────────────────────────────────────── */

export function uploadTemplate(
  file: File,
  name: string,
  description: string,
): Promise<UploadTemplateResponse> {
  const form = new FormData();
  form.append("file", file);
  form.append("name", name);
  form.append("description", description);
  return apiUpload<UploadTemplateResponse>("/templates/upload", form);
}

/* ── Detail ───────────────────────────────────────────── */

export function getTemplateDetail(
  templateId: string,
): Promise<TemplateDetail> {
  return apiFetch<TemplateDetail>(`/templates/${templateId}`);
}

/* ── Preview ──────────────────────────────────────────── */

export function getTemplatePreview(
  templateId: string,
  variables: Record<string, unknown> = {},
): Promise<{ html: string; template_id: string }> {
  return apiFetch(`/templates/${templateId}/preview`, {
    method: "POST",
    body: JSON.stringify({ variables }),
  });
}

/* ── Delete ───────────────────────────────────────────── */

export function deleteTemplate(
  templateId: string,
): Promise<{ deleted: boolean }> {
  return apiFetch(`/templates/${templateId}`, { method: "DELETE" });
}

/* ── Update variables ─────────────────────────────────── */

export function updateTemplateVariables(
  templateId: string,
  overrides: Array<Record<string, unknown>>,
): Promise<TemplateDetail> {
  return apiFetch<TemplateDetail>(`/templates/${templateId}/variables`, {
    method: "PATCH",
    body: JSON.stringify({ overrides }),
  });
}

/* ── Interpret (chat-based fill) ──────────────────────── */

export function interpretMessage(
  templateId: string,
  message: string,
  currentVariables: Record<string, unknown>,
  chatHistory?: Array<{ role: string; content: string }>,
): Promise<InterpretResponse> {
  return apiFetch<InterpretResponse>(`/templates/${templateId}/interpret`, {
    method: "POST",
    body: JSON.stringify({
      message,
      current_variables: currentVariables,
      chat_history: chatHistory,
    }),
  });
}

/* ── Generate ─────────────────────────────────────────── */

export function generateFromTemplate(
  templateId: string,
  variables: Record<string, unknown>,
  allowPartial = false,
): Promise<GenerateFromTemplateResult> {
  return apiFetch<GenerateFromTemplateResult>(
    `/templates/${templateId}/generate`,
    {
      method: "POST",
      body: JSON.stringify({ variables, allow_partial: allowPartial }),
    },
  );
}
