<template>
  <div class="page-shell">
    <div>
      <div class="skiplinks container">
        <a href="#content" class="no-margin">Naar inhoud</a>
        <a
          v-if="assistantEnabled && idaWidgetReady"
          href="#chat-widget-trigger"
          class="no-margin"
          @click="openIdaWidget"
          >Naar AI-assistent</a
        >
      </div>
      <AppHeader />
      <AppContentBar v-if="false" />
      <AppBreadcrumb />
      <div v-if="navigation.length > 0" class="container">
        <AkMobileNav :tree="tree" :active-path="activeAkPath" />
      </div>
      <div class="container">
        <AkSearchBar />
      </div>
      <div class="container columns columns--sidebar-left bottom-margin">
        <main id="content" ref="main">
          <SourcePassage :root="main" />
          <AkSearchTermMarks :root="main" />
          <slot />
        </main>
        <nav class="ak-sidebar" aria-label="Algoritmekader navigatie">
          <AkSidebarTree
            v-if="navigation.length > 0"
            :nodes="tree"
            :active-path="activeAkPath"
          />
        </nav>
      </div>
    </div>
    <AppFooter />
    <div class="visually-hidden" aria-live="polite">
      {{ readAfterLanguageChange }}
    </div>
  </div>
</template>

<script setup lang="ts">
import AppContentBar from '@/components/views/AppContentBar.vue'
import AppHeader from '@/components/views/AppHeader.vue'
import AppBreadcrumb from '@/components/views/AppBreadcrumb.vue'
import AppFooter from '@/components/views/AppFooter.vue'
import SourcePassage from '@/components/SourcePassage.vue'
import AkSidebarTree from '@/components/algoritmekader/AkSidebarTree.vue'
import AkMobileNav from '@/components/algoritmekader/AkMobileNav.vue'
import AkSearchBar from '@/components/algoritmekader/AkSearchBar.vue'
import AkSearchTermMarks from '@/components/algoritmekader/AkSearchTermMarks.vue'
import { pageTitleInfo } from '~~/utils'
import { openIdaWidget, useIdaWidgetReady } from '~~/utils/ida-widget'

import { useAkNavigation, useAkPath } from '@/composables/useAkNavigation'
import { buildAkTree } from '@/composables/useAkTree'

const main = ref<HTMLElement | null>(null)

const { t, locale } = useI18n()

const { assistantEnabled } = useRuntimeConfig().public
const idaWidgetReady = useIdaWidgetReady()
const { p } = useTextLoader()

useHead({
  htmlAttrs: { lang: locale },
})

// On every update of this variable, it is read by the screenreader.
const readAfterLanguageChange = ref<string>()
watch(locale, () => {
  let head
  switch (pageTitleInfo.value.labelType) {
    case 'locale-index':
      head = t(pageTitleInfo.value.title)
      break
    case 'text-loader-index':
      head = p(pageTitleInfo.value.title)
      break
    case 'plain-text':
      head = pageTitleInfo.value.title
      break
  }
  readAfterLanguageChange.value = t('currentLanguage') + '; ' + head
})

// Fetched here (not left to the page) because AppBreadcrumb is rendered as
// this layout's own child, earlier in the template than <slot />: a sibling
// page's async setup does not block this component's render, so the layout
// must await the shared state itself before anything under it (including
// AppBreadcrumb) renders. useAkNavigation() dedupes: the page's own
// ensureLoaded() call becomes a no-op once this has already populated it.
const { navigation, ensureLoaded } = useAkNavigation()
await ensureLoaded()

const activeAkPath = useAkPath()

// The Home page itself (path "/index") is in_navigation too (it needs to be
// findable for the breadcrumb's own "Algoritmekader" crumb), but it isn't
// one of the "6 rubrieken" the sidebar should list -- it's the landing page,
// not a category.
const sidebarRoots = computed(() =>
  navigation.value.filter((node) => node.path !== '/index')
)
const tree = computed(() => buildAkTree(sidebarRoots.value, activeAkPath.value))
</script>

<style scoped>
#layout {
  margin: 0 auto 10px auto;
}

.bottom-margin {
  padding-bottom: 1.5em;
}

.row {
  display: flex;
}

.align-right {
  margin-left: auto;
}

#content {
  margin: 0;
}

/* Below the KOOP sidebar breakpoint (_koop_main.scss:10835), the tree
   moves into AkMobileNav's drill-down panel instead of rendering here as
   one long block under the article. */
@media only screen and (max-width: 64.99em) {
  .ak-sidebar {
    display: none;
  }
}
</style>
