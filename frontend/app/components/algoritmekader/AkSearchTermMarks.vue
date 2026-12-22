<template>
  <div v-if="status" class="source-passage" data-zoekterm-melding>
    <p id="zoekterm-tekst" class="source-passage__text">{{ message }}</p>
    <button
      ref="closeButton"
      type="button"
      class="button"
      aria-describedby="zoekterm-tekst"
      :aria-keyshortcuts="status === 'found' ? 'Escape' : undefined"
      @click="close"
    >
      {{
        t(
          status === 'found'
            ? 'akSearch.marks.closeMarking'
            : 'akSearch.marks.closeNotice'
        )
      }}
    </button>
  </div>
  <div class="visually-hidden" aria-live="polite" data-zoekterm-melding>
    {{ announcement }}
  </div>
</template>

<script setup lang="ts">
import { PASSAGE_FOCUS_ATTR } from '@/composables/useSourcePassage'
import {
  findTermRanges,
  firstInSection,
  markTerms,
  searchTerms,
} from '@/composables/useSearchTermMarks'
import { unescapeI18nParam } from '@/utils/unescape-i18n-param'

const props = defineProps<{ root: HTMLElement | null }>()

const { t } = useI18n()
const route = useRoute()
const router = useRouter()
const status = ref<'found' | 'missing' | null>(null)
const message = ref('')
const announcement = ref('')
const closeButton = ref<HTMLButtonElement | null>(null)
let clear: (() => void) | null = null
let replaced: MutationObserver | null = null

const zoekterm = () =>
  typeof route.query.zoekterm === 'string' ? route.query.zoekterm.trim() : ''

function reset() {
  replaced?.disconnect()
  replaced = null
  clear?.()
  clear = null
  status.value = null
  message.value = ''
  announcement.value = ''
}

function forgetTerm() {
  const { zoekterm, ...query } = route.query
  if (zoekterm === undefined) return
  router.replace({ query, hash: route.hash })
}

function close() {
  forgetTerm()
  reset()
  const heading = props.root?.querySelector('h1')
  heading?.setAttribute('tabindex', '-1')
  heading?.setAttribute(PASSAGE_FOCUS_ATTR, '')
  heading?.focus()
}

function sectionOfHash() {
  const id = decodeURIComponent(route.hash.slice(1))
  return id ? props.root?.querySelector(`#${CSS.escape(id)}`) : null
}

function scrollTo(element: HTMLElement | null | undefined, focus = true) {
  if (!element) return
  for (
    let details = element.closest('details');
    details;
    details = details.parentElement?.closest('details') ?? null
  ) {
    details.open = true
  }
  if (focus) {
    element.setAttribute('tabindex', '-1')
    element.setAttribute(PASSAGE_FOCUS_ATTR, '')
    element.focus({ preventScroll: true })
  }
  element.scrollIntoView({ block: 'center' })
}

function focusClose() {
  nextTick(() => {
    const button = closeButton.value
    if (!button?.parentElement) return
    button.focus({ preventScroll: true })
    if (getComputedStyle(button.parentElement).position !== 'sticky')
      button.scrollIntoView({ block: 'nearest' })
  })
}

function apply() {
  const term = zoekterm()
  if (!term && !status.value) return
  reset()
  if (!term || !props.root) return
  const ranges = findTermRanges(props.root, searchTerms(term))
  const section = sectionOfHash()
  if (ranges.length > 0) {
    clear = markTerms(ranges)
    const gone = () =>
      ranges.some(
        (range) => range.collapsed || !range.startContainer.isConnected
      )
    replaced = new MutationObserver(() => gone() && apply())
    replaced.observe(props.root, { childList: true, subtree: true })
    status.value = 'found'
    message.value = unescapeI18nParam(t('akSearch.marks.found', { term }))
    announcement.value = unescapeI18nParam(
      t('akSearch.marks.count', { term, n: ranges.length }, ranges.length)
    )
    scrollTo(
      firstInSection(ranges, section)?.startContainer.parentElement,
      false
    )
    focusClose()
  } else {
    status.value = 'missing'
    message.value = unescapeI18nParam(t('akSearch.marks.missing', { term }))
    announcement.value = message.value
    scrollTo(section as HTMLElement | null)
  }
}

watch(() => [props.root, route.query.zoekterm], apply, { flush: 'post' })
// Escape alleen vanaf de balk of de pagina zelf: de assistent, menu's en
// begripsuitleg houden hun eigen Escape.
function closeOnEscape(event: KeyboardEvent) {
  if (event.key !== 'Escape' || event.defaultPrevented) return
  if (status.value !== 'found') return
  const focused = document.activeElement
  if (
    focused &&
    focused !== document.body &&
    !focused.closest('[data-zoekterm-melding]')
  )
    return
  close()
}

const stopPageHook = useNuxtApp().hook('page:finish', () => nextTick(apply))
onMounted(() => {
  document.addEventListener('keydown', closeOnEscape)
  apply()
})
onBeforeUnmount(() => {
  document.removeEventListener('keydown', closeOnEscape)
  stopPageHook()
  reset()
})
</script>
