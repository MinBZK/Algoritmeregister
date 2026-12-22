// Utilities

import Keycloak from 'keycloak-js'
import { Organisation } from '@/types/organisation'
import { useLocalStorage } from '@vueuse/core'
import { getMe } from '@/services/user'
import { User } from '@/types/user'
import { useSnackbarStore } from './snackbar'
import { notifications } from '@/config/notifications'
import { Role } from '@/types/role'

export const useAuthStore = defineStore('auth', () => {
  const keycloak = ref<Keycloak>({} as Keycloak)
  const me = ref<User>({} as User)
  const APIurl = ref('')
  const organisations = ref<Organisation[]>([])
  const selectedOrg = ref<Organisation | null>(null)
  const loading = ref(false)

  const roles = computed<string[]>(() => {
    return (keycloak.value.tokenParsed?.roles as string[] | undefined) || []
  })
  const canRemove = computed(() => roles.value.includes(Role.Administrator))
  const canAccesDashboard = computed(() => roles.value.includes(Role.ICTU))
  const canAccesBeheer = computed(() =>
    roles.value.includes(Role.Administrator)
  )
  const canAccesOrgPage = computed(() => roles.value.includes(Role.OrgDetail))
  const canAccessArchive = computed(() => roles.value.includes(Role.ROLE_1))
  const canAddRecord = computed(() => roles.value.includes(Role.ROLE_1))

  async function fetchMe() {
    const snackbar = useSnackbarStore()
    loading.value = true
    await getMe()
      .then((response) => {
        me.value = response.data
        organisations.value = me.value.organisations
      })
      .catch((error) => {
        if (error.message === 'USER_NOT_ACTIVATED') {
          snackbar.add(notifications.fetchMeErrorDisabled)
        }
      })
    loading.value = false
  }

  function selectOrganisation(orgId: string) {
    const organisation = organisations.value.find((org) => org.org_id === orgId)
    if (!organisation) {
      throw new Error(
        'Selected organisation is not found in organisations array.'
      )
    }
    useLocalStorage('webform-selected-org', {}).value = organisation
    selectedOrg.value = organisation
  }

  return {
    keycloak,
    me,
    APIurl,
    organisations,
    selectedOrg,
    loading,
    roles,
    canRemove,
    canAccesDashboard,
    canAccesBeheer,
    canAccesOrgPage,
    canAccessArchive,
    canAddRecord,
    fetchMe,
    selectOrganisation,
  }
})
