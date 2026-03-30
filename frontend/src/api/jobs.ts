import { apiFetch } from "./client";

export interface Job {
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
  result_summary: Record<string, unknown>;
}

export function listJobs(params?: {
  job_type?: string;
  status?: string;
  limit?: number;
}): Promise<{ jobs: Job[]; count: number }> {
  const qs = new URLSearchParams();
  if (params?.job_type) qs.set("job_type", params.job_type);
  if (params?.status) qs.set("status", params.status);
  if (params?.limit) qs.set("limit", String(params.limit));
  const query = qs.toString();
  return apiFetch<{ jobs: Job[]; count: number }>(`/jobs${query ? `?${query}` : ""}`);
}

export function getRunningJobs(): Promise<{ jobs: Job[]; count: number }> {
  return apiFetch<{ jobs: Job[]; count: number }>(`/jobs/running`);
}

export function getJob(jobType: string, jobId: string): Promise<Job> {
  return apiFetch<Job>(`/jobs/${jobType}/${jobId}`);
}
