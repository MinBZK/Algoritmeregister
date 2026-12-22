<template>
  <div class="block-search" role="search">
    <div aria-live="polite" aria-atomic="true" class="visually-hidden">
      {{ suggestionCountAnnouncement }}
    </div>

    <span id="ak-search-label" class="form__label form__label--accent">
      {{ t('akSearch.label') }}
    </span>
    <div ref="columnsDiv" class="columns" @focusout="onFocusOut">
      <div class="column column-d-5">
        <div ref="parentDiv" class="form__row less-bottom-margin">
          <input
            id="ak-search-input"
            v-model="searchValue"
            type="text"
            name="q"
            class="input input-text"
            :placeholder="t('akSearch.placeholder')"
            aria-autocomplete="list"
            :aria-controls="
              suggestionsVisible ? 'ak-search-suggestion-listbox' : undefined
            "
            aria-invalid="false"
            aria-labelledby="ak-search-label"
            aria-describedby="ak-search-input-hint"
            autocomplete="off"
            @keyup.enter="doSearch"
            @keydown.esc="isSuggestionShown = false"
            @keydown.down.prevent="focusFirstSuggestion"
            @focus="isSuggestionShown = true"
          />
          <span id="ak-search-input-hint" class="visually-hidden">{{
            t('searchSuggestion.aria/inputHint')
          }}</span>
          <div
            v-if="suggestionsVisible"
            id="ak-search-suggestion-listbox"
            ref="suggestionListbox"
            role="listbox"
            tabindex="-1"
            :aria-label="t('akSearch.suggestions.label')"
            class="autocomplete-suggestions"
            @mousedown.prevent
            @keydown.up.prevent="onListKeyUp"
            @keydown.down.prevent="onListKeyDown"
            @keydown.esc.prevent="returnFocusToInput"
          >
            <div role="presentation" class="suggestion-group-heading">
              <h4>{{ t('akSearch.suggestions.title') }}:</h4>
            </div>
            <NuxtLink
              v-for="(suggestion, index) in suggestions"
              :key="suggestion.path"
              role="option"
              :aria-selected="index === activeIndex"
              class="suggestion-option"
              tabindex="-1"
              :to="akHref(suggestion.path)"
              @click="isSuggestionShown = false"
            >
              {{ suggestion.title }}
            </NuxtLink>
          </div>
        </div>
      </div>
      <div class="column column-d-0.5">
        <div class="form__row">
          <FormOverheidButton
            class="button--align-to-search-field"
            :label="t('search')"
            icon="ic:round-search"
            :full-width="true"
            @click="doSearch"
          />
        </div>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { watchDebounced } from '@vueuse/core'
import algoritmekaderService from '@/services/algoritmekader'
import type { AkSearchSuggestion } from '@/services/algoritmekader'

const { t } = useI18n()
const localePath = useLocalePath()
const router = useRouter()
const route = useRoute()

const searchValue = ref(String(route.query.q ?? ''))
const isSuggestionShown = ref(false)
const suggestions = ref<AkSearchSuggestion[]>([])
const suggestionListbox = ref<HTMLElement | null>(null)
const columnsDiv = ref<HTMLElement | null>(null)
const parentDiv = ref<HTMLElement | null>(null)
const activeIndex = ref(-1)
const suggestionCountAnnouncement = ref('')

watch(
  () => route.query.q,
  (q) => {
    searchValue.value = String(q ?? '')
  }
)

const suggestionsVisible = computed(
  () => isSuggestionShown.value && suggestions.value.length > 0
)

watch(suggestionsVisible, (visible) => {
  if (visible) {
    suggestionCountAnnouncement.value = t(
      'akSearch.suggestions.count',
      suggestions.value.length
    )
  } else {
    activeIndex.value = -1
    if (suggestionCountAnnouncement.value !== '') {
      suggestionCountAnnouncement.value = t('searchSuggestion.aria/closed')
    }
  }
})

const akHref = (path: string) =>
  localePath(path === '/index' ? '/algoritmekader' : `/algoritmekader${path}`)

const getOptions = (): HTMLElement[] =>
  suggestionListbox.value
    ? Array.from(
        suggestionListbox.value.querySelectorAll<HTMLElement>(
          '.suggestion-option'
        )
      )
    : []

const focusOption = (index: number) => {
  getOptions()[index]?.focus()
  activeIndex.value = index
}

const focusFirstSuggestion = () => focusOption(0)

const onListKeyDown = () => {
  const options = getOptions()
  const index = options.indexOf(document.activeElement as HTMLElement)
  if (index < options.length - 1) focusOption(index + 1)
}

const returnFocusToInput = () => {
  isSuggestionShown.value = false
  activeIndex.value = -1
  document.getElementById('ak-search-input')?.focus()
}

const onListKeyUp = () => {
  const index = getOptions().indexOf(document.activeElement as HTMLElement)
  if (index <= 0) returnFocusToInput()
  else focusOption(index - 1)
}

const onFocusOut = (event: FocusEvent) => {
  if (!columnsDiv.value?.contains(event.relatedTarget as Node)) {
    isSuggestionShown.value = false
  }
}

const onClickOutside = (event: Event) => {
  const target = event.target as Node
  if (!document.contains(target)) return
  if (parentDiv.value && !parentDiv.value.contains(target)) {
    isSuggestionShown.value = false
  }
}

onMounted(() => document.addEventListener('click', onClickOutside))
onUnmounted(() => document.removeEventListener('click', onClickOutside))

const doSearch = () => {
  const q = searchValue.value.trim()
  isSuggestionShown.value = false
  suggestions.value = []
  if (q.length < 2) return
  router.push(localePath({ path: '/algoritmekader/zoeken', query: { q } }))
}

watchDebounced(
  searchValue,
  async (value) => {
    activeIndex.value = -1
    if (value.trim().length > 2) {
      suggestions.value = await algoritmekaderService
        .getSearchSuggestions(value.trim())
        .catch(() => [])
    } else {
      suggestions.value = []
    }
  },
  { debounce: 250 }
)
</script>

<style scoped lang="css">
.form__label {
  margin-bottom: 0.25em !important;
}
.less-bottom-margin {
  margin-bottom: 0.5em !important;
}

.autocomplete-suggestions {
  border: 1px solid #ccc;
  max-height: 200px;
  overflow-y: auto;
  background-color: white;
  width: 100%;
  position: absolute;
  z-index: 1;
}
.autocomplete-suggestions div {
  padding: 0.4em;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.autocomplete-suggestions h4 {
  font-size: 0.9em;
  margin-bottom: -0.5em;
}

.suggestion-option {
  display: block;
  padding: 0.4em;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.suggestion-group-heading {
  padding: 0.4em;
}
</style>
