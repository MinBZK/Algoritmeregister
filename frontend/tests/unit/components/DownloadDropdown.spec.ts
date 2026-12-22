import { describe, it, expect, vi, beforeEach } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'

import DownloadDropdown from '../../../app/components/DownloadDropdown.vue'

const fetchMock = vi.fn().mockResolvedValue(new Blob(['x']))
const useFetchMock = vi
  .fn()
  .mockResolvedValue({ data: { value: new Blob(['x']) } })

vi.stubGlobal('computed', computed)
vi.stubGlobal('ref', ref)
vi.stubGlobal('useI18n', () => ({ t: (key: string) => key }))
vi.stubGlobal('$fetch', fetchMock)
vi.stubGlobal('useFetch', useFetchMock)
vi.stubGlobal('useRuntimeConfig', () => ({
  public: { apiBaseUrl: 'http://api.test' },
}))

const action = {
  currentPublished: 'http://api.test/downloads/NLD',
  allPublished: 'http://api.test/downloads/history/NLD',
}

const downloadFirstCsv = async (props: Record<string, unknown>) => {
  const wrapper = mount(DownloadDropdown, {
    props: { label: 'Download', action, ...props },
    global: { stubs: { NuxtIcon: true } },
  })
  await wrapper.find('button').trigger('click')
  await wrapper.find('form').trigger('submit')
  await flushPromises()
  return wrapper
}

beforeEach(() => {
  fetchMock.mockClear()
  useFetchMock.mockClear()
  URL.createObjectURL = vi.fn(() => 'blob:x')
  URL.revokeObjectURL = vi.fn()
})

describe('DownloadDropdown', () => {
  it('posts the search and filters when a selection is passed', async () => {
    await downloadFirstCsv({
      query: { page: '2', searchtext: 'chatbot', organisationtype: 'gemeente' },
    })

    expect(fetchMock).toHaveBeenCalledWith(action.currentPublished, {
      method: 'POST',
      query: { filetype: 'csv' },
      body: { searchtext: 'chatbot', organisationtype: 'gemeente' },
      responseType: 'blob',
    })
    expect(useFetchMock).not.toHaveBeenCalled()
  })

  it('fetches the same selection only once per visit', async () => {
    const query = { searchtext: 'remembered' }

    await downloadFirstCsv({ query })
    await downloadFirstCsv({ query: { ...query, page: '4' } })

    expect(fetchMock).toHaveBeenCalledTimes(1)
  })

  it('fetches again for a different selection', async () => {
    await downloadFirstCsv({ query: { searchtext: 'eerste' } })
    await downloadFirstCsv({ query: { searchtext: 'tweede' } })

    expect(fetchMock).toHaveBeenCalledTimes(2)
  })

  it('keeps the plain GET of the full register without a selection', async () => {
    await downloadFirstCsv({})

    expect(useFetchMock).toHaveBeenCalledWith(
      `${action.currentPublished}?filetype=csv`,
      expect.objectContaining({ method: 'GET', responseType: 'blob' })
    )
    expect(fetchMock).not.toHaveBeenCalled()
  })
})
