import { describe, it, expect, vi, beforeEach } from 'vitest'
import { createPinia, setActivePinia } from 'pinia'

vi.mock('@/services/ak-pages', () => ({
  getPages: vi.fn().mockResolvedValue({ data: [{}, {}, {}] }),
}))
vi.mock('@/services/ar-content', () => ({
  getOverview: vi.fn().mockRejectedValue(new Error('offline')),
}))
vi.mock('@/services/ak-assets', () => ({
  getAssets: vi.fn().mockResolvedValue({
    data: [
      {
        is_decorative: false,
        alt_text: 'Een grafiek',
        alt_text_needs_review: false,
      },
      { is_decorative: false, alt_text: null, alt_text_needs_review: false },
    ],
  }),
}))

const { mediaSummary, pagesSummary, useWorkspaceStore } =
  await import('./workspace')
const { getPages } = await import('@/services/ak-pages')

beforeEach(() => {
  setActivePinia(createPinia())
  vi.mocked(getPages).mockClear()
})

describe('summaries', () => {
  it('describes pages', () => {
    expect(pagesSummary(248)).toEqual({ count: 248, meta: "248 pagina's" })
  })

  it('mentions images that still need alt text', () => {
    expect(mediaSummary(2, 1).meta).toBe(
      '2 afbeeldingen, 1 zonder bruikbare alt-tekst'
    )
    expect(mediaSummary(1, 0).meta).toBe('1 afbeelding')
  })
})

describe('useWorkspaceStore.loadMissing', () => {
  it('fetches only what no screen has reported yet', async () => {
    const store = useWorkspaceStore()
    store.report('kader', pagesSummary(10))

    await store.loadMissing()

    expect(getPages).not.toHaveBeenCalled()
    expect(store.summaries.kader?.count).toBe(10)
    expect(store.summaries.media?.meta).toBe(
      '2 afbeeldingen, 1 zonder bruikbare alt-tekst'
    )
  })

  it('leaves a failed count empty instead of throwing', async () => {
    const store = useWorkspaceStore()
    await expect(store.loadMissing()).resolves.toBeUndefined()
    expect(store.summaries.register).toBeUndefined()
    expect(store.summaries.kader?.count).toBe(3)
  })
})
