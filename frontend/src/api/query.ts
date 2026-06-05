import { apiFetch } from "./client";
import type { QueryRequest, QueryResult, SourceItem, AgentStep } from "@/types/api";

export function postQuery(req: QueryRequest): Promise<QueryResult> {
  return apiFetch<QueryResult>("/query", {
    method: "POST",
    body: JSON.stringify(req),
  });
}

export function postAgentQuery(req: QueryRequest): Promise<QueryResult> {
  return apiFetch<QueryResult>("/query/agent", {
    method: "POST",
    body: JSON.stringify(req),
  });
}

/** Consume an SSE stream from the query endpoints. */
export async function streamQuery(
  req: QueryRequest,
  agentMode: boolean,
  onToken: (token: string) => void,
  onSources: (sources: SourceItem[]) => void,
  onError: (err: string) => void,
  signal?: AbortSignal,
  onStep?: (step: AgentStep) => void,
  /** Called once at the end of an anonymized stream with the fully-redacted answer. */
  onAnswerPatch?: (redactedAnswer: string) => void,
  /** Called once at the end with the indices of sources the LLM cited inline ([N]). */
  onCitedIndices?: (citedIndices: number[]) => void,
): Promise<void> {
  const endpoint = agentMode ? "/api/query/agent/stream" : "/api/query/stream";

  const res = await fetch(endpoint, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(req),
    signal,
  });

  if (!res.ok) {
    throw new Error(`Stream request failed: ${res.status}`);
  }

  const reader = res.body?.getReader();
  if (!reader) throw new Error("No response body");

  const decoder = new TextDecoder();
  let buffer = "";

  while (true) {
    const { done, value } = await reader.read();
    if (done) break;

    buffer += decoder.decode(value, { stream: true });

    // Process complete SSE lines
    const lines = buffer.split("\n");
    buffer = lines.pop() ?? "";

    for (const line of lines) {
      const trimmed = line.trim();
      if (!trimmed || !trimmed.startsWith("data: ")) continue;

      const data = trimmed.slice(6);
      if (data === "[DONE]") return;

      try {
        const parsed = JSON.parse(data);
        if (parsed.step && onStep) onStep(parsed.step);
        if (parsed.token) onToken(parsed.token);
        if (parsed.sources) onSources(parsed.sources);
        if (parsed.error) onError(parsed.error);
        // answer_patch: replaces streamed tokens with normalized/redacted answer
        if (parsed.answer_patch && onAnswerPatch) onAnswerPatch(parsed.answer_patch);
        // cited_indices: subset of sources the LLM referenced via inline [N] markers
        if (parsed.cited_indices && onCitedIndices) onCitedIndices(parsed.cited_indices);
      } catch {
        // skip malformed SSE lines
      }
    }
  }
}
