import { describe, it, expect, vi, beforeEach } from 'vitest'
import axios from 'axios'
import {
  BackendError,
  backendRequest,
  getMetaDataStandard,
  isBackendUrl,
} from './index'

vi.mock('axios')

describe('backendRequest', () => {
  beforeEach(() => {
    vi.clearAllMocks()
  })

  it('resolves with the axios response on success', async () => {
    const response = { data: { ok: true }, status: 200 }
    vi.mocked(axios).mockResolvedValue(response as never)

    const result = await backendRequest({ method: 'GET', url: '/x' })

    expect(result).toEqual(response)
    expect(axios).toHaveBeenCalledWith({ method: 'GET', url: '/x' })
  })

  it('rejects with a BackendError carrying status, data and the detail as message', async () => {
    vi.mocked(axios).mockRejectedValue({
      response: { status: 404, data: { detail: 'not found' } },
    } as never)

    await expect(
      backendRequest({ method: 'GET', url: '/missing' })
    ).rejects.toSatisfy(
      (error) =>
        error instanceof BackendError &&
        error.status === 404 &&
        error.data === 'not found' &&
        error.message === 'not found'
    )
  })

  it('falls back to status 0 on network errors (no response from server)', async () => {
    vi.mocked(axios).mockRejectedValue({} as never)

    await expect(
      backendRequest({ method: 'GET', url: '/x' })
    ).rejects.toMatchObject({
      status: 0,
      data: 'Er is iets misgegaan.',
    })
  })

  it('preserves a FastAPI 422 detail array unchanged (callers .map() over it)', async () => {
    // store/form-data.ts handleValidationError reads data as the raw
    // `[{loc, msg, type}]` array to pull out field titles for the snackbar
    // list-notification. Flattening to a string here would crash with
    // "response.data.map is not a function".
    const detail = [
      { loc: ['body', 'name'], msg: 'field required', type: 'missing' },
      { loc: ['body', 'org_id'], msg: 'not a valid string', type: 'str' },
    ]
    vi.mocked(axios).mockRejectedValue({
      response: { status: 422, data: { detail } },
    } as never)

    await expect(
      backendRequest({ method: 'POST', url: '/x' })
    ).rejects.toMatchObject({
      status: 422,
      data: detail,
    })
  })

  it('uses the generic fallback when the response has no detail field', async () => {
    vi.mocked(axios).mockRejectedValue({
      response: { status: 500, data: {} },
    } as never)

    await expect(
      backendRequest({ method: 'GET', url: '/x' })
    ).rejects.toMatchObject({
      status: 500,
      data: 'Er is iets misgegaan.',
    })
  })
})

describe('getMetaDataStandard', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    vi.mocked(axios).mockResolvedValue({ data: {} } as never)
  })

  it('GETs the per-version OpenAPI URL using v{n}_{n} format', async () => {
    await getMetaDataStandard('1.0')
    expect(axios).toHaveBeenCalledWith({
      method: 'GET',
      url: 'v1_0/openapi.json',
    })
  })

  it('replaces all dots in the version', async () => {
    await getMetaDataStandard('0.4.1')
    expect(axios).toHaveBeenCalledWith({
      method: 'GET',
      url: 'v0_4_1/openapi.json',
    })
  })
})

describe('isBackendUrl', () => {
  const api = 'https://algoritmes.overheid.nl/aanleverapi'

  it.each([undefined, '', '/v1_0/algoritme', 'user', `${api}`, `${api}/user`])(
    'sends the token to our own API: %s',
    (url) => {
      expect(isBackendUrl(url, api)).toBe(true)
    }
  )

  it.each([
    'https://third-party.example/x',
    '//third-party.example/x',
    'HTTP://third-party.example',
    `${api}-evil.example/x`,
    'https://algoritmes.overheid.nl/api/config',
  ])('keeps the token away from: %s', (url) => {
    expect(isBackendUrl(url, api)).toBe(false)
  })
})
