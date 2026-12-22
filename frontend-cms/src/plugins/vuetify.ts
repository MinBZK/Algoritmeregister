/**
 * plugins/vuetify.ts
 *
 * Framework documentation: https://vuetifyjs.com
 *
 * Vuetify only renders dialogs, data tables and selects in this app; the rest
 * is plain HTML with the design's ar-* classes. The colours below mirror the
 * --ar-* tokens in assets/styles/_tokens.scss so both look the same, and the
 * `dark` theme is switched together with `data-theme` by useTheme().
 */

// Styles
import '@mdi/font/css/materialdesignicons.css'
import 'vuetify/styles'

// Composables
import { createVuetify } from 'vuetify'
import { nl } from 'vuetify/locale'

// https://vuetifyjs.com/en/introduction/why-vuetify/#feature-guides
export default createVuetify({
  theme: {
    defaultTheme: 'light',
    themes: {
      light: {
        dark: false,
        colors: {
          background: '#f4f6f8',
          surface: '#ffffff',
          'on-surface': '#252c33',
          'on-background': '#252c33',
          primary: '#01689b',
          secondary: '#154273',
          error: '#d52b1e',
          warning: '#a35a00',
          success: '#39870c',
          info: '#007bc7',
        },
      },
      dark: {
        dark: true,
        colors: {
          background: '#12171c',
          surface: '#1b2127',
          'on-surface': '#f4f6f8',
          'on-background': '#f4f6f8',
          primary: '#007bc7',
          secondary: '#7cc0ea',
          error: '#f08a80',
          warning: '#e6b26a',
          success: '#a7d68a',
          info: '#7cc0ea',
        },
      },
    },
  },
  defaults: {
    VBtn: { variant: 'flat', rounded: 'md' },
    VCard: { flat: true },
    VTextField: { variant: 'outlined', density: 'comfortable' },
    VTextarea: { variant: 'outlined', density: 'comfortable' },
    VSelect: { variant: 'outlined', density: 'comfortable' },
    VDataTable: { density: 'comfortable' },
  },
  locale: {
    locale: 'nl',
    messages: { nl },
  },
})
