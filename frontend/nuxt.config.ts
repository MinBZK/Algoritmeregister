// https://next.vuetifyjs.com/en/features/treeshaking/#automatic-treeshaking
// import vuetify from 'vite-plugin-vuetify'
import { dirname, resolve } from 'node:path'
import { fileURLToPath } from 'url'
import VueI18nVitePlugin from '@intlify/unplugin-vue-i18n/vite'
// import algoritmeService from './services/algoritme'

const envIsDev = process.env.ENV === 'DEV'

const nuxtConfig = defineNuxtConfig({
  compatibilityDate: '2025-11-07',
  app: {
    head: {
      link: [{ rel: 'icon', type: 'image/png', href: '/favicon.ico' }],
    },
  },
  modules: [
    '@nuxt/eslint',
    '@nuxt/icon',
    '@nuxtjs/i18n',
    'nuxt-security',
    '@nuxtjs/sitemap',
  ],
  eslint: {
    config: {
      stylistic: false,
    },
  },
  icon: {
    localApiEndpoint: '/_nuxt_icon',
    clientBundle: {
      icons: [
        'mdi:chevron-down',
        'mdi:close-thick',
        'mdi:chevron-left',
        'mdi:chevron-right',
        'fluent:arrow-sort-down-lines-24-filled',
        'material-symbols:arrow-forward-ios-rounded',
      ],
      // Prevent bundling entire icon sets
      scan: false,
      sizeLimitKb: 256,
    },
    // Use server API for other icons to reduce bundle size
    serverBundle: 'remote',
  },
  i18n: {
    locales: ['nl'],
    defaultLocale: 'nl',
    strategy: 'prefix',
    rootRedirect: '',
    vueI18n: './i18n.config.ts',
  },
  site: {
    url: process.env.NUXT_APP_BASE_URL || 'https://algoritmes.overheid.nl',
  },
  sitemap: {
    // @nuxtjs/sitemap v5+ no longer auto-discovers this endpoint (nuxt-simple-sitemap v4 did).
    sources: ['/api/_sitemap-urls'],
    exclude: ['/nl/gezond'],
  },
  routeRules: {
    '/en': { redirect: { to: '/nl', statusCode: 301 } },
    '/fy': { redirect: { to: '/nl', statusCode: 301 } },
    '/en/**': { redirect: { to: '/nl/**', statusCode: 301 } },
    '/fy/**': { redirect: { to: '/nl/**', statusCode: 301 } },
    // No content hash in these filenames, so no `immutable` -- after a day the
    // ETag decides. Without this Nitro sends no Cache-Control at all and the
    // homepage carousel refetches a map every time it rotates.
    '/geojson/**': {
      headers: {
        'cache-control': 'public, max-age=86400, stale-while-revalidate=604800',
      },
    },
    // Nitro sets Cache-Control for /_nuxt/** (content-hashed) but not for loose
    // files in public/. Same reasoning as the geojson above.
    '/favicon.ico': {
      headers: {
        'cache-control': 'public, max-age=86400, stale-while-revalidate=604800',
      },
    },
  },
  vite: {
    plugins: [
      VueI18nVitePlugin({
        strictMessage: false,
        include: [
          resolve(dirname(fileURLToPath(import.meta.url)), './locales/*.json'),
        ],
      }),
    ],
    resolve: {
      alias: [
        // Use array format for aliases to ensure proper precedence
        // More specific paths FIRST - root-level directories
        {
          find: '@/types',
          replacement: fileURLToPath(new URL('./types', import.meta.url)),
        },
        {
          find: '@/services',
          replacement: fileURLToPath(new URL('./services', import.meta.url)),
        },
        {
          find: '@/config',
          replacement: fileURLToPath(new URL('./config', import.meta.url)),
        },
        {
          find: '@/layout-config',
          replacement: fileURLToPath(
            new URL('./layout-config', import.meta.url)
          ),
        },
        {
          find: '@/standard-config',
          replacement: fileURLToPath(
            new URL('./standard-config', import.meta.url)
          ),
        },
        {
          find: '@/locales',
          replacement: fileURLToPath(new URL('./locales', import.meta.url)),
        },
        {
          find: '@/i18n',
          replacement: fileURLToPath(new URL('./i18n', import.meta.url)),
        },
        // App-level directories
        {
          find: '@/utils',
          replacement: fileURLToPath(new URL('./app/utils', import.meta.url)),
        },
        {
          find: '@/composables',
          replacement: fileURLToPath(
            new URL('./app/composables', import.meta.url)
          ),
        },
        {
          find: '@/components',
          replacement: fileURLToPath(
            new URL('./app/components', import.meta.url)
          ),
        },
        {
          find: '@/assets',
          replacement: fileURLToPath(new URL('./app/assets', import.meta.url)),
        },
        {
          find: '~~/composables',
          replacement: fileURLToPath(
            new URL('./app/composables', import.meta.url)
          ),
        },
        {
          find: '~~/utils',
          replacement: fileURLToPath(new URL('./app/utils', import.meta.url)),
        },
        {
          find: '~/types',
          replacement: fileURLToPath(new URL('./types', import.meta.url)),
        },
      ],
    },
    css: {
      preprocessorOptions: {
        scss: {
          // https://stackoverflow.com/a/71071183
          // https://stackoverflow.com/a/71540999
          additionalData: `@use "@/assets/styles/global.scss";`,
        },
      },
    },
    build: {
      cssCodeSplit: true,
      // No manualChunks on purpose: forcing node_modules into fixed chunks
      // overrides Rollup's splitting, which is what honours `await import()`.
      // A shared "vendor" chunk pulled the dynamically-imported Highcharts
      // (807 kB) into the eager entry graph of every page, footer pages
      // included, and produced a circular-chunk warning.
    },
  },
  css: ['@/assets/styles/main.scss'],
  runtimeConfig: {
    public: {
      apiBaseUrl: process.env.NUXT_PUBLIC_API_BASE_URL || '',
      NUXT_APP_BASE_URL: process.env.NUXT_APP_BASE_URL || '/',
      aanleverBaseUrl: process.env.NUXT_AANLEVER_BASE_URL || '',
      algoritmekaderUrl:
        process.env.NUXT_PUBLIC_ALGORITMEKADER_URL || '/algoritmekader/',
      assistantEnabled: process.env.NUXT_PUBLIC_ASSISTANT_ENABLED === 'true',
    },
  },
  typescript: {
    typeCheck: true,
  },
  alias: {
    // IMPORTANT: More specific aliases must come BEFORE general ones
    // Root-level directory aliases (services, types, configs are at project root)
    '@/types': fileURLToPath(new URL('./types', import.meta.url)),
    '@/services': fileURLToPath(new URL('./services', import.meta.url)),
    '@/config': fileURLToPath(new URL('./config', import.meta.url)),
    '@/layout-config': fileURLToPath(
      new URL('./layout-config', import.meta.url)
    ),
    '@/standard-config': fileURLToPath(
      new URL('./standard-config', import.meta.url)
    ),
    '@/locales': fileURLToPath(new URL('./locales', import.meta.url)),
    '@/i18n': fileURLToPath(new URL('./i18n', import.meta.url)),
    // App-level directory aliases (components, pages, composables are in app/)
    '@/utils': fileURLToPath(new URL('./app/utils', import.meta.url)),
    '@/composables': fileURLToPath(
      new URL('./app/composables', import.meta.url)
    ),
    '@/components': fileURLToPath(new URL('./app/components', import.meta.url)),
    '@/assets': fileURLToPath(new URL('./app/assets', import.meta.url)),
    // Base aliases (should come LAST to not override specific paths)
    '@': fileURLToPath(new URL('./app', import.meta.url)),
    '~': fileURLToPath(new URL('./app', import.meta.url)),
    '~~': fileURLToPath(new URL('./', import.meta.url)),
    // Support ~~ for app-level directories
    '~~/composables': fileURLToPath(
      new URL('./app/composables', import.meta.url)
    ),
    '~~/utils': fileURLToPath(new URL('./app/utils', import.meta.url)),
    '~/types': fileURLToPath(new URL('./types', import.meta.url)),
  },
  nitro: {
    compressPublicAssets: true,
    minify: true,
    // Dev only. Images in page bodies are root-relative `/api/media/...`:
    // same-origin in production, but Nuxt is on :3000 and the backend on :8000.
    devProxy: {
      '/api': {
        target:
          process.env.NUXT_PUBLIC_API_BASE_URL || 'http://localhost:8000/api',
        changeOrigin: true,
      },
      // Zonder deze regel is de assistent lokaal niet te draaien: de bundel
      // praat met `${window.origin}/ida/api` en dat bestaat op :3000 niet.
      '/ida/api': {
        target:
          process.env.NUXT_PUBLIC_IDA_BASE_URL ||
          'http://localhost:8000/ida/api',
        changeOrigin: true,
      },
    },
  },
  security: {
    headers: {
      crossOriginEmbedderPolicy: false,
      contentSecurityPolicy: {
        'default-src': ["'self'"],
        'base-uri': ["'self'"],
        'font-src': ["'self'"],
        'connect-src': [
          "'self'",
          'https://api.iconify.design',
        ],
        'form-action': ["'self'"],
        'frame-ancestors': ["'self'"],
        'img-src': ["'self'", 'data:'],
        'object-src': ["'none'"],
        'script-src-attr': ["'none'"],
        'script-src-elem': [
          "'self'",
          "'nonce-{{nonce}}'",
          "'sha256-FGCWaiGgvZVfrUaCByTcd17axhgA37SpuPSjBb0MUK0='",
        ],
        'script-src': ["'nonce-{{nonce}}'"],
        'style-src': [
          "'self'",
          "'nonce-{{nonce}}'",
          'https://www.w3.org',
          "'sha256-iDKDruZR4zOvOdjHM4B2dMXZvPW+4KkfQQG24nQQIEg='",
          "'sha256-6CxUj+Gl+jkvAX0QSii1dyHCu+hsTslAx1w/fnxqGNA='",
          "'sha256-aoARGfqdSK6EfiBAN4OBW9aoO8G6gmyJwDX3qzjDG8M='",
          "'sha256-CQAYp0JUk1FawjpfNGhK6D0ysSyGTRTaXuLrXp3AOzU='",
          "'sha256-+Re7dUQMZHn3OLHLFqzeVp2gg7AH1OOuU8yfieqEZXQ='",
          "'sha256-FsUEOTb10xoPKPhXP0e+iYZeJxBGZfwv46nqJqodHm4='",
          "'sha256-mZmh3w3yFbtTejDzVeqsZ7YgPcMFl+wpFrZb9BEWkJM='",
          "'sha256-YNnBn8YRnR6twOO9s263zbW5YZ9YhGa+FFqPzZ2ruww='",
          "'sha256-YiNSlYeVjBEATQiW7lFF3NsZooW2MX/1lEZFSI2fWTo='",
          "'sha256-drAb/GZMWhm16I24AbXlKmqI2n1md1uagU0D3TVAp0Q='",
          "'sha256-tPVN2KMXJnFXi2SksDNHRC0LmeTJMFuqTQ6jX6LCEZ4='",
          "'sha256-Es/Q/5XaAeSTY8EqSHwYBm5hZLrPhsxwtVWDlWzZpO4='",
          "'sha256-emJOe1/uDI+EIoHQQ3qiahLyhXI/MVFyrnAB4NyVbWk='",
        ],
        'style-src-attr': ["'none'"],
        'upgrade-insecure-requests': true,
      },
      referrerPolicy: 'strict-origin-when-cross-origin',
      xContentTypeOptions: 'nosniff',
      xDNSPrefetchControl: 'off',
      xFrameOptions: 'SAMEORIGIN',
      permissionsPolicy: {
        camera: [],
        'display-capture': [],
        fullscreen: [],
        geolocation: [],
        microphone: [],
      },
    },
    csrf: true,
    nonce: true,
    rateLimiter: false,
  },
})

// Overwrite security headers for local development
if (envIsDev) {
  nuxtConfig.security = {
    headers: {
      crossOriginEmbedderPolicy: false,
      contentSecurityPolicy: {
        'base-uri': ["'self'"],
        'font-src': ["'self'", 'https:', 'data:'],
        'form-action': ["'self' localhost:8000"], // Change to "'self' localhost:8000" to make forms works
        'frame-ancestors': ["'self'"],
        'img-src': ["'self'", 'data:'],
        'object-src': ["'none'"],
        'script-src-attr': ["'none'"],
        'style-src': ["'self'", 'https:', "'unsafe-inline'"],
        'upgrade-insecure-requests': true,
      },
      referrerPolicy: 'strict-origin-when-cross-origin',
      xContentTypeOptions: 'nosniff',
      xDNSPrefetchControl: 'off',
      xFrameOptions: 'SAMEORIGIN',
      permissionsPolicy: {
        camera: [],
        'display-capture': [],
        fullscreen: [],
        geolocation: [],
        microphone: [],
      },
    },
    csrf: false,
    rateLimiter: false,
  }
}

export default nuxtConfig
