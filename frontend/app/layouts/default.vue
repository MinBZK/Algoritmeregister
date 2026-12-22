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
      <div class="container columns columns--sidebar-left bottom-margin">
        <main id="content" ref="main">
          <SourcePassage :root="main" />
          <slot />
        </main>
      </div>
    </div>
    <AppFooter />
  </div>
</template>

<script setup lang="ts">
import AppContentBar from '@/components/views/AppContentBar.vue'
import AppHeader from '@/components/views/AppHeader.vue'
import AppBreadcrumb from '@/components/views/AppBreadcrumb.vue'
import AppFooter from '@/components/views/AppFooter.vue'
import SourcePassage from '@/components/SourcePassage.vue'
import { openIdaWidget, useIdaWidgetReady } from '~~/utils/ida-widget'

const main = ref<HTMLElement | null>(null)

const { locale } = useI18n()

const { assistantEnabled } = useRuntimeConfig().public
const idaWidgetReady = useIdaWidgetReady()

useHead({
  htmlAttrs: { lang: locale },
})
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
</style>
