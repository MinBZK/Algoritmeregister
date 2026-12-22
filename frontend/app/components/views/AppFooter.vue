<template>
  <footer class="footer row--footer">
    <div class="container columns">
      <div></div>
      <div></div>
      <div v-for="footerKey in footerKeys" :key="footerKey">
        <div class="">
          <ul class="list list--linked">
            <li
              v-for="page in footer[footerKey]"
              :key="page.label"
              class="list__item"
            >
              <NuxtLink
                v-if="footerKey != 'external'"
                :to="localePath(`/footer${page.path}`)"
              >
                {{ t(`footer.paths.${page.key}`) }}
              </NuxtLink>
              <ExternalLink v-if="footerKey == 'external'" :href="page.path">{{
                t(`footer.paths.${page.key}`)
              }}</ExternalLink>
            </li>
          </ul>
        </div>
      </div>
    </div>
  </footer>
</template>

<script setup lang="ts">
import footer from '@/config/footer'
const { t } = useI18n()
const localePath = useLocalePath()
const footerKeys = Object.keys(footer)
</script>

<style scoped lang="scss">
.row--footer {
  padding: 0.75em;
  padding-bottom: 0;
}

.footer {
  position: static;
  margin-top: 3em;
  height: auto;
}
</style>
