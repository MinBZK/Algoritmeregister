import nl from '../locales/nl.json'

export default defineI18nConfig(() => ({
  fallbackLocale: 'nl',
  globalInjection: true,
  // A few messages intentionally contain static, developer-controlled HTML
  // (e.g. dashboard.natOrgLegendaDescription, rendered via v-html). They take no
  // user input, so suppress the HTML-in-message warning. escapeParameter keeps
  // any interpolated values escaped as defence-in-depth.
  warnHtmlMessage: false,
  escapeParameter: true,
  messages: {
    nl,
  },
}))
