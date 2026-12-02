export function buildUrl(base: string, patch: string, params: Record<string, string | undefined> = {}) {
  const searchParams = new URLSearchParams()
  for (const [key, value] of Object.entries(params)) {
    if (value !== undefined) {
      searchParams.append(key, value)
    }
  }
  return `${base}/${patch}?${searchParams.toString()}`
}

// The backend's codes (ErrorCode in models/enums.py), plus the failures that never reach it.
export type ErrorCode =
  | 'invalid_combo' | 'invalid_data' | 'not_entered' | 'not_supported' | 'internal'
  | 'network' | 'http'

export class ApiError extends Error {
  constructor(
    public what: string,  // what the UI tried, e.g. "load items for patch 25.1"
    public code: ErrorCode,
    public detail: string,
    public status: number | null = null,
    public errorId: string | null = null
  ) {
    super(`Could not ${what}: ${detail}`)
    this.name = 'ApiError'
  }
}

export async function getJson<T = any>(url: string, what: string): Promise<T> {
  return requestJson<T>(url, what)
}

export async function postJson<T = any>(url: string, body: unknown, what: string): Promise<T> {
  return requestJson<T>(url, what, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body)
  })
}

async function requestJson<T>(url: string, what: string, init?: RequestInit): Promise<T> {
  let res: Response
  try {
    res = await fetch(url, init)
  } catch (e) {
    throw new ApiError(what, 'network', 'the server is not reachable')
  }
  if (!res.ok) throw await errorFromResponse(res, what)
  return res.json()
}

export async function errorFromResponse(res: Response, what: string): Promise<ApiError> {
  const body = await res.json().catch(() => null)
  const code = isBackendCode(body?.code) ? body.code : 'http'
  return new ApiError(what, code, detailOf(body, res), res.status, body?.error_id ?? null)
}

function isBackendCode(code: unknown): code is ErrorCode {
  return typeof code === 'string' && ['invalid_combo', 'invalid_data', 'not_entered', 'not_supported', 'internal'].includes(code)
}

// FastAPI's request validation (422) sends a list of {loc, msg}; everything else a string.
function detailOf(body: any, res: Response): string {
  const detail = body?.detail
  if (typeof detail === 'string') return detail
  if (Array.isArray(detail)) return detail.map(d => `${(d.loc ?? []).join('.')}: ${d.msg}`).join('; ')
  // The Vite proxy answers 502/504 without a JSON body while the backend is down.
  return `${res.status} ${res.statusText}`.trim()
}
