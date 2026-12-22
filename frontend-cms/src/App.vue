<template>
  <!-- v-app stays the outer element: Vuetify's dialogs, tables and selects
       need it. Everything inside is the design's own shell. -->
  <v-app>
    <ArIconSprite />
    <a class="ar-skiplink" href="#hoofdinhoud">Naar de hoofdinhoud</a>

    <div class="ar-app">
      <header class="ar-topbar">
        <router-link class="ar-topbar__brand" :to="workspace.to">
          <span class="ar-topbar__mark" aria-hidden="true">AR</span>
          Algoritmeregister
        </router-link>
        <span class="ar-topbar__divider" aria-hidden="true"></span>

        <WorkspaceSwitcher />

        <div class="ar-topbar__spacer"></div>
        <button
          type="button"
          class="ar-themetoggle"
          :aria-pressed="isDark"
          @click="toggle"
        >
          <ArIcon :name="isDark ? 'sun' : 'moon'" />
          {{ isDark ? 'Licht' : 'Donker' }}
        </button>
        <div v-if="userName" class="ar-topbar__user">
          <span class="ar-avatar" aria-hidden="true">{{ initials }}</span>
          <span>{{ userName }}</span>
        </div>
        <button
          v-if="authStore.keycloak.authenticated"
          type="button"
          class="ar-button ar-button--ghost ar-button--sm"
          @click="authStore.logout()"
        >
          Uitloggen
        </button>
      </header>

      <div class="ar-shell" :data-werkomgeving="workspace.key">
        <nav
          v-if="workspace.key !== 'media'"
          class="ar-sidebar"
          aria-label="Hoofdnavigatie"
        >
          <p class="ar-nav__heading">Beheer</p>
          <router-link
            :to="workspace.to"
            class="ar-nav__item"
            :aria-current="onGlossary ? undefined : 'page'"
          >
            <ArIcon name="pages" />
            Pagina's
            <span v-if="summary" class="ar-nav__count">
              {{ summary.count }}
            </span>
          </router-link>
          <router-link
            v-if="workspace.key === 'kader'"
            :to="{ name: 'ak-glossary' }"
            class="ar-nav__item"
            :aria-current="onGlossary ? 'page' : undefined"
          >
            <ArIcon name="list" />
            Woordenlijst
          </router-link>
        </nav>

        <main id="hoofdinhoud" class="ar-main" tabindex="-1">
          <div class="ar-main__inner">
            <router-view />
          </div>
        </main>
      </div>
    </div>

    <AlgregSnackbar />
  </v-app>
</template>

<script setup lang="ts">
import AlgregSnackbar from '@/components/AlgregSnackbar.vue'
import WorkspaceSwitcher from '@/components/WorkspaceSwitcher.vue'
import ArIcon from '@/components/ui/ArIcon.vue'
import ArIconSprite from '@/components/ui/ArIconSprite.vue'
import { useColorScheme } from '@/composables/useColorScheme'
import { useAuthStore } from '@/store/auth'
import { useWorkspaceStore } from '@/store/workspace'
import { workspaceDefinition, workspaceForRoute } from '@/utils/workspaces'

const authStore = useAuthStore()
const workspaceStore = useWorkspaceStore()
const route = useRoute()
const { isDark, toggle } = useColorScheme()

const workspace = computed(() =>
  workspaceDefinition(workspaceForRoute(route.name))
)
const summary = computed(() => workspaceStore.summaries[workspace.value.key])
const onGlossary = computed(() => route.name === 'ak-glossary')

const userName = computed(() => {
  const token = authStore.keycloak.tokenParsed
  return (token?.email ?? token?.preferred_username ?? '') as string
})

/** "jan.jansen@example.org" → "JJ". */
const initials = computed(() => {
  const parts = userName.value
    .split('@')[0]!
    .split(/[.\s_-]+/)
    .filter(Boolean)
  return parts
    .slice(0, 2)
    .map((part) => part[0]!.toUpperCase())
    .join('')
})
</script>

<style scoped>
.ar-topbar__brand:hover {
  text-decoration: underline;
}

.ar-nav__item {
  text-decoration: none;
}

.ar-main:focus {
  outline: none;
}

/* The design's topbar has no room for the address on a phone. */
@media (max-width: 40rem) {
  .ar-topbar__user span:last-child,
  .ar-topbar__divider {
    display: none;
  }
}
</style>
