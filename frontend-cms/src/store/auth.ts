// Utilities

import Keycloak from 'keycloak-js'

// Simplified version of frontend-beheer-2024's store/auth.ts: this app has no
// organisations/algorithm-submission concept, so `me`/`organisations` are
// dropped -- only the pieces the CMS skeleton actually needs (the live
// keycloak instance, its roles claim, and the backend base URL).
export const useAuthStore = defineStore('auth', () => {
  const keycloak = ref<Keycloak>({} as Keycloak)
  const APIurl = ref('')

  // Same custom `roles` claim frontend-beheer-2024 reads (not
  // `realm_access.roles`) -- one Keycloak client, roles are additive across
  // both frontends (see the internal design notes, D1's "een account,
  // twee tabbladen" argument).
  const roles = computed<string[]>(() => {
    return (keycloak.value.tokenParsed?.roles as string[] | undefined) || []
  })
  const hasContentEditorRole = computed(() =>
    roles.value.includes('content_editor')
  )

  function logout() {
    keycloak.value.logout?.({ redirectUri: window.location.origin })
  }

  return {
    keycloak,
    APIurl,
    roles,
    hasContentEditorRole,
    logout,
  }
})
