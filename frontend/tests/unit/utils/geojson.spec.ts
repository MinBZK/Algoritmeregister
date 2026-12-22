import { beforeEach, describe, expect, it, vi } from 'vitest'

import { loadGeoJson } from '../../../app/utils/geojson'

const fetchMock = vi.fn()
vi.stubGlobal('$fetch', fetchMock)

// The in-flight map is module state, so every test uses its own file name.
describe('loadGeoJson', () => {
  beforeEach(() => fetchMock.mockReset())

  it('fetches the file from public/geojson', async () => {
    const shape = { type: 'FeatureCollection', features: [] }
    fetchMock.mockResolvedValue(shape)
    await expect(loadGeoJson('provincies.json')).resolves.toBe(shape)
    expect(fetchMock).toHaveBeenCalledWith('/geojson/provincies.json')
  })

  it('hands concurrent callers for one file the same request', async () => {
    fetchMock.mockResolvedValue({ type: 'FeatureCollection', features: [] })
    const first = loadGeoJson('gemeenten.json')
    const second = loadGeoJson('gemeenten.json')
    expect(second).toBe(first)
    await first
    expect(fetchMock).toHaveBeenCalledTimes(1)
  })

  it('does not cache a failure, so a later caller can retry', async () => {
    fetchMock.mockRejectedValueOnce(new Error('offline'))
    await expect(loadGeoJson('waterschappen.json')).rejects.toThrow('offline')

    const shape = { type: 'FeatureCollection', features: [] }
    fetchMock.mockResolvedValueOnce(shape)
    await expect(loadGeoJson('waterschappen.json')).resolves.toBe(shape)
    expect(fetchMock).toHaveBeenCalledTimes(2)
  })
})
