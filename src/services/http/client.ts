// ============================================================
// COURTLY — HTTP API Client
// Phase 7: Added configurable request timeouts via AbortController.
// All existing connectivity, auth, and error-parsing behavior preserved.
// ============================================================

import { writeStoredAuthToken } from './auth-token-storage.mjs';
import { shouldInvalidateAuthToken } from './auth-token-storage.mjs';

let cookieSessionAvailable = false;
let csrfToken: string | null = null;

/** Sentinel error name used to distinguish client-side timeouts from other abort causes. */
export const COURTLY_TIMEOUT_ERROR = 'CourtroomRequestTimeout';

export class ApiRequestError extends Error {
  constructor(
    message: string,
    public readonly method: string,
    public readonly url: string,
    public readonly status: number,
    public readonly responseBody: string,
  ) {
    super(message);
    this.name = 'ApiRequestError';
  }
}

export function setAuthToken(token: string | null): void {
  cookieSessionAvailable = Boolean(token);
  if (typeof window !== 'undefined') {
    writeStoredAuthToken(null, window);
    if (token) window.dispatchEvent(new Event('courtly:auth-token-set'));
  }
  if (!token) csrfToken = null;
}

export function getAuthToken(): string | null {
  return cookieSessionAvailable ? 'cookie-session' : null;
}

export function getStoredAuthToken(): string | null {
  if (typeof window === 'undefined') return null;
  writeStoredAuthToken(null, window);
  return null;
}

export function setCsrfToken(token: string | null): void {
  csrfToken = token;
}

export function getCsrfToken(): string | null {
  return csrfToken;
}

export function getApiBaseUrl(): string {
  const envUrl = process.env.NEXT_PUBLIC_API_URL;
  // The merged Courtly checkout uses port 8001. A leftover local
  // NEXT_PUBLIC_API_URL=...:8000 points this frontend at the legacy checkout,
  // which cannot evaluate a session concluded before Stage 5. Allow an
  // explicit NEXT_PUBLIC_COURTLY_API_PORT override for local setups.
  const localApiPort = process.env.NEXT_PUBLIC_COURTLY_API_PORT || '8001';

  // In browser environments, align the target host with the current origin host when appropriate
  if (typeof window !== 'undefined' && window.location) {
    const originHost = window.location.hostname;
    const protocol = window.location.protocol || 'http:';

    if (envUrl) {
      try {
        const parsed = new URL(envUrl);
        const configuredPort = parsed.port || localApiPort;
        const port = configuredPort === '8000' ? localApiPort : configuredPort;

        // Only adapt local/loopback environment targets; never tamper with external/production domains
        const isLocalTarget = parsed.hostname === '127.0.0.1' || parsed.hostname === 'localhost';

        if (isLocalTarget) {
          // If frontend is accessed via localhost, use localhost
          if (originHost === 'localhost') {
            return `${protocol}//localhost:${port}`;
          }
          // If frontend is accessed via 127.0.0.1, use 127.0.0.1
          if (originHost === '127.0.0.1') {
            return `${protocol}//127.0.0.1:${port}`;
          }
          // If frontend is accessed via LAN IP (e.g. 192.168.x.x, 10.x.x.x), use the LAN host
          if (
            originHost.startsWith('192.168.') ||
            originHost.startsWith('10.') ||
            originHost.startsWith('172.')
          ) {
            return `${protocol}//${originHost}:${port}`;
          }
        }
      } catch {
        // Fall back to envUrl
      }
      return envUrl;
    }

    return `${protocol}//${originHost}:${localApiPort}`;
  }

  return envUrl || `http://127.0.0.1:${localApiPort}`;
}

/**
 * Options extending the standard RequestInit for Courtly-specific concerns.
 *
 * - `timeoutMs`: Client-side abort timeout in milliseconds (default: 90 000).
 *   Set to 0 to disable. This is a client-side guard only; it does not cancel
 *   backend LLM processing that is already underway.
 * - `signal`: Caller-supplied AbortSignal. If provided it is merged with the
 *   internal timeout signal so that either the caller or the timeout can abort.
 */
export interface ApiFetchOptions extends RequestInit {
  timeoutMs?: number;
  signal?: AbortSignal;
}

/**
 * Returns true when an error was produced by the client-side timeout rather
 * than a genuine network failure or HTTP error response.
 */
export function isTimeoutError(err: unknown): boolean {
  if (err instanceof Error) {
    return err.name === COURTLY_TIMEOUT_ERROR;
  }
  return false;
}

