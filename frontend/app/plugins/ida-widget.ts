import { startIdaWidget } from '~~/utils/ida-widget'

// IDA (ida-app) hangt zijn eigen #webchat aan document.body, buiten de DOM die
// Nuxt hydrateert: daarbinnen zou hydration de node vervangen waarin de widget
// zich al gemount heeft. Alleen de volledige pagina zet zelf een element neer,
// en die bestaat pas na de hydration.
export default defineNuxtPlugin((nuxtApp) => {
  if (!useRuntimeConfig().public.assistantEnabled) return

  nuxtApp.hook('app:mounted', () => {
    startIdaWidget().catch((error) => {
      // Nooit een fout op de pagina: de widget blijft dan gewoon weg.
      console.error('IDA start niet:', error)
    })
  })
})
