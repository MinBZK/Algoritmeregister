/**
 * plugins/index.ts
 *
 * Automatically included in `./src/main.ts`
 */

// Plugins
import vuetify from './vuetify'
import pinia from '../store'
import router from '../router'

// PrimeVue is used for exactly one thing: the drag-and-drop page tree
// (views/AkPageTree.vue). Vuetify has no tree component and its labs are off.
//
// PrimeVue 4 needs an explicit theme preset, otherwise its components render
// unstyled -- frontend-beheer-2024 gets away with `app.use(PrimeVue)` because
// it only uses the Quill editor, which brings its own CSS. `Aura` is
// PrimeVue's own default; the `cms-p` prefix keeps its CSS variables from
// colliding with Vuetify's, and its dark mode follows the same `data-theme`
// attribute as the rest of the CMS (see composables/useTheme.ts). The tree's
// look itself comes from assets/styles/_cms.scss.
import PrimeVue from 'primevue/config'
import Aura from '@primeuix/themes/aura'

export function registerPlugins(app: App) {
  app
    .use(vuetify)
    .use(router)
    .use(pinia)
    .use(PrimeVue, {
      theme: {
        preset: Aura,
        options: {
          prefix: 'cms-p',
          darkModeSelector: '[data-theme="dark"]',
          cssLayer: false,
        },
      },
    })
}
