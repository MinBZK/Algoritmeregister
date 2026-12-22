<template>
  <div class="page">
    <template v-if="authStore.selectedOrg">
      <h1>Organisatiepagina</h1>
      <p class="mb-3">
        In dit formulier kun je algemene informatie kwijt als je dat wenst.
        Beschrijf in 1.000 woorden hoe jouw organisatie omgaat met algoritmes en
        de publicatie daarover in het Algoritmeregister:
      </p>
      <OrgDetailForm />
      <p class="mt-6 mb-2">Geef aan of de pagina gepubliceerd mag worden:</p>
      <OptInButton />
    </template>
    <algreg-warning-dialog
      v-model="showUnsavedChangesDialog"
      title="Niet-opgeslagen wijzigingen"
      @confirmed="confirmNavigation"
    >
      Wijzigingen die je hebt aangebracht, worden mogelijk niet opgeslagen.
    </algreg-warning-dialog>
  </div>
</template>

<script lang="ts" setup>
import OrgDetailForm from '@/components/features/organisation/OrgDetailForm.vue'
import OptInButton from '@/components/features/organisation/OptInButton.vue'
import AlgregWarningDialog from '@/components/AlgregWarningDialog.vue'
import { useAuthStore } from '@/store/auth'

import router from '@/router'
import { useFormDataStore } from '@/store/form-data'

const authStore = useAuthStore()
const dataStore = useFormDataStore()

// Abort when no org selected
if (!authStore.selectedOrg) router.push('/')

const showUnsavedChangesDialog = ref(false)
let pendingNavigationResolve: ((value: boolean) => void) | null = null

const confirmNavigation = () => {
  if (pendingNavigationResolve) {
    pendingNavigationResolve(true)
    pendingNavigationResolve = null
  }
}

// Checks routing within website
onBeforeRouteLeave(() => {
  if (!dataStore.unsavedChanges) return true
  return new Promise<boolean>((resolve) => {
    pendingNavigationResolve = resolve
    showUnsavedChangesDialog.value = true
    const unwatch = watch(showUnsavedChangesDialog, (isOpen) => {
      if (!isOpen && pendingNavigationResolve) {
        resolve(false)
        pendingNavigationResolve = null
        unwatch()
      }
    })
  })
})

// Checks other routing (exit browser, back/forward)
const handleBeforeUnload = (event: BeforeUnloadEvent) => {
  event.preventDefault()
  event.returnValue = ''
}

watch(
  () => dataStore.unsavedChanges,
  () => {
    if (dataStore.unsavedChanges) {
      window.addEventListener('beforeunload', handleBeforeUnload, {
        capture: true,
      })
    } else {
      window.removeEventListener('beforeunload', handleBeforeUnload, {
        capture: true,
      })
    }
  }
)
</script>

<style scoped lang="scss">
.page {
  max-width: 700px;
}
</style>
