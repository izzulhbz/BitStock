// The one HTTP client. Pages and components call the functions in api/endpoints.ts, never fetch.
import type { ApiErrorBody } from "./types";

export class ApiError extends Error {
  readonly status: number;
  readonly body: ApiErrorBody;

  constructor(status: number, body: ApiErrorBody) {
    super(body.error || `Request failed (${status})`);
    this.status = status;
    this.body = body;
  }

  /** Message for one form field, from either {"field": ...} or Django's {"fields": {...}}. */
  fieldMessage(name: string): string | undefined {
    if (this.body.field === name) return this.body.error;
    const list = this.body.fields?.[name];
    return list?.[0];
  }
}

let authToken: string | null = null;

/** HTTP Basic credentials for every following request (null to sign out). */
export function setCredentials(username: string | null, password?: string): void {
  authToken = username ? btoa(`${username}:${password ?? ""}`) : null;
}

export function getToken(): string | null {
  return authToken;
}

export function setToken(token: string | null): void {
  authToken = token;
}

type Method = "GET" | "POST" | "PATCH" | "PUT" | "DELETE";

export async function request<T>(method: Method, path: string, body?: unknown, signal?: AbortSignal): Promise<T> {
  const headers: Record<string, string> = { Accept: "application/json" };
  if (body !== undefined) headers["Content-Type"] = "application/json";
  if (authToken) headers.Authorization = `Basic ${authToken}`;

  let response: Response;
  try {
    response = await fetch(`/api${path}`, {
      method,
      headers,
      body: body === undefined ? undefined : JSON.stringify(body),
      signal,
    });
  } catch (err) {
    if ((err as Error).name === "AbortError") throw err;
    throw new ApiError(0, { error: "Could not reach the server. Check your connection and try again." });
  }

  const type = response.headers.get("Content-Type") ?? "";
  const data = type.includes("application/json") ? await response.json() : await response.text();
  if (!response.ok) {
    const errorBody: ApiErrorBody =
      typeof data === "object" && data !== null ? (data as ApiErrorBody) : { error: `Request failed (${response.status})` };
    throw new ApiError(response.status, errorBody);
  }
  return data as T;
}

export function query(params: Record<string, string | number | boolean | undefined | null>): string {
  const search = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value !== undefined && value !== null && value !== "") search.set(key, String(value));
  }
  const text = search.toString();
  return text ? `?${text}` : "";
}
