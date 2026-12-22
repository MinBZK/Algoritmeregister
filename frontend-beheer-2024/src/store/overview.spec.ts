import { describe, it, expect, beforeEach, vi } from 'vitest'

import { deriveOverviewStatus, useAlgorithmStore } from './overview'
import { useAuthStore } from './auth'
import { useSnackbarStore } from './snackbar'

vi.mock('@/services/algorithms', () => ({
  getAlgorithmList: vi.fn(),
}))

vi.mock('@/utils/datetime', () => ({
  formatDateTime: (input: string) => `formatted(${input})`,
}))

describe('deriveOverviewStatus', () => {
  it('returns "Wordt nog bewerkt" when not published, not released, version not published (000)', () => {
    expect(
      deriveOverviewStatus({
        published: false,
        current_version_released: false,
        current_version_published: false,
      })
    ).toBe('Wordt nog bewerkt')
  })

  it('returns "Gepubliceerd" when version is published regardless of other flags (001)', () => {
    expect(
      deriveOverviewStatus({
        published: false,
        current_version_released: false,
        current_version_published: true,
      })
    ).toBe('Gepubliceerd')
  })

  it('returns "Vrijgegeven" when released but not published and version not published (010)', () => {
    expect(
      deriveOverviewStatus({
        published: false,
        current_version_released: true,
        current_version_published: false,
      })
    ).toBe('Vrijgegeven')
  })

  it('returns "Gepubliceerd" when not published, released and version published (011)', () => {
    expect(
      deriveOverviewStatus({
        published: false,
        current_version_released: true,
        current_version_published: true,
      })
    ).toBe('Gepubliceerd')
  })

  it('returns "Gepubliceerd, nieuwe versie wordt nog bewerkt" when published but not released and version not published (100)', () => {
    expect(
      deriveOverviewStatus({
        published: true,
        current_version_released: false,
        current_version_published: false,
      })
    ).toBe('Gepubliceerd, nieuwe versie wordt nog bewerkt')
  })

  it('returns "Gepubliceerd" when published, not released, version published (101)', () => {
    expect(
      deriveOverviewStatus({
        published: true,
        current_version_released: false,
        current_version_published: true,
      })
    ).toBe('Gepubliceerd')
  })

  it('returns "Gepubliceerd, nieuwe versie vrijgegeven" when published and released but version not published (110)', () => {
    expect(
      deriveOverviewStatus({
        published: true,
        current_version_released: true,
        current_version_published: false,
      })
    ).toBe('Gepubliceerd, nieuwe versie vrijgegeven')
  })

  it('returns "Gepubliceerd" when all flags are true (111)', () => {
    expect(
      deriveOverviewStatus({
        published: true,
        current_version_released: true,
        current_version_published: true,
      })
    ).toBe('Gepubliceerd')
  })
})

const org = {
  id: 1,
  name: 'Gemeente X',
  code: 'GMX',
  org_id: 'gm0001',
  show_page: true,
  roo_type: 'gemeente',
  flow: 'ictu_last',
}

describe('useAlgorithmStore', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    vi.clearAllMocks()
  })

  describe('fetchAlgorithms', () => {
    it('short-circuits when the user has no organisations', async () => {
      const { getAlgorithmList } = await import('@/services/algorithms')
      const auth = useAuthStore()
      auth.organisations = []

      const store = useAlgorithmStore()
      await store.fetchAlgorithms(org as never)

      expect(getAlgorithmList).not.toHaveBeenCalled()
      expect(store.algorithms).toEqual([])
    })

    it('populates algorithms with derived overviewStatus on success', async () => {
      const { getAlgorithmList } = await import('@/services/algorithms')
      vi.mocked(getAlgorithmList).mockResolvedValue({
        data: [
          {
            lars: 'l-1',
            published: true,
            current_version_released: false,
            current_version_published: true,
            last_update_dt: '2024-01-01',
            last_update_by: 'alice',
          },
        ],
      } as never)
      const auth = useAuthStore()
      auth.organisations = [org] as never

      const store = useAlgorithmStore()
      await store.fetchAlgorithms(org as never)

      expect(store.algorithms).toHaveLength(1)
      expect(store.algorithms[0]?.overviewStatus).toBe('Gepubliceerd')
      expect(store.loaded).toBe(true)
    })

    it('shows a snackbar error and resets loaded on failure', async () => {
      const { getAlgorithmList } = await import('@/services/algorithms')
      vi.mocked(getAlgorithmList).mockRejectedValue({ data: 'boom' })
      vi.spyOn(console, 'error').mockImplementation(() => {})

      const auth = useAuthStore()
      auth.organisations = [org] as never
      const store = useAlgorithmStore()
      const snackbar = useSnackbarStore()
      const addSpy = vi.spyOn(snackbar, 'add')

      await store.fetchAlgorithms(org as never)

      expect(addSpy).toHaveBeenCalledTimes(1)
      expect(store.algorithms).toEqual([])
      expect(store.loaded).toBe(true)
    })
  })

  describe('algorithmsFormatted', () => {
    it('adds last_update_dt_formatted via the formatter mock', () => {
      const store = useAlgorithmStore()
      store.algorithms = [
        {
          lars: 'l-1',
          published: true,
          current_version_released: false,
          current_version_published: false,
          last_update_dt: '2024-01-01',
          last_update_by: 'alice',
        },
      ] as never

      const formatted = store.algorithmsFormatted
      expect(formatted[0]?.last_update_dt_formatted).toBe(
        'formatted(2024-01-01)'
      )
    })
  })
})
