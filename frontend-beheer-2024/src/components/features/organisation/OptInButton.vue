<template>
  <div class="custom-flex-container">
    <span id="opt-in-label" class="sr-only">Organisatiepagina publiceren</span>
    <v-switch
      v-model="optedIn"
      :disabled="loading"
      inset
      hide-details
      color="green"
      :error="!optedIn"
      aria-labelledby="opt-in-label"
    />
    <v-progress-circular
      v-if="loading"
      indeterminate
      :size="44"
      :width="8"
      aria-hidden="true"
    />
    <output aria-live="polite" aria-atomic="true" class="sr-only">
      {{ announcement }}
    </output>
    <span v-if="optedIn && !loading">
      De pagina is
      <a
        :href="orgLink"
        target="_blank"
        aria-label="Bekijk de organisatiepagina (opent in nieuw tabblad)"
        >hier</a
      >
      te vinden.
    </span>
    <span v-else-if="!loading"> De pagina is niet gepubliceerd. </span>
  </div>
</template>

<script setup lang="ts">
import { useAuthStore } from '@/store/auth'
import { updateOrganisationOptIn } from '@/services/organisation'

const authStore = useAuthStore()

const loading = ref<boolean>(false)
const justSaved = ref<boolean>(false)

const optedIn = ref<boolean>(authStore.selectedOrg?.show_page ?? false)
watch(optedIn, async () => {
  if (!authStore.selectedOrg) return
  loading.value = true
  justSaved.value = false
  try {
    const response = await updateOrganisationOptIn(
      authStore.selectedOrg.org_id,
      optedIn.value
    )
    authStore.selectedOrg = response.data
  } catch (e) {
    console.error(e)
  }
  setTimeout(() => {
    loading.value = false
    justSaved.value = true
  }, 3000)
})

const announcement = computed(() => {
  if (loading.value) return 'Bezig met opslaan...'
  if (justSaved.value)
    return optedIn.value
      ? 'Organisatiepagina is nu gepubliceerd.'
      : 'Organisatiepagina is niet langer gepubliceerd.'
  return ''
})

const orgLink = computed(() => {
  const baseURL =
    import.meta.env.MODE == 'production'
      ? `https://${window.location.host}`
      : import.meta.env.VITE_PREVIEW_URL

  return baseURL + '/nl/organisatie/' + authStore.selectedOrg?.org_id
})
</script>
<style scoped lang="scss">
.custom-flex-container {
  display: inline-flex;
  align-items: center;
  column-gap: 1em;
}
</style>
