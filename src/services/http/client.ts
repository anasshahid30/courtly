// ============================================================
// COURTLY — HTTP API Client
// ============================================================

let inMemoryToken: string | null = null;

export function setAuthToken(token: string | null): void {
  inMemoryToken = token;
}

export function getAuthToken(): string | null {
  return inMemoryToken;
}

export function getApiBaseUrl(): string {
  const envUrl = process.env.NEXT_PUBLIC_API_URL;

  // In browser environments, align the target host with the current origin host when appropriate
  if (typeof window !== 'undefined' && window.location) {
    const originHost = window.location.hostname;
    if (envUrl) {
      try {
        const parsed = new URL(envUrl);
        // Align localhost vs 127.0.0.1 to avoid unnecessary cross-origin preflight complications
        if (
          (originHost === 'localhost' && parsed.hostname === '127.0.0.1') ||
          (originHost === '127.0.0.1' && parsed.hostname === 'localhost')
        ) {
          return `${parsed.protocol}//${originHost}:${parsed.port || '8000'}`;
        }
        // If the frontend is loaded over a local network IP (e.g., 192.168.x.x), use that IP
        if (
          originHost !== 'localhost' &&
          originHost !== '127.0.0.1' &&
          (parsed.hostname === '127.0.0.1' || parsed.hostname === 'localhost')
        ) {
          return `${parsed.protocol}//${originHost}:${parsed.port || '8000'}`;
        }
      } catch {
        // Fall back to envUrl
      }
      return envUrl;
    }
    return `http://${originHost}:8000`;
  }

  return envUrl || 'http://127.0.0.1:8000';
}

export async function apiFetch<T>(
  path: string,
  options: RequestInit = {},
  token?: string | null
): Promise<T> {
  const baseUrl = getApiBaseUrl();
  const cleanPath = path.startsWith('/') ? path : `/${path}`;
  const url = `${baseUrl}${cleanPath}`;

  const headers = new Headers(options.headers || {});

  if (!headers.has('Content-Type') && options.body && !(options.body instanceof FormData)) {
    headers.set('Content-Type', 'application/json');
  }

  const effectiveToken = token !== undefined ? token : inMemoryToken;
  if (effectiveToken && !headers.has('Authorization')) {
    headers.set('Authorization', `Bearer ${effectiveToken}`);
  }

  let response: Response;
  try {
    response = await fetch(url, {
      ...options,
      headers,
    });
  } catch (fetchErr: unknown) {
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
  }

  if (!response.ok) {
    let detailMessage = response.statusText;
    try {
      const errorData = await response.json();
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
    } catch {
      try {
        const text = await response.text();
        if (text) detailMessage = text;
      } catch {
        // fallback to statusText
      }
    }

    throw new Error(`HTTP ${response.status}: ${detailMessage}`);
  }

  if (response.status === 204) {
    return null as unknown as T;
  }

  return (await response.json()) as T;
}
