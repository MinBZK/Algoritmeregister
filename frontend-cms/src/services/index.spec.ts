import { describe, it, expect } from 'vitest'
import { isBackendUrl } from './index'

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
