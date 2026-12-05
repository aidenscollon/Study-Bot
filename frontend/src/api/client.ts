// The single place the front end talks to the backend.
//
// Every request goes to "/api/...". In development, Vite forwards those to the FastAPI
// server (see vite.config.ts), so the browser sees one origin and no CORS setup is needed.
// The login token is attached automatically once it is stored with setToken().

const API_BASE = '/api';
const TOKEN_KEY = 'studybot.token';

/** An error response from the backend, with its HTTP status and readable message. */
export class ApiError extends Error {
  readonly status: number;

  constructor(status: number, message: string) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
  }
}

// ---- token storage ---------------------------------------------------------
// Kept in localStorage so a page refresh keeps the student logged in. Access is
// wrapped in try/catch because storage can be unavailable (e.g. some private modes).

export function getToken(): string | null {
  try {
    return localStorage.getItem(TOKEN_KEY);
  } catch {
    return null;
  }
}

export function setToken(token: string | null): void {
  try {
    if (token) localStorage.setItem(TOKEN_KEY, token);
    else localStorage.removeItem(TOKEN_KEY);
  } catch {
    // ignore: the session just won't survive a refresh
  }
}

// ---- error messages ----------------------------------------------------------

interface ValidationIssue {
  loc?: (string | number)[];
  msg?: string;
}

/**
 * Turn FastAPI's error body into one readable sentence. FastAPI sends either
 * {"detail": "text"} or, for invalid input (422), {"detail": [{loc, msg}, ...]}.
 */
export function errorMessage(status: number, body: unknown): string {
  const detail = (body as { detail?: unknown } | null)?.detail;
  if (typeof detail === 'string' && detail) return detail;
  if (Array.isArray(detail) && detail.length) {
    return (detail as ValidationIssue[])
      .map((issue) => {
        const field = issue.loc?.filter((part) => part !== 'body').join('.');
        const msg = (issue.msg ?? 'invalid value').replace(/^Value error, /, '');
        return field ? `${field}: ${msg}` : msg;
      })
      .join('; ');
  }
  if (status === 0 || (status >= 500 && body === null)) {
    // No response at all, or a 5xx with no JSON body: in development that is Vite's
    // proxy saying the FastAPI server isn't running.
    return 'Cannot reach the server. Is the backend running?';
  }
  return `Request failed (${status})`;
}

// ---- requests ------------------------------------------------------------------

export interface RequestOptions {
  method?: 'GET' | 'POST' | 'PATCH' | 'DELETE';
  /** Sent as JSON. */
  json?: unknown;
  /** Sent as an HTML form (application/x-www-form-urlencoded), e.g. the login form. */
  form?: Record<string, string>;
  /** Sent as multipart/form-data, e.g. a file upload. */
  formData?: FormData;
  signal?: AbortSignal;
}

/**
 * Call the backend and return the parsed JSON response (undefined for 204 No Content).
 * Throws ApiError for any non-2xx response, and for network failures (status 0).
 */
export async function request<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const headers: Record<string, string> = {};
  let body: BodyInit | undefined;

  if (options.json !== undefined) {
    headers['Content-Type'] = 'application/json';
    body = JSON.stringify(options.json);
  } else if (options.form) {
    headers['Content-Type'] = 'application/x-www-form-urlencoded';
    body = new URLSearchParams(options.form);
  } else if (options.formData) {
    body = options.formData; // the browser sets the multipart boundary itself
  }

  const token = getToken();
  if (token) headers.Authorization = `Bearer ${token}`;

  let response: Response;
  try {
    response = await fetch(`${API_BASE}${path}`, {
      method: options.method ?? (body === undefined ? 'GET' : 'POST'),
      headers,
      body,
      signal: options.signal,
    });
  } catch (err) {
    if ((err as Error).name === 'AbortError') throw err;
    throw new ApiError(0, errorMessage(0, null));
  }

  if (response.status === 204) return undefined as T;

  const text = await response.text();
  let data: unknown = null;
  try {
    data = text ? JSON.parse(text) : null;
  } catch {
    data = null; // not JSON, e.g. an HTML error page from a proxy
  }

  if (!response.ok) throw new ApiError(response.status, errorMessage(response.status, data));
  return data as T;
}
