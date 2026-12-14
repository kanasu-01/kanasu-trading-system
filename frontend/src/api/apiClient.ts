import type { ApiErrorResponse } from "@/types/api";

// Authentication is strictly same-origin, including development proxies.
export const API_BASE_URL = "/api";

export class ApiRequestError extends Error {
  readonly status: number;
  readonly code: string;
  readonly retryAfter?: number;

  constructor(
    status: number,
    code: string,
    message: string,
    retryAfter?: number,
  ) {
    super(message);

    this.name = "ApiRequestError";
    this.status = status;
    this.retryAfter = retryAfter;
    this.code = code;
  }
}

function isApiErrorResponse(value: unknown): value is ApiErrorResponse {
  if (typeof value !== "object" || value === null) {
    return false;
  }

  const candidate = value as Record<string, unknown>;

  return (
    typeof candidate.code === "string" && typeof candidate.message === "string"
  );
}

async function readJson(response: Response): Promise<unknown> {
  const text = await response.text();

  if (!text) {
    return null;
  }

  try {
    return JSON.parse(text);
  } catch {
    return null;
  }
}

export async function apiRequest<T>(
  path: string,
  init: RequestInit | undefined,
  fallbackMessage: string,
): Promise<T> {
  if (path.startsWith("/auth/") && window.location.protocol !== "https:") {
    throw new ApiRequestError(
      403,
      "https_required",
      "Open Kanasu using HTTPS.",
    );
  }
  let response: Response;

  try {
    response = await fetch(`${API_BASE_URL}${path}`, {
      ...init,
      credentials: "same-origin",
      redirect: "error",
      cache: "no-store",
      headers: { ...init?.headers, "X-Kanasu": "1" },
    });
  } catch {
    throw new ApiRequestError(
      0,
      "network_error",
      "Unable to reach application API",
    );
  }

  const payload = await readJson(response).catch(() => {
    throw new ApiRequestError(
      0,
      "network_error",
      "Connection interrupted. Check server status.",
    );
  });
  if (response.status === 401 && path !== "/auth/login") {
    window.dispatchEvent(new Event("kanasu:expired"));
  }

  if (!response.ok) {
    if (isApiErrorResponse(payload)) {
      throw new ApiRequestError(
        response.status,
        payload.code,
        payload.message,
        Number(response.headers.get("retry-after")) || undefined,
      );
    }

    throw new ApiRequestError(
      response.status,
      "api_request_failed",
      fallbackMessage,
    );
  }

  const contentType = response.headers.get("content-type")?.toLowerCase() ?? "";

  if (!contentType.includes("application/json") || payload === null) {
    throw new ApiRequestError(
      response.status,
      "invalid_api_response",
      "Application API returned an invalid response",
    );
  }

  return payload as T;
}
