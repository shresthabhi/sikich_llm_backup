import { apiFetch } from "./client";
import type { TemplatesResponse } from "@/types/api";

export function listTemplates(): Promise<TemplatesResponse> {
  return apiFetch<TemplatesResponse>("/api/templates");
}
