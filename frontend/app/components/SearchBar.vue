<template>
  <div class="block-search">
    <!-- Step 2: State-aware live region -->
    <div aria-live="polite" aria-atomic="true" class="visually-hidden">
      {{ suggestionCountAnnouncement }}
    </div>

    <span
      v-if="type === 'default'"
      id="search-label"
      class="form__label form__label--accent"
    >
      <i18n-t :keypath="keypath" tag="span" scope="global">
        <template #n>
          <span v-if="router.currentRoute.value.meta.title === 'Home'"
            ><NuxtLink :to="localePath(`/algoritme`)">
              {{ totalCount === 0 ? nAlgorithms : totalCount }}
            </NuxtLink>
          </span>
          <span v-else>
            {{ totalCount === 0 ? nAlgorithms : totalCount }}
          </span>
        </template>
      </i18n-t>
    </span>
    <div
      ref="searchBarColumnsDiv"
      class="columns"
      @focusout="onSearchBarFocusOut"
    >
      <div class="column column-d-5">
        <div ref="searchBarParentDiv" class="form__row less-bottom-margin">
          <input
            id="input-text-98789"
            v-model="searchValue"
            type="text"
            name="98789"
            class="input input-text"
            :placeholder="p(placeholderHint)"
            aria-autocomplete="list"
            :aria-controls="
              suggestionsVisible ? 'search-suggestion-listbox' : undefined
            "
            aria-invalid="false"
            aria-labelledby="search-label"
            aria-describedby="search-input-hint"
            autocomplete="off"
            @keyup.enter="doSearch"
            @keydown.esc="isSuggestionShown = false"
            @keydown.down.prevent="focusFirstSuggestion"
            @focus="isSuggestionShown = true"
          />
          <span id="search-input-hint" class="visually-hidden">{{
            t('searchSuggestion.aria/inputHint')
          }}</span>
          <!-- Step 3: Dynamic aria-label on listbox -->
          <div
            v-if="suggestionsVisible"
            id="search-suggestion-listbox"
            ref="suggestionListbox"
            role="listbox"
            tabindex="-1"
            :aria-label="listboxLabel"
            class="autocomplete-suggestions"
            @mousedown="onListboxMousedown"
            @keydown.up.prevent="onListKeyUp"
            @keydown.down.prevent="onListKeyDown"
            @keydown.esc.prevent="returnFocusToInput"
          >
            <!-- State 2: Algorithm suggestions -->
            <template v-if="suggestionState === SuggestionState.algorithms">
              <div role="presentation" class="suggestion-group-heading">
                <h4>{{ t('searchSuggestion.title') }}:</h4>
              </div>
              <NuxtLink
                v-for="(suggestion, index) in suggestionList"
                :key="suggestion.lars"
                role="option"
                :aria-selected="index === activeIndex"
                class="suggestion-option"
                tabindex="-1"
                :to="localePath(`/algoritme/${suggestion.lars}`)"
              >
                {{ suggestion.name }} |
                {{ suggestion.organization }}
              </NuxtLink>
            </template>
            <!-- State 1: Multiple organisation matches -->
            <template v-if="suggestionState === SuggestionState.organisations">
              <div role="presentation" class="suggestion-group-heading">
                <!-- Step 5: Hint for screen readers that this is a refinement step -->
                <h4>{{ t('orgSuggestionSearch.title') }}</h4>
                <span class="visually-hidden">{{
                  t('searchSuggestion.aria/orgSelectHint')
                }}</span>
              </div>
              <NuxtLink
                v-for="(org, index) in suggestionOrgSearch!.organisations"
                :key="org.org_id ?? org.code"
                role="option"
                :aria-selected="index === activeIndex"
                class="suggestion-option"
                tabindex="-1"
                @mousedown.prevent
                @keydown.enter.prevent="setValueSearchBar(org, true)"
                @click.prevent="setValueSearchBar(org, false)"
              >
                {{ org.name }}
              </NuxtLink>
            </template>
            <!-- State 3: Single org selected → 3 fixed choices -->
            <template v-if="suggestionState === SuggestionState.orgChoices">
              <div role="presentation" class="suggestion-group-heading">
                <h4>{{ t('orgSuggestionSearch.title') }}</h4>
              </div>
              <NuxtLink
                role="option"
                :aria-selected="activeIndex === 0"
                class="suggestion-option"
                tabindex="-1"
                :to="localePath('/')"
                @click.prevent="handleSearch(true)"
              >
                {{
                  t('orgSuggestionSearch.OrgSpecificSearch', {
                    organisation:
                      suggestionOrgSearch?.organisations?.[0]?.name ?? '',
                  })
                }}
              </NuxtLink>
              <NuxtLink
                role="option"
                :aria-selected="activeIndex === 1"
                class="suggestion-option"
                tabindex="-1"
                :to="localePath('/')"
                @click.prevent="
                  suggestionOrgSearch &&
                  handleRedirectOrgPage(suggestionOrgSearch)
                "
              >
                {{
                  t('orgSuggestionSearch.RedirectToOrgPage', {
                    organisation:
                      suggestionOrgSearch?.organisations[0]?.name || '',
                  })
                }}
              </NuxtLink>
              <NuxtLink
                role="option"
                :aria-selected="activeIndex === 2"
                class="suggestion-option"
                tabindex="-1"
                :to="localePath('/')"
                @click.prevent="handleSearch(false)"
              >
                {{
                  t('orgSuggestionSearch.OrgGenericSearch', {
                    searchQuery: searchValue,
                  })
                }}
              </NuxtLink>
            </template>
          </div>
        </div>
      </div>
      <div class="column column-d-0.5">
        <div class="form__row">
          <FormOverheidButton
            class="button--align-to-search-field"
            :label="search"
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
import { Language } from '@/types/algoritme'
import { watchDebounced } from '@vueuse/core'
import type { Suggestion } from '@/types/algoritme'
import algoritmeService from '@/services/algoritme'
import type { SearchSuggestionResult } from '@/services/algoritme'
import organisationService from '@/services/organisation'
import type {
  OrganisationMappingResult,
  OrganisationSearchSuggestionResponse,
  SuggestionStateValue,
} from '@/types/organisation'
import { SuggestionState } from '@/types/organisation'

