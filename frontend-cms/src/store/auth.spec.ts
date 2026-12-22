import { describe, it, expect, beforeEach } from 'vitest'

import { useAuthStore } from './auth'

describe('useAuthStore', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
  })

  it('roles defaults to empty array when keycloak is uninitialised', () => {
    const auth = useAuthStore()
    expect(auth.roles).toEqual([])
    expect(auth.hasContentEditorRole).toBe(false)
  })

  it('hasContentEditorRole is true only when the roles claim includes content_editor', () => {
    const auth = useAuthStore()
    auth.keycloak = { tokenParsed: { roles: ['role_1'] } } as never
    expect(auth.hasContentEditorRole).toBe(false)

    auth.keycloak = {
      tokenParsed: { roles: ['role_1', 'content_editor'] },
    } as never
    expect(auth.hasContentEditorRole).toBe(true)
  })

  it('logout is a no-op when keycloak has no logout method (not yet initialised)', () => {
    const auth = useAuthStore()
    expect(() => auth.logout()).not.toThrow()
  })
})
