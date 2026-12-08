import { describe, expect, it } from 'vitest'
import { AxiosError, AxiosHeaders, type AxiosResponse } from 'axios'
import { describeRequestError } from './requestError'

function failed(status: number, data: unknown): AxiosError {
  const config = { headers: new AxiosHeaders() }
  const response: AxiosResponse = { status, statusText: '', data, headers: {}, config }
  return new AxiosError(`Request failed with status code ${status}`, 'ERR_BAD_RESPONSE', config, null, response)
}

describe('describeRequestError', () => {
  it('shows the backend detail', () => {
    expect(describeRequestError(failed(500, { detail: 'Patch check failed: no PBE build' })))
      .toBe('Patch check failed: no PBE build')
  })

  it('adds the error id of an unexpected error', () => {
    expect(describeRequestError(failed(500, { detail: "KeyError: 'x'", code: 'internal', error_id: 'ab12cd34' })))
      .toBe("KeyError: 'x' (error id ab12cd34)")
  })

  it('joins the validation errors of a 422', () => {
    const detail = [{ loc: ['body', 'rate'], msg: 'ensure this value is greater than 0' }]
    expect(describeRequestError(failed(422, { detail }))).toBe('body.rate: ensure this value is greater than 0')
  })

  it('falls back to the request message without a JSON body', () => {
    expect(describeRequestError(failed(500, ''))).toBe('Request failed with status code 500')
  })

  it('describes an error that is no request error', () => {
    expect(describeRequestError(new TypeError('x is undefined'))).toBe('x is undefined')
  })
})
