import { apiFetch } from "./client";
import type {
  TemplateMeta,
  TemplateDetail,
  DeckMeta,
} from "@/types/presentations";

/* ── Templates ──────────────────────────────────────────── */

export function listTemplates(): Promise<TemplateMeta[]> {
  return apiFetch<TemplateMeta[]>("/presentations/templates");
}

export function getTemplate(templateId: string): Promise<TemplateDetail> {
  return apiFetch<TemplateDetail>(
    `/presentations/templates/${encodeURIComponent(templateId)}`,
  );
}

export function deleteTemplate(templateId: string): Promise<{ deleted: string }> {
  return apiFetch<{ deleted: string }>(
    `/presentations/templates/${encodeURIComponent(templateId)}`,
    { method: "DELETE" },
  );
}

/** Returns the URL for a slide thumbnail image. */
export function slideThumbnailUrl(
  templateId: string,
  slideIndex: number,
): string {
  return `/api/presentations/templates/${encodeURIComponent(templateId)}/thumbnail/${slideIndex}`;
}

/* ── Generation (SSE) ───────────────────────────────────── */

export interface GenerateSSECallbacks {
  onStep: (step: string, message: string) => void;
  onSlide: (index: number, slideType: string, displayName: string) => void;
  onDone: (deckId: string) => void;
  onError: (error: string) => void;
}

export async function generatePresentation(
  templateId: string,
  topic: string,
  additionalContext: string,
  callbacks: GenerateSSECallbacks,
  signal?: AbortSignal,
): Promise<void> {
  const res = await fetch("/api/presentations/generate", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      template_id: templateId,
      topic,
      additional_context: additionalContext,
    }),
    signal,
  });

  if (!res.ok) {
    const body = await res.json().catch(() => null);
    throw new Error(body?.error ?? `Generation failed: ${res.status}`);
  }

  const reader = res.body?.getReader();
  if (!reader) throw new Error("No response body");

  const decoder = new TextDecoder();
  let buffer = "";

  while (true) {
    const { done, value } = await reader.read();
    if (done) break;

    buffer += decoder.decode(value, { stream: true });

    const lines = buffer.split("\n");
    buffer = lines.pop() ?? "";

    for (const line of lines) {
      const trimmed = line.trim();
      if (!trimmed || !trimmed.startsWith("data: ")) continue;

      const data = trimmed.slice(6);
      if (data === "[DONE]") return;

      try {
        const parsed = JSON.parse(data);
        if (parsed.event === "step") {
          callbacks.onStep(parsed.step, parsed.message);
        } else if (parsed.event === "slide") {
          callbacks.onSlide(parsed.index, parsed.slide_type, parsed.display_name);
        } else if (parsed.event === "done") {
          callbacks.onDone(parsed.deck_id);
        } else if (parsed.event === "error") {
          callbacks.onError(parsed.message);
        }
      } catch {
        // skip malformed SSE lines
      }
    }
  }
}

/* ── Deck ───────────────────────────────────────────────── */

export function getDeck(deckId: string): Promise<DeckMeta> {
  return apiFetch<DeckMeta>(
    `/presentations/deck/${encodeURIComponent(deckId)}`,
  );
}

export function deckDownloadUrl(deckId: string): string {
  return `/api/presentations/deck/${encodeURIComponent(deckId)}/download`;
}

export function deckSlidePreviewUrl(
  deckId: string,
  slideIndex: number,
): string {
  return `/api/presentations/deck/${encodeURIComponent(deckId)}/slide/${slideIndex}`;
}
