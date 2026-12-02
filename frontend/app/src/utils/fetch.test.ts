import { afterEach, describe, expect, it, vi } from 'vitest'
import { ApiError, getJson, postJson } from './fetch'
import { describeError, reportError, shownErrors } from './errors'

function respond(status: number, body: unknown, statusText = '') {
  const text = typeof body === 'string' ? body : JSON.stringify(body)
  vi.stubGlobal('fetch', vi.fn(async () => new Response(text, { status, statusText })))
}

async function failureOf(promise: Promise<unknown>): Promise<ApiError> {
  try {
    await promise
  } catch (e) {
    if (e instanceof ApiError) return e
    throw e
  }
  throw new Error('expected an ApiError')
}

afterEach(() => {
  vi.unstubAllGlobals()
  shownErrors.value = []
})

describe('getJson', () => {
  it('returns the body of a good response', async () => {
    respond(200, [{ patch: '25.1' }])
    expect(await getJson('/patch/all', 'load the patch list')).toEqual([{ patch: '25.1' }])
  })

  it('keeps the backend code and error id', async () => {
    respond(501, { detail: 'Veigar Q is not entered yet', code: 'not_entered', error_id: 'ab12cd34' })
    const error = await failureOf(postJson('/simulation/v1', {}, 'simulate the combo'))
    expect(error).toMatchObject({ what: 'simulate the combo', code: 'not_entered', status: 501, errorId: 'ab12cd34' })
  })

  it('treats an HTTPException without a code as http', async () => {
    respond(404, { detail: 'No champions found' })
    const error = await failureOf(getJson('/champion/all/9.9', 'load the champions for patch 9.9'))
    expect(error).toMatchObject({ code: 'http', detail: 'No champions found', errorId: null })
  })

  it('joins the validation errors of a 422', async () => {
    respond(422, { detail: [{ loc: ['body', 'distance'], msg: 'value is not a valid float' }] })
    const error = await failureOf(postJson('/simulation/v1', {}, 'simulate the combo'))
    expect(error.detail).toBe('body.distance: value is not a valid float')
  })

  it('survives a body that is not JSON', async () => {
    respond(502, '<html>Bad Gateway</html>', 'Bad Gateway')
    const error = await failureOf(getJson('/patch/', 'load the latest patch'))
    expect(error).toMatchObject({ code: 'http', detail: '502 Bad Gateway' })
  })

  it('reports an unreachable server as network', async () => {
    vi.stubGlobal('fetch', vi.fn(async () => { throw new TypeError('Failed to fetch') }))
    const error = await failureOf(getJson('/patch/', 'load the latest patch'))
    expect(error.code).toBe('network')
  })
})

describe('errors', () => {
  it('describes an ApiError by what was tried', () => {
    const shown = describeError(new ApiError('load the runes for patch 25.1', 'internal', 'KeyError', 500, 'ff00'))
    expect(shown).toMatchObject({ title: 'Could not load the runes for patch 25.1', errorId: 'ff00' })
    expect(shown.hint).toContain('bug')
  })

  it('describes a plain error with the fallback', () => {
    expect(describeError(new TypeError('x is undefined'), 'render the page').title).toBe('Could not render the page')
  })

  it('replaces an error with the same key instead of stacking it', () => {
    reportError(new ApiError('load the patch list', 'network', 'down'))
    reportError(new ApiError('load the patch list', 'network', 'still down'))
    expect(shownErrors.value.map(e => e.detail)).toEqual(['still down'])
  })
})
