<template>
  <div class="card-content-flex">
    <div class="result-main-content">
      <div ref="titleLink" class="item-header">
        <NuxtLink :to="result.url" class="result--title focus-border">
          <h2>{{ result.title }}</h2>
        </NuxtLink>
        <h3 v-if="result.section">{{ result.section }}</h3>
      </div>
      <p class="no-bottom-margin">
        <template v-for="(part, index) in result.snippet" :key="index">
          <mark v-if="part.match">{{ part.text }}</mark>
          <template v-else>{{ part.text }}</template>
        </template>
      </p>
      <NuxtLink
        :to="result.url"
        :aria-label="t('akSearch.readMoreAbout', { name: result.title })"
        >{{ t('genericResultCard.readMore') }}</NuxtLink
      >
      <div class="read-more-text">
        <div class="font-size-08">{{ meta }}</div>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import type { AkSearchResult } from '@/services/algoritmekader'

const props = withDefaults(
  defineProps<{ result: AkSearchResult; setFocus?: boolean }>(),
  { setFocus: false }
)

const emit = defineEmits<(e: 'focusHasBeenSet') => void>()

const { t } = useI18n()

const meta = computed(() => {
  const type =
    props.result.source_type === 'ak_glossary'
      ? t('akSearch.pageType.glossary')
      : t(`akSearch.pageType.${props.result.page_type ?? 'PAGE'}`)
  return props.result.extra_matches > 0
    ? `${type} | ${t('akSearch.extraMatches', props.result.extra_matches)}`
    : type
})

const titleLink = ref<HTMLElement>()

const focusTitleLink = () => {
  if (titleLink.value?.firstElementChild && props.setFocus) {
    ;(titleLink.value.firstElementChild as HTMLElement).focus()
    emit('focusHasBeenSet')
  }
}

onMounted(focusTitleLink)
watch(
  () => props.setFocus,
  (value) => value && focusTitleLink(),
  { flush: 'post' }
)
</script>

<style scoped lang="scss">
h2 {
  font-size: 1.1em;
  margin-bottom: 0.2em;
}

h3 {
  font-size: 0.9em;
  margin-bottom: 0;
}

.item-header {
  margin-bottom: 0.2em;
}

.no-bottom-margin {
  margin-bottom: 0;
}

.read-more-text {
  display: flex;
  justify-content: space-between;
  margin-top: auto;
  padding: 0.5em 0 0.5em 0;
}

.card-content-flex {
  display: flex;
  flex-direction: row;
  flex-wrap: wrap;
  height: 100%;
}

.result-main-content {
  flex: 1 0 70%;
  padding-right: 1em;
  padding-left: 0.25em;
  display: flex;
  flex-direction: column;
}

.font-size-08 {
  font-size: 0.8em;
}
</style>
