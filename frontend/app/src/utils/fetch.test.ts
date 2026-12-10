import { afterEach, describe, expect, it, vi } from 'vitest'
import { getJson, keepLatest, postJson } from './fetch'
import { ApiError, describeError, reportError, shownErrors } from './errors'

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
    respond(501, { detail: 'Veigar Q is not entered yet', code: 'not_entered', error_id: 'ab12cd34', action_index: 2 })
    const error = await failureOf(postJson('/simulation/v1', {}, 'simulate the combo'))
    expect(error).toMatchObject({ what: 'simulate the combo', code: 'not_entered', status: 501, errorId: 'ab12cd34', actionIndex: 2 })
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

  it('treats a server error without a JSON body as network', async () => {
    respond(502, '<html>Bad Gateway</html>', 'Bad Gateway')
    const error = await failureOf(getJson('/patch/', 'load the latest patch'))
    expect(error).toMatchObject({ code: 'network', detail: '502 Bad Gateway' })
  })

  it('reports the empty 500 of the Vite proxy for a stopped backend as network', async () => {
    respond(500, '', 'Internal Server Error')
    const error = await failureOf(getJson('/patch/', 'load the latest patch'))
    expect(error.code).toBe('network')
  })

  it('keeps a client error without a JSON body as http', async () => {
    respond(404, 'Not Found', 'Not Found')
    const error = await failureOf(getJson('/patch/', 'load the latest patch'))
    expect(error).toMatchObject({ code: 'http', detail: '404 Not Found' })
  })

  it('reports a good response that is not JSON as an ApiError', async () => {
    respond(200, '<html>index</html>')
    const error = await failureOf(getJson('/patch/', 'load the latest patch'))
    expect(error).toMatchObject({ what: 'load the latest patch', code: 'http', detail: 'the answer was not JSON' })
  })

  it('clears the error of an earlier failed try once the request succeeds', async () => {
    reportError(new ApiError('load the item classes', 'network', 'down'))
    reportError(new ApiError('load the maps', 'network', 'down'))
    respond(200, [])
    await getJson('/item/itemclass/', 'load the item classes')
    expect(shownErrors.value.map(e => e.key)).toEqual(['load the maps'])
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

describe('keepLatest', () => {
  function controlled() {
    const pending: { resolve: (v: string) => void; reject: (e: Error) => void }[] = []
    const request = keepLatest((_: string) => new Promise<string>((resolve, reject) => pending.push({ resolve, reject })))
    return { request, pending }
  }

  it('drops an older answer that arrives after a newer request', async () => {
    const { request, pending } = controlled()
    const older = request('a')
    const newer = request('b')
    pending[1].resolve('B')
    pending[0].resolve('A')
    expect(await newer).toBe('B')
    expect(await older).toBeNull()
  })

  it('drops the error of an outdated request but throws the newest one', async () => {
    const { request, pending } = controlled()
    const older = request('a')
    const newer = request('b')
    pending[0].reject(new Error('old'))
    pending[1].reject(new Error('new'))
    expect(await older).toBeNull()
    await expect(newer).rejects.toThrow('new')
  })
})
