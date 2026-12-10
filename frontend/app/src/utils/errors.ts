import { ref } from 'vue'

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
    public errorId: string | null = null,
    public actionIndex: number | null = null  // the failing entry of the request's combo, when the backend knows it
  ) {
    super(`Could not ${what}: ${detail}`)
    this.name = 'ApiError'
  }
}

export interface ShownError {
  key: string
  title: string
  detail: string
  hint: string | null
  errorId: string | null
}

const HINTS: Record<ErrorCode, string | null> = {
  invalid_combo: 'The combo is not possible like this. Change the combo or the build.',
  invalid_data: 'The entered data is broken. It needs fixing in the admin editor.',
  not_entered: 'This is not entered yet. Remove it from the combo or enter it in the admin editor.',
  not_supported: 'The simulation cannot do this yet.',
  internal: 'This is a bug. The error id finds it in the backend logs.',
  network: 'Is the backend running?',
  http: null
}

export function describeError(error: unknown, fallbackWhat = 'run the page'): ShownError {
  if (error instanceof ApiError) {
    return {
      key: error.what,
      title: `Could not ${error.what}`,
      detail: error.detail,
      hint: HINTS[error.code],
      errorId: error.errorId
    }
  }
  const detail = error instanceof Error ? `${error.name}: ${error.message}` : String(error)
  const hint = 'This is a bug in the UI. The browser console has the stack trace.'
  return { key: `${fallbackWhat}: ${detail}`, title: `Could not ${fallbackWhat}`, detail, hint, errorId: null }
}

// One shared list for the error bar. A new error replaces an older one with the same key, so a retry doesn't stack.
export const shownErrors = ref<ShownError[]>([])

export function reportError(error: unknown, fallbackWhat?: string): void {
  const shown = describeError(error, fallbackWhat)
  shownErrors.value = [...shownErrors.value.filter(e => e.key !== shown.key), shown]
}

export function clearError(key: string): void {
  shownErrors.value = shownErrors.value.filter(e => e.key !== key)
}
