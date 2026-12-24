/** Calls to the backend. The sign-in cookie goes along by itself; writes also send the CSRF token. */

const TIMEOUT_MS = 15_000;

/** The server answered, but not with a yes. `status` is 0 when it couldn't be reached at all. */
export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
  ) {
    super(message);
  }
  /** No answer from the app: offline, or the server is down or restarting. */
  get unreachable() {
    return this.status === 0 || this.status === 502 || this.status === 504;
  }
}

let csrfToken = '';
export const setCsrfToken = (t: string) => {
  csrfToken = t;
};

type Method = 'GET' | 'POST' | 'PUT' | 'PATCH' | 'DELETE';

/** `path` is what follows /api/. A FormData body is sent as a file upload, anything else as JSON. */
export async function api<T = void>(method: Method, path: string, body?: unknown): Promise<T> {
  const file = body instanceof FormData;
  const headers: Record<string, string> = {};
  if (method !== 'GET') headers['X-CSRF-Token'] = csrfToken;
  if (body !== undefined && !file) headers['Content-Type'] = 'application/json';
  let res: Response;
  let text: string;
  try {
    res = await fetch(`./api/${path}`, {
      method,
      headers,
      body: file ? body : body === undefined ? undefined : JSON.stringify(body),
      cache: 'no-store',
      signal: AbortSignal.timeout(file ? 60_000 : TIMEOUT_MS),
    });
    text = await res.text();
  } catch {
    throw new ApiError(0, "Can't reach the app. Check your connection.");
  }
  let data: unknown;
  try {
    data = text ? JSON.parse(text) : undefined;
  } catch {
    // A crash in the backend answers in plain text. Anything else is a web page from whatever stands in for it.
    if (res.status === 500) throw new ApiError(500, 'Something went wrong in the app. Try again in a minute.');
    throw new ApiError(res.ok ? 502 : res.status, "Can't reach the app. Try again in a minute.");
  }
  if (!res.ok) {
    const detail = (data as { detail?: unknown } | undefined)?.detail;
    throw new ApiError(res.status, typeof detail === 'string' ? detail : 'Something in it was not accepted.');
  }
  return data as T;
}
