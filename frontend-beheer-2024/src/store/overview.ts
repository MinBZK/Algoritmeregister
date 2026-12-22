// Store for managing the algorithms that the user has access to.

import { Algorithm } from '@/types/algorithm'
import type { BackendRequestError } from '@/types'
import { getAlgorithmList } from '@/services/algorithms'
import { notifications } from '@/config/notifications'
import { Organisation } from '@/types/organisation'
import { useAuthStore } from './auth'
import { useSnackbarStore } from './snackbar'
import { formatDateTime } from '@/utils/datetime'

export function deriveOverviewStatus(a: {
  published: boolean
  current_version_released: boolean
  current_version_published: boolean
}): string {
  // Key encodes (published, current_version_released, current_version_published) as 3 bits.
  // Branch 1 (current_version_published) wins over all others.
  const key = `${+a.published}${+a.current_version_released}${+a.current_version_published}`
  const statusMap: Record<string, string> = {
    '000': 'Wordt nog bewerkt',
    '001': 'Gepubliceerd',
    '010': 'Vrijgegeven',
    '011': 'Gepubliceerd',
    '100': 'Gepubliceerd, nieuwe versie wordt nog bewerkt',
    '101': 'Gepubliceerd',
    '110': 'Gepubliceerd, nieuwe versie vrijgegeven',
    '111': 'Gepubliceerd',
  }
  return statusMap[key] ?? 'Wordt nog bewerkt'
}

export const useAlgorithmStore = defineStore('algorithm', () => {
  const algorithms = ref<Algorithm[]>([])
  const loaded = ref(true)

  const algorithmsFormatted = computed<Algorithm[]>(() => {
    return algorithms.value.map((algorithm) => {
      algorithm.last_update_dt_formatted = formatDateTime(
        algorithm.last_update_dt
      )
      return algorithm
    })
  })

  async function fetchAlgorithms(organisation: Organisation): Promise<void> {
    const authStore = useAuthStore()
    const snackbarStore = useSnackbarStore()

    algorithms.value = []

    // User has no organisations, exit
    if (authStore.organisations.length === 0) {
      return
    }

    loaded.value = false
    let algorithmsResult: Algorithm[] = []
    try {
      algorithmsResult = (await getAlgorithmList(organisation)).data
    } catch (error) {
      console.error((error as BackendRequestError).data)
      snackbarStore.add(notifications.fetchOverviewError)
      loaded.value = true
      return
    }

    algorithms.value = algorithmsResult.map((a) => {
      return { ...a, overviewStatus: deriveOverviewStatus(a) }
    })
    loaded.value = true
  }

  return { algorithms, loaded, algorithmsFormatted, fetchAlgorithms }
})
