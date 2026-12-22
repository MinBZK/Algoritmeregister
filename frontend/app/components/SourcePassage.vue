<template>
  <div v-if="status" class="source-passage" data-bronpassage-melding>
    <p id="bronpassage-tekst" class="source-passage__text">
      {{ message
      }}<span v-if="detail" class="visually-hidden">{{ ` ${detail}` }}</span>
    </p>
    <button
      ref="closeButton"
      type="button"
      class="button"
      aria-describedby="bronpassage-tekst"
      :aria-keyshortcuts="status === 'found' ? 'Escape' : undefined"
      :tabindex="status === 'found' ? -1 : undefined"
      @click="close"
    >
      {{
        t(
          status === 'found'
            ? 'sourcePassage.closeMarking'
            : 'sourcePassage.closeNotice'
        )
      }}
    </button>
  </div>
  <div class="visually-hidden" aria-live="polite" data-bronpassage-melding>
    {{ announcement }}
  </div>
</template>

<script setup lang="ts">
import {
  findPassage,
  focusWithNote,
  markPassage,
  PASSAGE_FOCUS_ATTR,
  reachesEnd,
  tabStopsAround,
} from '@/composables/useSourcePassage'
import { unescapeI18nParam } from '@/utils/unescape-i18n-param'

const props = defineProps<{ root: HTMLElement | null }>()

const { t } = useI18n()
const route = useRoute()
const router = useRouter()
const status = ref<'found' | 'missing' | null>(null)
const message = ref('')
const detail = ref('')
const announcement = ref('')
const closeButton = ref<HTMLButtonElement | null>(null)
let clear: ((keepFocusable?: boolean) => void) | null = null
let passage: HTMLElement | null = null
let removeNote: (() => void) | null = null
let replaced: MutationObserver | null = null

const CLOSED_NOTE_MS = 2000

const queryText = (value: unknown) => (typeof value === 'string' ? value : '')
const TRAILING_PUNCTUATION = '.,;:!?'
// A loop, not /[.,;:!?]+$/: that regex is quadratic on a long punctuation run
// that does not end the string, and the words come straight from the URL.
const quoted = (words: string) => {
  let end = words.length
  while (end > 0 && TRAILING_PUNCTUATION.includes(words.charAt(end - 1))) end--
  return words.slice(0, end)
}

function reset(keepFocusable = false) {
  replaced?.disconnect()
  replaced = null
  removeNote?.()
  removeNote = null
  clear?.(keepFocusable)
  clear = null
  passage = null
  status.value = null
  message.value = ''
  detail.value = ''
  announcement.value = ''
}

function closeMarking() {
  const fromBanner = !!document.activeElement?.closest('.source-passage')
  const element = passage
  reset(true)
  // Escape op de passage of de pagina laat de focus staan; dan alleen de melding.
  if (!fromBanner || !element?.isConnected) {
    announcement.value = t('sourcePassage.closed')
    return
  }
  // De knop verdwijnt met de balk: de focus gaat terug naar de passage.
  element.scrollIntoView({ block: 'nearest' })
  removeNote = focusWithNote(
    element,
    t('sourcePassage.closed'),
    'start',
    CLOSED_NOTE_MS
  )
}

function forgetPassage() {
  const { bron_van, bron_tot, ...query } = route.query
  if (bron_van === undefined && bron_tot === undefined) return
  router.replace({ query, hash: route.hash })
}

function close() {
  forgetPassage()
  if (status.value === 'found') return closeMarking()
  reset()
  // De knop verdwijnt met de balk; zonder nieuwe focus viel die naar <body>.
  const heading = props.root?.querySelector('h1')
  heading?.setAttribute('tabindex', '-1')
  heading?.setAttribute(PASSAGE_FOCUS_ATTR, '')
  heading?.focus()
}

function focusSection() {
  const id = decodeURIComponent(route.hash.slice(1))
  const section = id
    ? props.root?.querySelector<HTMLElement>(`#${CSS.escape(id)}`)
    : null
  section?.setAttribute('tabindex', '-1')
  section?.setAttribute(PASSAGE_FOCUS_ATTR, '')
  section?.focus({ preventScroll: true })
  section?.scrollIntoView({ block: 'center' })
}

