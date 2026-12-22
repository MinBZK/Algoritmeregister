import { onBeforeUnmount, onMounted, ref, type Ref } from 'vue'

// IDA (ida-app) start met deze instellingen, zie docs/widget-instellingen.md in
// ida-app. Naam en teksten gaan over de hele site; kleuren zijn het blauw van de
// navigatiebalk ($primary), de bubbel dat van de knoppen ($primary-darker).
const siteBlue = '#007bc7'
const buttonBlue = '#154273'
const white = '#ffffff'

export const idaWidgetSettings = {
  botName: 'AI-assistent',
  headerBgColor: siteBlue,
  headerTextColor: white,
  headerBgColorDark: siteBlue,
  headerTextColorDark: white,
  userMessageBgColor: siteBlue,
  userMessageTextColor: white,
  userMessageBgColorDark: siteBlue,
  userMessageTextColorDark: white,
  quickReplyColor: siteBlue,
  bubbleBgColor: buttonBlue,
  bubbleForegroundColor: white,
  bubbleBgColorDark: buttonBlue,
  bubbleForegroundColorDark: white,
  // De oude widget negeerde '#f3f3f3' (een fout in hoofdletters); wit is wat
  // bezoekers kennen.
  inputBgColor: '#ffffff',
  showAvatar: false,
  disclaimerText:
    'Een AI-assistent kan fouten maken. Controleer zelf de informatie.',
  // Bij [ERROR:busy] van de backend of een 429 van de rate limiter.
  busyMessage:
    'Het is op dit moment even te druk om je vraag te beantwoorden. Probeer het over een minuut opnieuw.',
  // Links in antwoorden zijn paden op deze site; zonder siteUrl zet IDA er
  // /ida/ voor.
  siteUrl: '/',
  // Geen allowedDomains: dan laat IDA alleen links en afbeeldingen naar deze
  // site toe, en wordt elke andere link tekst. Anders zet de assistent op
  // verzoek een phishinglink of een extern plaatje in zijn antwoord.
  // Het register bewaart geen gesprekken: geen bewaartermijn te verantwoorden,
  // geen sessie-cookie. Standaard houdt de browser van de bezoeker het vast tot
  // het tabblad sluit, en stuurt de laatste beurten mee met elke vraag. De
  // volgende bezoeker van een baliecomputer vindt niets van zijn voorganger.
  // Alleen wie daar zelf voor kiest, bewaart zijn gesprekken in de browser
  // (local, 30 dagen). De sleutel krijgt een eigen prefix: de widget deelt de
  // opslag met de rest van de site.
  storage: 'session',
  storageChoices: ['session', 'local'],
  storageKey: 'algreg:ida:conversation',
  chatUrl: '/ida/api/messages/stream',
  titleUrl: '/ida/api/title',
  fullPagePath: '/nl/algoritmekader/assistent',
  widget: {
    title: 'AI-assistent',
    subtitle: 'van het Algoritmeregister',
    bubbleText: 'Kan ik je helpen?',
    // De bezoeker moet bij het eerste contact zien dat hij met AI praat
    // (AI-verordening art. 50). IDA toont de zin standaard alleen op de
    // volledige pagina, niet in de widget.
    showDisclaimer: true,
  },
}

// De themakeuze van de bezoeker op de volledige pagina. IDA onthoudt die niet
// zelf als hij op een website staat; de site heeft geen donkere modus, dus
// zonder keuze is het licht.
export const idaColorSchemeKey = 'vueuse-color-scheme'

function storedColorScheme(): 'light' | 'dark' {
  try {
    return localStorage.getItem(idaColorSchemeKey) === 'dark' ? 'dark' : 'light'
  } catch {
    return 'light'
  }
}

function rememberColorScheme(element: HTMLElement) {
  new MutationObserver(() => {
    try {
      localStorage.setItem(
        idaColorSchemeKey,
        element.classList.contains('dark') ? 'dark' : 'light'
      )
    } catch {
      // Privémodus kan de opslag weigeren; dan geldt de keuze alleen hier.
    }
  }).observe(element, { attributes: true, attributeFilter: ['class'] })
}

declare global {
  interface Window {
    IDA?: {
      start: (settings: Record<string, unknown>) => Promise<void>
      open: () => void
    }
  }
}

function loadScript(src: string) {
  return new Promise<void>((resolve, reject) => {
    const script = document.createElement('script')
    script.src = src
    // Anders start IDA zelf, zonder deze instellingen.
    script.dataset.start = 'manual'
    script.onload = () => resolve()
    script.onerror = () => reject(new Error(`${src} laadt niet`))
    document.head.appendChild(script)
  })
}

// Staat de assistent uit of is de backend weg, dan blijft de widget weg en werkt
// de site gewoon. De begroeting en de maximale lengte komen van de backend, net
// als die schakelaar. Op de volledige pagina staat een element met
// data-ida-widget al in de DOM; daar zet IDA het gesprek neer in plaats van de
// knop.
export async function startIdaWidget() {
  const response = await fetch('/ida/api/config/')
  if (!response.ok) return
  const config = (await response.json()) as {
    assistant_available: boolean
    welcome_message: string
    max_input_length: number
  }
  if (!config.assistant_available) return
  await loadScript('/ida/widget.js')
  await window.IDA?.start({
    ...idaWidgetSettings,
    welcomeMessage: config.welcome_message,
    // De volledige pagina begint zonder berichten, met een welkomstscherm.
    page: { subtitle: config.welcome_message },
    maxInputLength: config.max_input_length,
    colorScheme: storedColorScheme(),
  })
  const element = document.getElementById('webchat')
  if (element) rememberColorScheme(element)
}

// De skiplink 'Naar AI-assistent' springt naar #chat-widget-trigger, en dat
// element maakt de bundel. Laadt die niet, dan is de skiplink een dode tabstop,
// dus tonen we hem pas als het element er is. Dit stond eerst als
// `body:not(:has(#chat-widget-trigger))` in de CSS, maar zo'n :has() op <body>
// laat de browser bij elke DOM-wijziging de hele pagina opnieuw stijlen: het
// uitklappen van het dashboard (Highcharts) bevroor daardoor enkele seconden.
// Deze observer kijkt alleen tot het element er is en stopt dan.
const WIDGET_WAIT_MS = 30_000

export function useIdaWidgetReady(): Ref<boolean> {
  const ready = ref(false)
  let observer: MutationObserver | null = null
  let timer: ReturnType<typeof setTimeout> | undefined

  const stop = () => {
    observer?.disconnect()
    observer = null
    clearTimeout(timer)
  }
  const check = () => {
    if (!document.getElementById('chat-widget-trigger')) return
    ready.value = true
    stop()
  }

  onMounted(() => {
    check()
    if (ready.value) return
    observer = new MutationObserver(check)
    observer.observe(document.body, { childList: true, subtree: true })
    timer = setTimeout(stop, WIDGET_WAIT_MS)
  })
  onBeforeUnmount(stop)

  return ready
}

// Skiplink 'Naar AI-assistent': opent de widget, of zet de focus in het
// invoerveld als hij al open is.
export function openIdaWidget(event: Event) {
  if (!window.IDA) return
  event.preventDefault()
  window.IDA.open()
}
