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
  const safe = (init?.method ?? "GET") === "GET" && !init?.signal;
  for (let attempt = 0; ; attempt++) {
    try {
      return await requestOnce<T>(
        path,
        safe ? { ...init, signal: AbortSignal.timeout(12000) } : init,
        fallbackMessage,
      );
    } catch (error) {
      if (
        !safe ||
        attempt ||
        !(error instanceof ApiRequestError) ||
        ![0, 502, 503, 504].includes(error.status)
      )
        throw error;
      await new Promise((resolve) => setTimeout(resolve, 400));
    }
  }
}

async function requestOnce<T>(
  path: string,
  init: RequestInit | undefined,
  fallbackMessage: string,
): Promise<T> {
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
      "Unable to reach Kanasu. Check your connection and activity status.",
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
    const reference = response.headers.get("X-Diagnostic-ID");
    if (reference && /^[a-f0-9]{32}$/.test(reference))
      window.dispatchEvent(
        new CustomEvent("kanasu:diagnostic", { detail: reference }),
      );
    if (isApiErrorResponse(payload)) {
      throw new ApiRequestError(
        response.status,
        payload.code,
        payload.code === "invalid_request" && response.status === 422
          ? "Check the required fields, formats and allowed values."
          : response.status >= 500 && payload.code !== "broker_auth"
            ? payload.message +
              " Check service and activity status before continuing."
            : payload.message,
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