withDefaults(
  defineProps<{
    type?: 'default' | 'no-link'
    placeholderHint?: string
    keypath?: string
    totalCount?: number | null
  }>(),
  {
    type: 'default',
    placeholderHint: 'Zoekbalk.hint',
    keypath: 'searchExplanation',
    totalCount: 0,
  }
)

const { t } = useI18n()
const { p } = useTextLoader()

const emit =
  defineEmits<(e: 'input' | 'doSearch', searchValue: string) => void>()

const searchValue = ref(useRoute().query.searchtext || '')
const isSuggestionShown = ref<boolean>(true)
const suggestionList = ref<Suggestion[]>([])
const suggestionResults = ref<SearchSuggestionResult | null>()
const suggestionOrgSearch = ref<OrganisationSearchSuggestionResponse | null>()
const router = useRouter()
const suggestionListbox = ref<HTMLElement | null>(null)
const searchBarColumnsDiv = ref<HTMLElement | null>(null)
// Index of the option that currently has keyboard focus, so exactly one option
// reports aria-selected="true". -1 means focus is on the input, not an option.
const activeIndex = ref(-1)

const { data } = await algoritmeService.getTotalCount()
const nAlgorithms = data

const search = computed(() => t('search'))
const localePath = useLocalePath()

const suggestionsVisible = computed(
  () =>
    isSuggestionShown.value &&
    (suggestionList.value.length > 0 ||
      (suggestionOrgSearch.value?.organisations?.length ?? 0) > 0)
)

// Step 1: Explicit state computed
const suggestionState = computed((): SuggestionStateValue => {
  if (suggestionList.value.length > 0) return SuggestionState.algorithms
  const orgCount = suggestionOrgSearch.value?.organisations?.length ?? 0
  if (orgCount >= 2) return SuggestionState.organisations
  if (orgCount === 1) return SuggestionState.orgChoices
  return SuggestionState.empty
})

// Step 3: Dynamic listbox label
const listboxLabel = computed(() => {
  switch (suggestionState.value) {
    case SuggestionState.organisations:
      return t('searchSuggestion.aria/labelOrganisations')
    case SuggestionState.algorithms:
      return t('searchSuggestion.aria/labelAlgorithms')
    case SuggestionState.orgChoices:
      return t('searchSuggestion.aria/labelOrgChoices', {
        org: suggestionOrgSearch.value?.organisations[0]?.name ?? '',
      })
    default:
      return t('searchSuggestion.title')
  }
})

// Step 2: State-aware live region announcement
const suggestionCountAnnouncement = ref('')

const announce = () => {
  switch (suggestionState.value) {
    case SuggestionState.organisations:
      suggestionCountAnnouncement.value = t(
        'searchSuggestion.aria/countOrganisations',
        suggestionOrgSearch.value!.organisations.length
      )
      break
    case SuggestionState.algorithms:
      suggestionCountAnnouncement.value = t(
        'searchSuggestion.aria/countAlgorithms',
        suggestionList.value.length
      )
      break
    case SuggestionState.orgChoices:
      suggestionCountAnnouncement.value = t(
        'searchSuggestion.aria/orgChoices',
        { org: suggestionOrgSearch.value?.organisations[0]?.name ?? '' }
      )
      break
  }
}

watch(suggestionsVisible, (visible) => {
  if (visible) {
    announce()
  } else {
    activeIndex.value = -1
    if (suggestionCountAnnouncement.value !== '') {
      suggestionCountAnnouncement.value = t('searchSuggestion.aria/closed')
    }
  }
})

// Re-announce when state changes (handles State 1 → State 3 transition)
watch(suggestionState, (state) => {
  if (!suggestionsVisible.value || state === SuggestionState.empty) return
  announce()
})

// Keyboard navigation via querySelectorAll (reliable across component types)
const getSuggestionOptions = (): HTMLElement[] => {
  if (!suggestionListbox.value) return []
  return Array.from(
    suggestionListbox.value.querySelectorAll<HTMLElement>('.suggestion-option')
  )
}

