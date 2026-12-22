import { describe, it, expect, beforeEach, vi } from 'vitest'

import { useAuthStore } from './auth'
import { useSnackbarStore } from './snackbar'
import { BackendError } from '@/services'

vi.mock('@/services/user', () => ({
  getMe: vi.fn(),
}))

vi.mock('@vueuse/core', () => ({
  useLocalStorage: vi.fn(() => ({ value: null })),
}))

const makeUser = (overrides: Partial<Record<string, unknown>> = {}) => ({
  id: 'u-1',
  username: 'alice',
  first_name: 'Alice',
  last_name: 'Aalst',
  roles: ['admin'],
  organisations: [
    {
      id: 1,
      name: 'Gemeente X',
      code: 'GMX',
      org_id: 'gm0001',
      show_page: true,
      type: 'gemeente',
    },
  ],
  ...overrides,
})

describe('useAuthStore', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    vi.clearAllMocks()
  })

  describe('role computeds', () => {
    it('roles defaults to empty array when keycloak is uninitialised', () => {
      const auth = useAuthStore()
      expect(auth.roles).toEqual([])
    })

    it('canRemove is true only when roles include "admin"', () => {
      const auth = useAuthStore()
      auth.keycloak = { tokenParsed: { roles: ['admin'] } } as never
      expect(auth.canRemove).toBe(true)
      expect(auth.canAccesBeheer).toBe(true)

      auth.keycloak = { tokenParsed: { roles: ['orgdetail'] } } as never
      expect(auth.canRemove).toBe(false)
    })

    it('role flags map to the documented Keycloak role names', () => {
      const auth = useAuthStore()
      auth.keycloak = {
        tokenParsed: {
          roles: ['ictu', 'orgdetail', 'role_1'],
        },
      } as never
      expect(auth.canAccesDashboard).toBe(true)
      expect(auth.canAccesOrgPage).toBe(true)
      expect(auth.canAccessArchive).toBe(true)
      expect(auth.canAddRecord).toBe(true)
      expect(auth.canRemove).toBe(false)
    })
  })

  describe('fetchMe', () => {
    it('populates me and organisations on success', async () => {
      const { getMe } = await import('@/services/user')
      const user = makeUser()
      vi.mocked(getMe).mockResolvedValue({ data: user } as never)

      const auth = useAuthStore()
      await auth.fetchMe()

      expect(auth.me).toEqual(user)
      expect(auth.organisations).toEqual(user.organisations)
      expect(auth.loading).toBe(false)
    })

    it('adds disabled-user notification when service throws USER_NOT_ACTIVATED', async () => {
      const { getMe } = await import('@/services/user')
      vi.mocked(getMe).mockRejectedValue(
        new BackendError(403, 'USER_NOT_ACTIVATED')
      )

      const auth = useAuthStore()
      const snackbar = useSnackbarStore()
      const addSpy = vi.spyOn(snackbar, 'add')

      await auth.fetchMe()

      expect(addSpy).toHaveBeenCalledTimes(1)
      expect(auth.loading).toBe(false)
    })

    it('swallows other errors without notification', async () => {
      const { getMe } = await import('@/services/user')
      vi.mocked(getMe).mockRejectedValue(new Error('NETWORK'))

      const auth = useAuthStore()
      const snackbar = useSnackbarStore()
      const addSpy = vi.spyOn(snackbar, 'add')

      await auth.fetchMe()

      expect(addSpy).not.toHaveBeenCalled()
      expect(auth.loading).toBe(false)
    })
  })

  describe('selectOrganisation', () => {
    it('sets selectedOrg when the org is in the user list', () => {
      const auth = useAuthStore()
      const org = {
        id: 1,
        name: 'Gemeente X',
        code: 'GMX',
        org_id: 'gm0001',
        show_page: true,
        roo_type: 'gemeente',
        flow: 'ictu_last',
      }
      auth.organisations = [org] as never

      auth.selectOrganisation('gm0001')

      expect(auth.selectedOrg).toEqual(org)
    })

    it('throws when the org is not in the user list', () => {
      const auth = useAuthStore()
      auth.organisations = [] as never

      expect(() => auth.selectOrganisation('gm0001')).toThrow(
        'Selected organisation is not found in organisations array.'
      )
    })
  })
})
