/**
 * plugins/index.ts
 *
 * Automatically included in `./src/main.ts`
 */

// Plugins
import { loadFonts } from './webfontloader'
import vuetify from './vuetify'
import pinia from '../store'
import router from '../router'

// PrimeVue is only used for the Quill rich-text editor wrapper (see main.ts).
// Keep registered until that editor is migrated to a Vuetify-native component.
import PrimeVue from 'primevue/config'

// Types

export function registerPlugins(app: App) {
  loadFonts()
  app.use(vuetify).use(router).use(pinia).use(PrimeVue)
}