const focusFirstSuggestion = () => {
  getSuggestionOptions()[0]?.focus()
  activeIndex.value = 0
}

const onListKeyDown = () => {
  const options = getSuggestionOptions()
  const current = document.activeElement as HTMLElement
  const index = options.indexOf(current)
  if (index < options.length - 1) {
    options[index + 1]?.focus()
    activeIndex.value = index + 1
  }
}

const onListKeyUp = () => {
  const options = getSuggestionOptions()
  const current = document.activeElement as HTMLElement
  const index = options.indexOf(current)
  if (index <= 0) {
    returnFocusToInput()
  } else {
    options[index - 1]?.focus()
    activeIndex.value = index - 1
  }
}

const returnFocusToInput = () => {
  isSuggestionShown.value = false
  activeIndex.value = -1
  document.getElementById('input-text-98789')?.focus()
}

const searchBarParentDiv = ref<HTMLDivElement | null>(null)
const onSearchBarFocusOut = (event: FocusEvent) => {
  if (suppressFocusOut) return
  if (
    searchBarColumnsDiv.value &&
    !searchBarColumnsDiv.value.contains(event.relatedTarget as Node)
  ) {
    isSuggestionShown.value = false
  }
}

const handleClickOutsideParentDiv = (event: Event) => {
  const target = event.target as Node
  // If target was removed from DOM during the click (e.g. State 1 → State 3 transition), ignore
  if (!document.contains(target)) return
  if (searchBarParentDiv.value && !searchBarParentDiv.value.contains(target)) {
    isSuggestionShown.value = false
  }
}

onMounted(() => {
  document.addEventListener('click', handleClickOutsideParentDiv)
})

onUnmounted(() => {
  document.removeEventListener('click', handleClickOutsideParentDiv)
})

const doSearch = () => {
  emit('doSearch', searchValue.value as string)
  suggestionList.value = []
  suggestionOrgSearch.value = null
}

// Step 4: State 1 → State 3 transition
// Set state directly from existing data — no API call, no debounce wait
let skipNextDebounce = false
let suppressFocusOut = false

const onListboxMousedown = (event: MouseEvent) => {
  event.preventDefault() // keep focus on input
}

const setValueSearchBar = async (
  organisation: OrganisationMappingResult,
  moveFocus: boolean
) => {
  skipNextDebounce = true
  suppressFocusOut = true
  searchValue.value = organisation.name
  suggestionList.value = []
  // Directly reduce to the selected org so suggestionState becomes 'org-choices'
  suggestionOrgSearch.value = { organisations: [organisation] }
  isSuggestionShown.value = true
  await nextTick()
  if (moveFocus) {
    focusFirstSuggestion()
  }
  suppressFocusOut = false
}

const handleRedirectOrgPage = (
  suggestionOrgSearch: OrganisationSearchSuggestionResponse
) => {
  const organisation = suggestionOrgSearch.organisations?.[0]
  if (!organisation) return

  let targetPath = '/map/organisatie-niet-gepubliceerd'
  if (organisation.count === 0 && !organisation.show_page) {
    targetPath = '/map/organisatie-niet-aangesloten'
  } else if ((organisation.count ?? 0) > 0 || organisation.show_page) {
    targetPath = `/organisatie/${organisation.org_id ?? ''}`
  }
  router.push(localePath(targetPath))
}

const handleSearch = async (isOrgSpecificSearch: boolean) => {
  const response = await organisationService.getFullNameOrganisation(
    searchValue.value as string,
    Language.NLD
  )
  const organisation = response?.organisations[0]
  const query = isOrgSpecificSearch
    ? {
        organisation: organisation?.org_id,
        include_children: 'true',
        page: '1',
      }
    : { searchtext: searchValue.value }

  if (organisation?.count === 0 && !organisation?.show_page) {
    router.push(localePath('/map/organisatie-niet-aangesloten'))
  } else {
    router.push(localePath({ name: 'algoritme', query }))
  }
  suggestionOrgSearch.value = null
}

async function performSuggestionSearch(searchValue: string) {
  suggestionResults.value = await algoritmeService.getSearchSuggestion(
    searchValue,
    Language.NLD
  )
}

async function performOrganisationSearch(searchValue: string) {
  suggestionOrgSearch.value = await organisationService.getFullNameOrganisation(
    searchValue,
    Language.NLD
  )
}

watchDebounced(
  searchValue,
  async () => {
    if (skipNextDebounce) {
      skipNextDebounce = false
      return
    }
    // New results replace the option list; drop any stale active selection.
    activeIndex.value = -1
    if (searchValue.value.length > 2) {
      isSuggestionShown.value = true
      await performOrganisationSearch(searchValue.value as string)
      if (suggestionOrgSearch.value) {
        suggestionList.value = []
      } else {
        suggestionOrgSearch.value = null
        await performSuggestionSearch(searchValue.value as string)
        suggestionList.value = suggestionResults.value?.algorithms || []
      }
    } else {
      suggestionList.value = []
      suggestionOrgSearch.value = null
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
