<template>
  <v-app>
    <v-main>
      <a href="#main" class="skip-link">Direct naar inhoud</a>
      <app-header />
      <v-container id="main" tabindex="-1" class="container mb-10">
        <router-view />
        <algreg-snackbar />
      </v-container>
      <app-footer id="footer" />
    </v-main>
    <version-drawer
      v-if="authStore.selectedOrg"
      :lars="larsParam"
      :org-id="authStore.selectedOrg.org_id"
    />
    <template-drawer />
  </v-app>
</template>

<script setup lang="ts">
import AppHeader from '@/components/layout/AppHeader.vue'
import AppFooter from '@/components/layout/AppFooter.vue'
import AlgregSnackbar from '@/components/AlgregSnackbar.vue'
import TemplateDrawer from '@/components/layout/TemplateDrawer.vue'
import VersionDrawer from '@/components/features/archive/VersionDrawer.vue'

import { useLocalStorage } from '@vueuse/core'
import { Organisation } from './types/organisation'
import { useAuthStore } from './store/auth'

const authStore = useAuthStore()
const route = useRoute()

const larsParam = computed<string | undefined>(() =>
  typeof route.params.lars === 'string' ? route.params.lars : undefined
)

// Handle pre-selected organisation from cookie.
const localStorage = useLocalStorage<Organisation | null>(
  'webform-selected-org',
  {} as Organisation | null
).value

onMounted(async () => {
  await authStore.fetchMe()
  if (localStorage) {
    try {
      authStore.selectOrganisation(localStorage.org_id)
    } catch {
      // localStorage does not match authorization, default to first authorised org.
      authStore.selectedOrg = authStore.organisations[0] ?? null
    }
  } else {
    // First time user, no localStorage.
    authStore.selectedOrg = authStore.organisations[0] ?? null
  }
})
</script>

<style lang="scss">
.container {
  max-width: 1500px;
  padding: 0 2rem;
  min-height: 65vh;
}
#page-wrapper {
  position: relative;
}
#main {
  padding-bottom: 2.5rem;
}
#footer {
  position: absolute;
  bottom: 0;
  width: 100%;
  height: 2.5rem;
  padding-top: 2.5rem;
}
</style>
