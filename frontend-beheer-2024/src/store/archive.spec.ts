import { describe, it, expect, beforeEach, vi } from 'vitest'

import { useArchiveStore } from './archive'
import { useAuthStore } from './auth'
import { useSnackbarStore } from './snackbar'

vi.mock('@/services/algorithms', () => ({
  getArchive: vi.fn(),
  archiveAlgorithmVersion: vi.fn(),
  unarchiveAlgorithmVersion: vi.fn(),
}))

const org = {
  id: 1,
  name: 'Gemeente X',
  code: 'GMX',
  org_id: 'gm0001',
  show_page: true,
  roo_type: 'gemeente',
  flow: 'ictu_last',
}

const version = (id: string, state = 'STATE_1') => ({
  id,
  state,
  name: `v-${id}`,
  lars: 'lars-1',
})

describe('useArchiveStore', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    vi.clearAllMocks()
  })

  describe('fetchAlgorithmVersionArchive', () => {
    it('skips fetch when no organisation is provided', async () => {
      const { getArchive } = await import('@/services/algorithms')
      const archive = useArchiveStore()

      await archive.fetchAlgorithmVersionArchive(null)

      expect(getArchive).not.toHaveBeenCalled()
      expect(archive.loading).toBe(false)
    })

    it('populates allVersions on success', async () => {
      const { getArchive } = await import('@/services/algorithms')
      vi.mocked(getArchive).mockResolvedValue({
        data: [version('a'), version('b')],
      } as never)

      const archive = useArchiveStore()
      await archive.fetchAlgorithmVersionArchive(org as never)

      expect(getArchive).toHaveBeenCalledWith('gm0001')
      expect(archive.allVersions).toHaveLength(2)
      expect(archive.loading).toBe(false)
    })

    it('reports a snackbar error and resets loading on failure', async () => {
      const { getArchive } = await import('@/services/algorithms')
      vi.mocked(getArchive).mockRejectedValue(new Error('boom'))
      vi.spyOn(console, 'error').mockImplementation(() => {})

      const archive = useArchiveStore()
      const snackbar = useSnackbarStore()
      const addSpy = vi.spyOn(snackbar, 'add')

      await archive.fetchAlgorithmVersionArchive(org as never)

      expect(addSpy).toHaveBeenCalledTimes(1)
      expect(archive.loading).toBe(false)
    })
  })

  describe('archiveVersion', () => {
    it('skips when no organisation is selected', async () => {
      const { archiveAlgorithmVersion } = await import('@/services/algorithms')
      vi.spyOn(console, 'error').mockImplementation(() => {})

      const archive = useArchiveStore()
      await archive.archiveVersion('lars-1', 'v-1')

      expect(archiveAlgorithmVersion).not.toHaveBeenCalled()
    })

    it('calls service and shows success notification when an org is selected', async () => {
      const { archiveAlgorithmVersion } = await import('@/services/algorithms')
      vi.mocked(archiveAlgorithmVersion).mockResolvedValue({} as never)

      const auth = useAuthStore()
      auth.selectedOrg = org as never
      const archive = useArchiveStore()
      const snackbar = useSnackbarStore()
      const addSpy = vi.spyOn(snackbar, 'add')

      await archive.archiveVersion('lars-1', 'v-1')

      expect(archiveAlgorithmVersion).toHaveBeenCalledWith(
        'gm0001',
        'lars-1',
        'v-1'
      )
      expect(addSpy).toHaveBeenCalledTimes(1)
    })

    it('shows error notification when the service throws', async () => {
      const { archiveAlgorithmVersion } = await import('@/services/algorithms')
      vi.mocked(archiveAlgorithmVersion).mockRejectedValue(new Error('boom'))

      const auth = useAuthStore()
      auth.selectedOrg = org as never
      const archive = useArchiveStore()
      const snackbar = useSnackbarStore()
      const addSpy = vi.spyOn(snackbar, 'add')

      await archive.archiveVersion('lars-1', 'v-1')

      expect(addSpy).toHaveBeenCalledTimes(1)
    })
  })

  describe('unarchiveVersion', () => {
    it('removes the version from allVersions on success', async () => {
      const { unarchiveAlgorithmVersion } =
        await import('@/services/algorithms')
      vi.mocked(unarchiveAlgorithmVersion).mockResolvedValue({} as never)

      const auth = useAuthStore()
      auth.selectedOrg = org as never
      const archive = useArchiveStore()
      archive.allVersions = [version('a'), version('b')] as never

      await archive.unarchiveVersion('lars-1', 'a')

      expect(unarchiveAlgorithmVersion).toHaveBeenCalledWith(
        'gm0001',
        'lars-1',
        'a'
      )
      expect(archive.allVersions).toHaveLength(1)
      expect(archive.allVersions?.[0]?.id).toBe('b')
    })

    it('skips when no organisation is selected', async () => {
      const { unarchiveAlgorithmVersion } =
        await import('@/services/algorithms')
      vi.spyOn(console, 'error').mockImplementation(() => {})

      const archive = useArchiveStore()
      await archive.unarchiveVersion('lars-1', 'v-1')

      expect(unarchiveAlgorithmVersion).not.toHaveBeenCalled()
    })
  })
})