function apply() {
  const start = queryText(route.query.bron_van)
  const end = queryText(route.query.bron_tot)
  if (!start && !status.value) return
  reset()
  if (!start || !props.root) return
  const range = findPassage(props.root, start, end)
  if (range) {
    ;({ clear, passage } = markPassage(range))
    // De algoritmepagina wisselt na het laden haar accordeons voor tabbladen; de
    // gemarkeerde tekst verdwijnt dan met de accordeons.
    // collapsed in de browser; jsdom laat de range in de losgemaakte tekst staan.
    const gone = () => range.collapsed || !range.startContainer.isConnected
    replaced = new MutationObserver(() => gone() && apply())
    replaced.observe(props.root, { childList: true, subtree: true })
    status.value = 'found'
    message.value = t('sourcePassage.found')
    // De markering zelf bereikt geen schermlezer; begin en eind staan daarom in tekst.
    detail.value = unescapeI18nParam(
      end !== start && reachesEnd(range, end)
        ? t('sourcePassage.foundRange', {
            start: quoted(start),
            end: quoted(end),
          })
        : t('sourcePassage.foundSingle', { start: quoted(start) })
    )
    if (passage)
      removeNote = focusWithNote(
        passage,
        t('sourcePassage.keyboardHint'),
        'end'
      )
  } else {
    status.value = 'missing'
    message.value = t('sourcePassage.missing')
    // De browser sprong al naar #sectie, maar deze balk kwam erna en lag erover.
    focusSection()
  }
  announcement.value = [message.value, detail.value].join(' ').trim()
}

// Niet route.fullPath: een klik in de inhoudsopgave wisselt alleen de hash. Een
// andere pagina meldt zich via page:finish, als haar inhoud er staat.
watch(() => [props.root, route.query.bron_van, route.query.bron_tot], apply, {
  flush: 'post',
})
// Escape alleen vanaf de balk, de passage of de pagina zelf: de assistent, menu's
// en begripsuitleg houden hun eigen Escape.
function closeOnEscape(event: KeyboardEvent) {
  if (event.key !== 'Escape' || event.defaultPrevented) return
  if (status.value !== 'found') return
  const focused = document.activeElement
  if (
    focused &&
    focused !== document.body &&
    !focused.closest('[data-bronpassage-melding], [data-bronpassage-focus]')
  )
    return
  close()
}

// De knop staat bovenaan, maar zit niet in de gewone tabvolgorde: Tab vanaf de
// passage (of de tabstop ervoor) gaat naar de knop, en daarna verder na de
// passage. Shift+Tab loopt dezelfde weg terug, langs de passage heen: die heeft
// geen zichtbare focus en is alleen het beginpunt bij het openen.
function moveFocusWithTab(event: KeyboardEvent) {
  if (event.key !== 'Tab' || event.defaultPrevented) return
  if (event.altKey || event.ctrlKey || event.metaKey) return
  const button = closeButton.value
  if (status.value !== 'found' || !button || !passage?.isConnected) return
  const focused = document.activeElement
  const { previous, next } = tabStopsAround(passage)
  let target: HTMLElement | undefined
  if (focused === button) target = event.shiftKey ? previous : next
  else if (!event.shiftKey && (focused === passage || focused === previous))
    target = button
  else if (event.shiftKey && focused === next) target = button
  if (!target) return
  event.preventDefault()
  target.focus()
}

function onKeydown(event: KeyboardEvent) {
  closeOnEscape(event)
  moveFocusWithTab(event)
}

const stopPageHook = useNuxtApp().hook('page:finish', () => nextTick(apply))
onMounted(() => {
  document.addEventListener('keydown', onKeydown)
  apply()
})
onBeforeUnmount(() => {
  document.removeEventListener('keydown', onKeydown)
  stopPageHook()
  reset()
})
</script>
