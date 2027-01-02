import type { LookupStatusKind } from "./types";

export interface ClassifiedError {
  status: LookupStatusKind;
  message: string;
}

export function classifyLookupError(error: unknown, httpStatus?: number): ClassifiedError {
  if (httpStatus === 429) {
    return {
      status: "rate_limit",
      message: "The public lookup service is rate-limiting requests. Wait a moment and try again.",
    };
  }
  if (httpStatus === 403 || httpStatus === 401) {
    return {
      status: "forbidden",
      message: "The public lookup service refused this request. Trying another public source.",
    };
  }
  if (httpStatus && httpStatus >= 500) {
    return {
      status: "upstream",
      message: "The public lookup service had a server error. Trying another public source.",
    };
  }

  const text = error instanceof Error ? error.message.toLowerCase() : String(error ?? "").toLowerCase();
  if (text.includes("abort") || text.includes("timeout") || text.includes("timed out")) {
    return {
      status: "timeout",
      message: "The public lookup timed out. Check your connection and try again.",
    };
  }
  if (text.includes("429") || text.includes("rate")) {
    return {
      status: "rate_limit",
      message: "The public lookup service is rate-limiting requests. Wait a moment and try again.",
    };
  }
  if (text.includes("403") || text.includes("forbidden") || text.includes("blocked")) {
    return {
      status: "forbidden",
      message: "A public lookup source blocked this request. Trying another public source.",
    };
  }
  return {
    status: "network",
    message: "Could not reach a public lookup service. Check your connection and try again.",
  };
}

export async function fetchWithTimeout(
  fetchImpl: typeof fetch,
  url: string,
  init: RequestInit,
  timeoutMs: number,
): Promise<Response> {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeoutMs);
  try {
    return await fetchImpl(url, { ...init, signal: controller.signal });
  } catch (error) {
    if (error instanceof Error && error.name === "AbortError") {
      throw new Error("timeout");
    }
    throw error;
  } finally {
    clearTimeout(timer);
  }
}

export interface EndpointAttempt<T> {
  endpoint: string;
  ok: boolean;
  status?: LookupStatusKind;
  message?: string;
  value?: T;
}

export async function tryEndpoints<T>(
  endpoints: string[],
  worker: (endpoint: string) => Promise<T>,
): Promise<{ value: T; endpoint: string; attempts: EndpointAttempt<T>[] }> {
  const attempts: EndpointAttempt<T>[] = [];
  let lastError: ClassifiedError = {
    status: "network",
    message: "No public lookup source was available.",
  };

  for (const endpoint of endpoints) {
    try {
      const value = await worker(endpoint);
      attempts.push({ endpoint, ok: true, value });
      return { value, endpoint, attempts };
    } catch (error) {
      const classified = classifyLookupError(error);
      lastError = classified;
      attempts.push({
        endpoint,
        ok: false,
        status: classified.status,
        message: classified.message,
      });
    }
  }

  const failure = new Error(lastError.message) as Error & { status: LookupStatusKind };
  failure.status = lastError.status;
  throw failure;
}
