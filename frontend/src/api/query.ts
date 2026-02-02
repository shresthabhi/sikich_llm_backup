import { apiFetch } from "./client";
import type { QueryRequest, QueryResult } from "@/types/api";

export function postQuery(req: QueryRequest): Promise<QueryResult> {
  return apiFetch<QueryResult>("/api/query", {
    method: "POST",
    body: JSON.stringify(req),
  });
}

export function postAgentQuery(req: QueryRequest): Promise<QueryResult> {
  return apiFetch<QueryResult>("/api/query/agent", {
    method: "POST",
    body: JSON.stringify(req),
  });
}
