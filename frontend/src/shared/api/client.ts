// Frozen API client wrapper around fetch with Bearer token injection and typed ApiError.

import type { ApiErrorPayload } from "../types/api";

export const API_BASE = "/api/v1";
export const DEFAULT_EVENT_ID = "evt_default";
const TOKEN_STORAGE_KEY = "nell_m0_token";
const ACTIVE_EVENT_STORAGE_KEY = "nell_v3_active_event_id";

let activeEventIdCache: string | null = null;

function normalizeEventId(id: string | null | undefined): string {
  const trimmed = (id ?? "").trim();
  return trimmed || DEFAULT_EVENT_ID;
}

export function getActiveEventId(): string {
  if (activeEventIdCache !== null) return activeEventIdCache;
  try {
    activeEventIdCache = normalizeEventId(
      localStorage.getItem(ACTIVE_EVENT_STORAGE_KEY)
    );
  } catch {
    activeEventIdCache = DEFAULT_EVENT_ID;
  }
  return activeEventIdCache;
}

export function setActiveEventId(eventId: string): void {
  const normalized = normalizeEventId(eventId);
  activeEventIdCache = normalized;
  try {
    if (normalized === DEFAULT_EVENT_ID) {
      localStorage.removeItem(ACTIVE_EVENT_STORAGE_KEY);
    } else {
      localStorage.setItem(ACTIVE_EVENT_STORAGE_KEY, normalized);
    }
  } catch {
    // Ignore storage errors.
  }
}

function shouldAttachEventId(path: string): boolean {
  const current = getActiveEventId();
  if (current === DEFAULT_EVENT_ID) return false;
  if (path === "/admin" || path.startsWith("/admin/")) return false;
  if (path === "/auth" || path.startsWith("/auth/")) return false;
  if (
    path === "/events" ||
    (path.startsWith("/events/") && !path.startsWith("/events/log"))
  ) {
    return false;
  }
  if (path === "/charter") return false;
  if (path === "/complaints" || path.startsWith("/complaints/")) return false;
  if (path === "/trainings" || path.startsWith("/trainings/")) return false;
  if (path.startsWith("/staff/")) return false;
  if (path.startsWith("/community/")) return false;
  if (path === "/volunteer/me/certificate") return false;
  return true;
}

export class ApiError extends Error {
  readonly status: number;
  readonly code: string;
  readonly details: Record<string, unknown>;

  constructor(
    status: number,
    code: string,
    message: string,
    details: Record<string, unknown> = {}
  ) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
    this.details = details;
  }
}

export function getToken(): string | null {
  try {
    return localStorage.getItem(TOKEN_STORAGE_KEY);
  } catch {
    return null;
  }
}

export function setToken(token: string): void {
  try {
    localStorage.setItem(TOKEN_STORAGE_KEY, token);
  } catch {
    // Ignore storage errors (e.g. private browsing restrictions).
  }
}

export function clearToken(): void {
  try {
    localStorage.removeItem(TOKEN_STORAGE_KEY);
  } catch {
    // Ignore storage errors.
  }
}

export interface RequestOptions {
  method?: "GET" | "POST" | "PUT" | "PATCH" | "DELETE";
  json?: unknown;
  formData?: FormData;
  query?: Record<string, string | number | boolean | undefined | null>;
}

function buildUrl(path: string, query?: RequestOptions["query"]): string {
  const url = `${API_BASE}${path}`;
  const params = new URLSearchParams();
  if (query) {
    for (const [key, value] of Object.entries(query)) {
      if (value !== undefined && value !== null && value !== "") {
        params.set(key, String(value));
      }
    }
  }
  if (!params.has("event_id") && shouldAttachEventId(path)) {
    params.set("event_id", getActiveEventId());
  }
  const qs = params.toString();
  return qs ? `${url}?${qs}` : url;
}

export async function apiRequest<T>(
  path: string,
  options: RequestOptions = {}
): Promise<T> {
  const { method = "GET", json, formData, query } = options;
  const headers = new Headers();
  const token = getToken();
  if (token) {
    headers.set("Authorization", `Bearer ${token}`);
  }

  let body: BodyInit | undefined;
  if (formData !== undefined) {
    body = formData;
  } else if (json !== undefined) {
    headers.set("Content-Type", "application/json");
    body = JSON.stringify(json);
  }

  let response: Response;
  try {
    response = await fetch(buildUrl(path, query), {
      method,
      headers,
      body,
    });
  } catch {
    throw new ApiError(
      0,
      "NETWORK_ERROR",
      "Could not reach the server. Please check your connection and make sure the backend is running."
    );
  }

  if (response.status === 204) {
    return undefined as T;
  }

  if (!response.ok) {
    let parsed: Partial<ApiErrorPayload> | null = null;
    try {
      parsed = (await response.json()) as Partial<ApiErrorPayload>;
    } catch {
      parsed = null;
    }
    const err = parsed?.error;
    throw new ApiError(
      response.status,
      err?.code ?? `HTTP_${response.status}`,
      err?.message ?? "Request failed. Please try again.",
      err?.details ?? {}
    );
  }

  return (await response.json()) as T;
}

function parseContentDispositionFilename(
  header: string | null
): string | null {
  if (!header) return null;
  const utf8Match = header.match(/filename\*=UTF-8''([^;]+)/i);
  if (utf8Match?.[1]) {
    try {
      return decodeURIComponent(utf8Match[1].trim().replace(/^"|"$/g, ""));
    } catch {
      return utf8Match[1].trim().replace(/^"|"$/g, "");
    }
  }
  const match = header.match(/filename="?([^";]+)"?/i);
  return match?.[1]?.trim() || null;
}

export async function apiRequestBlob(
  path: string,
  options: Pick<RequestOptions, "query"> = {}
): Promise<{ blob: Blob; filename: string | null }> {
  const headers = new Headers();
  const token = getToken();
  if (token) {
    headers.set("Authorization", `Bearer ${token}`);
  }

  let response: Response;
  try {
    response = await fetch(buildUrl(path, options.query), {
      method: "GET",
      headers,
    });
  } catch {
    throw new ApiError(
      0,
      "NETWORK_ERROR",
      "Could not reach the server. Please check your connection and make sure the backend is running."
    );
  }

  if (!response.ok) {
    let parsed: Partial<ApiErrorPayload> | null = null;
    try {
      parsed = (await response.json()) as Partial<ApiErrorPayload>;
    } catch {
      parsed = null;
    }
    const err = parsed?.error;
    throw new ApiError(
      response.status,
      err?.code ?? `HTTP_${response.status}`,
      err?.message ?? "Request failed. Please try again.",
      err?.details ?? {}
    );
  }

  const blob = await response.blob();
  const filename = parseContentDispositionFilename(
    response.headers.get("Content-Disposition")
  );
  return { blob, filename };
}
