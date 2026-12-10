import { ApiError, clearError, type ErrorCode } from './errors'

export function buildUrl(base: string, patch: string, params: Record<string, string | undefined> = {}) {
  const searchParams = new URLSearchParams()
  for (const [key, value] of Object.entries(params)) {
    if (value !== undefined) {
      searchParams.append(key, value)
    }
  }
  return `${base}/${patch}?${searchParams.toString()}`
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

/** Wraps a request so only the newest call's answer counts: an older one that arrives later resolves to null, and its
 * error is dropped too (clicking fast sends several simulations, their answers can overtake each other). */
export function keepLatest<A extends unknown[], T>(request: (...args: A) => Promise<T>) {
  let newest = 0
  return async (...args: A): Promise<T | null> => {
    const call = ++newest
    try {
      const value = await request(...args)
      return call === newest ? value : null
    } catch (error) {
      if (call === newest) throw error
      return null
    }
  }
}

async function requestJson<T>(url: string, what: string, init?: RequestInit): Promise<T> {
  let res: Response
  try {
    res = await fetch(url, init)
  } catch (e) {
    throw new ApiError(what, 'network', 'the server is not reachable')
  }
  if (!res.ok) throw await errorFromResponse(res, what)
  let body: T
  try {
    body = await res.json()
  } catch {
    throw new ApiError(what, 'http', 'the answer was not JSON', res.status)
  }
  clearError(what)
  return body
}

export async function errorFromResponse(res: Response, what: string): Promise<ApiError> {
  const body = await res.json().catch(() => null)
  return new ApiError(what, codeOf(body, res), detailOf(body, res), res.status, body?.error_id ?? null,
    body?.action_index ?? null)
}

// Every backend error has a JSON body. The Vite dev proxy answers 500 with an empty one while the backend is down.
function codeOf(body: any, res: Response): ErrorCode {
  if (isBackendCode(body?.code)) return body.code
  return body === null && res.status >= 500 ? 'network' : 'http'
}

function isBackendCode(code: unknown): code is ErrorCode {
  return typeof code === 'string' && ['invalid_combo', 'invalid_data', 'not_entered', 'not_supported', 'internal'].includes(code)
}

// FastAPI's request validation (422) sends a list of {loc, msg}; everything else a string.
function detailOf(body: any, res: Response): string {
  const detail = body?.detail
  if (typeof detail === 'string') return detail
  if (Array.isArray(detail)) return detail.map(d => `${(d.loc ?? []).join('.')}: ${d.msg}`).join('; ')
  return `${res.status} ${res.statusText}`.trim()
}
