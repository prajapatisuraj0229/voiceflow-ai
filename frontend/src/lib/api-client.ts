export class ApiError extends Error {
  status: number;
  code: string;

  constructor(message: string, status: number, code = "api_error") {
    super(message);
    this.status = status;
    this.code = code;
  }
}

const API_BASE_URL = (
  (import.meta.env.VITE_API_BASE_URL as string | undefined) || ""
)
  .trim()
  .replace(/\/+$/, "");

// Optional runtime session API key (kept in memory only — never hardcoded).
let sessionApiKey: string | null = null;

export function setSessionApiKey(key: string | null): void {
  sessionApiKey = key && key.trim() ? key.trim() : null;
}

export function getSessionApiKey(): string | null {
  return sessionApiKey;
}

export async function apiRequest<T>(
  path: string,
  options: RequestInit = {},
): Promise<T> {
  const controller = new AbortController();
  const timeout = window.setTimeout(() => controller.abort(), 15000);
  const headers = new Headers(options.headers);
  if (!headers.has("Content-Type") && options.body) {
    headers.set("Content-Type", "application/json");
  }
  if (sessionApiKey) {
    headers.set("X-API-Key", sessionApiKey);
  }

  try {
    const response = await fetch(`${API_BASE_URL}${path}`, {
      ...options,
      headers,
      signal: options.signal ?? controller.signal,
    });
    if (!response.ok) {
      let message = `Request failed (${response.status})`;
      let code = "http_error";
      try {
        const body = await response.json();
        if (body?.error?.message) message = body.error.message;
        if (body?.error?.code) code = body.error.code;
      } catch {
        // non-JSON response
      }
      throw new ApiError(message, response.status, code);
    }
    return (await response.json()) as T;
  } catch (err) {
    if (err instanceof ApiError) throw err;
    if (err instanceof DOMException && err.name === "AbortError") {
      throw new ApiError("Request timed out.", 408, "timeout");
    }
    throw new ApiError(
      "Unable to reach the VoiceFlow AI backend. Verify the API server is running.",
      0,
      "network_error",
    );
  } finally {
    window.clearTimeout(timeout);
  }
}
