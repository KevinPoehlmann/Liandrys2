import axios from 'axios'

// The backend answers {detail, code, error_id}; the error id finds the traceback in alerts.log.
export function describeRequestError(failure: unknown): string {
  if (!axios.isAxiosError(failure)) return failure instanceof Error ? failure.message : String(failure)
  const data = failure.response?.data
  const detail = detailOf(data?.detail) ?? failure.message
  return data?.error_id ? `${detail} (error id ${data.error_id})` : detail
}

// FastAPI's request validation sends a list; our own HTTPExceptions send a string.
function detailOf(detail: unknown): string | null {
  if (typeof detail === 'string') return detail
  if (Array.isArray(detail)) return detail.map(({ loc, msg }) => `${(loc ?? []).join('.')}: ${msg}`).join('\n')
  return null
}