export async function apiFetch<T>(
  path: string,
  options: ApiFetchOptions = {},
  token?: string | null
): Promise<T> {
  const baseUrl = getApiBaseUrl();
  const cleanPath = path.startsWith('/') ? path : `/${path}`;
  const url = `${baseUrl}${cleanPath}`;

  const headers = new Headers(options.headers || {});

  if (!headers.has('Content-Type') && options.body && !(options.body instanceof FormData)) {
    headers.set('Content-Type', 'application/json');
  }

  const effectiveAuth = token !== undefined ? Boolean(token) : cookieSessionAvailable;
  const method = (options.method || 'GET').toUpperCase();
  if (
    effectiveAuth &&
    !['GET', 'HEAD', 'OPTIONS', 'TRACE'].includes(method) &&
    csrfToken &&
    !headers.has('X-CSRF-Token')
  ) {
    headers.set('X-CSRF-Token', csrfToken);
  }

  // ── Timeout via AbortController ─────────────────────────────────────────
  // Default: 90 seconds for long-running courtroom requests (LLM orchestration).
  // Callers may pass a lower value for quick read requests or 0 to disable.
  const timeoutMs = options.timeoutMs !== undefined ? options.timeoutMs : 90_000;

  let timeoutId: ReturnType<typeof setTimeout> | null = null;
  let internalController: AbortController | null = null;
  let effectiveSignal: AbortSignal | undefined;

  if (timeoutMs > 0) {
    internalController = new AbortController();

    if (options.signal) {
      // Merge caller signal with internal timeout signal.
      // If either aborts first, the fetch is cancelled.
      if (options.signal.aborted) {
        // Already aborted before we started — reject immediately.
        const err = new DOMException('The operation was aborted.', 'AbortError');
        throw err;
      }
      // Forward caller abort to our internal controller.
      options.signal.addEventListener('abort', () => {
        internalController?.abort(options.signal?.reason);
      });
      effectiveSignal = internalController.signal;
    } else {
      effectiveSignal = internalController.signal;
    }

    timeoutId = setTimeout(() => {
      const timeoutErr = new DOMException(
        `Courtly request to ${path} timed out after ${timeoutMs / 1000} seconds. ` +
          'The AI courtroom service is taking longer than expected. Please try again.',
        COURTLY_TIMEOUT_ERROR
      );
      internalController?.abort(timeoutErr);
    }, timeoutMs);
  } else if (options.signal) {
    effectiveSignal = options.signal;
  }

  // Build fetch options — exclude our custom fields from the native RequestInit
  const { timeoutMs: _tm, signal: _sig, ...nativeOptions } = options;
  void _tm;
  void _sig;

  let response: Response;
  try {
    response = await fetch(url, {
      ...nativeOptions,
      credentials: options.credentials ?? 'include',
      headers,
      ...(effectiveSignal ? { signal: effectiveSignal } : {}),
    });
  } catch (fetchErr: unknown) {
    if (timeoutId) clearTimeout(timeoutId);

    // Distinguish our timeout abort from an external cancel or network failure.
    if (fetchErr instanceof DOMException && fetchErr.name === COURTLY_TIMEOUT_ERROR) {
      const timeoutError = new Error(fetchErr.message);
      timeoutError.name = COURTLY_TIMEOUT_ERROR;
      throw timeoutError;
    }

    if (fetchErr instanceof DOMException && fetchErr.name === 'AbortError') {
      // Caller-initiated cancellation — re-throw as-is.
      throw fetchErr;
    }

    const isNetworkError = fetchErr instanceof TypeError;
    const rawMsg = fetchErr instanceof Error ? fetchErr.message : String(fetchErr);

    // Distinguish network connection / CORS failures from HTTP status responses
    if (
      isNetworkError ||
      rawMsg.toLowerCase().includes('failed to fetch') ||
      rawMsg.toLowerCase().includes('networkerror') ||
      rawMsg.toLowerCase().includes('load failed')
    ) {
      const currentOrigin = typeof window !== 'undefined' ? window.location.origin : 'client';
      throw new Error(
        `Unable to connect to Courtly backend at ${url}. Please verify that the backend server is running and accessible from ${currentOrigin}.`
      );
    }
    throw fetchErr;
  } finally {
    if (timeoutId) clearTimeout(timeoutId);
  }

  if (!response.ok) {
    if (shouldInvalidateAuthToken(response.status) && effectiveAuth) {
      setAuthToken(null);
      if (typeof window !== 'undefined') {
        window.dispatchEvent(new Event('courtly:auth-invalid'));
      }
    }
    let detailMessage = response.statusText;
    let responseBody = '';
    try {
      responseBody = await response.text();
      if (responseBody) {
        const errorData = JSON.parse(responseBody);
        if (typeof errorData?.detail === 'string') {
          detailMessage = errorData.detail;
        } else if (Array.isArray(errorData?.detail)) {
          detailMessage = errorData.detail
            .map((d: { msg?: string; loc?: string[] }) => d.msg || JSON.stringify(d))
            .join('; ');
        } else if (errorData?.message) {
          detailMessage = errorData.message;
        } else if (errorData) {
          detailMessage = JSON.stringify(errorData);
        }
      }
    } catch {
      if (responseBody) detailMessage = responseBody;
    }

    const method = (options.method || 'GET').toUpperCase();
    throw new ApiRequestError(
      `HTTP ${response.status}: ${detailMessage}`,
      method,
      url,
      response.status,
      responseBody,
    );
  }

  if (response.status === 204) {
    return null as unknown as T;
  }

  return (await response.json()) as T;
}

/** Fetch a protected file response using Courtly's same-site cookie session. */
export async function apiFetchBlob(path: string): Promise<Blob> {
  const baseUrl = getApiBaseUrl();
  const cleanPath = path.startsWith('/') ? path : `/${path}`;
  const url = `${baseUrl}${cleanPath}`;
  const response = await fetch(url, { method: 'GET', credentials: 'include' });
  if (!response.ok) {
    const body = await response.text().catch(() => '');
    let message = response.statusText || 'Download failed.';
    try {
      const parsed = JSON.parse(body) as { detail?: string };
      if (parsed.detail) message = parsed.detail;
    } catch {
      if (body) message = body;
    }
    throw new ApiRequestError(`HTTP ${response.status}: ${message}`, 'GET', url, response.status, body);
  }
  return response.blob();
}
