import { config } from '@vue/test-utils'

// `v-internal-links` is registered by a Nuxt plugin (app/plugins/internal-links.ts)
// which vitest never loads. Stub it as a no-op so component tests don't emit
// "Failed to resolve directive" warnings. The directive only delegates link
// clicks at runtime — its behaviour is out of scope for unit tests.
config.global.directives = {
  ...config.global.directives,
  'internal-links': {},
}
