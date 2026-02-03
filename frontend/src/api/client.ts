import type { APIResponse } from "@/types/api";

class ApiError extends Error {
  status: number;

  constructor(status: number, message: string) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

// Prepend /api to all API requests
const apiPath = (path: string) => `/api${path}`;

export async function apiFetch<T>(
  path: string,
  init?: RequestInit,
): Promise<T> {
  const res = await fetch(apiPath(path), {
    ...init,
    headers: {
      "Content-Type": "application/json",
      ...init?.headers,
    },
  });

  if (!res.ok) {
    const body = await res.json().catch(() => null);
    throw new ApiError(
      res.status,
      body?.error ?? `Request failed: ${res.status}`,
    );
  }

  const json: APIResponse<T> = await res.json();

  if (!json.success) {
    throw new ApiError(400, json.error ?? "Unknown API error");
  }

  return json.data as T;
}

export async function apiUpload<T>(
  path: string,
  formData: FormData,
): Promise<T> {
  const res = await fetch(apiPath(path), {
    method: "POST",
    body: formData,
  });

  if (!res.ok) {
    const body = await res.json().catch(() => null);
    throw new ApiError(
      res.status,
      body?.error ?? `Upload failed: ${res.status}`,
    );
  }

  const json: APIResponse<T> = await res.json();

  if (!json.success) {
    throw new ApiError(400, json.error ?? "Unknown API error");
  }

  return json.data as T;
}

export { ApiError };
