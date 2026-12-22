import { defineConfig } from 'vitest/config'
import vue from '@vitejs/plugin-vue'
import AutoImport from 'unplugin-auto-import/vite'
import { fileURLToPath, URL } from 'node:url'

export default defineConfig({
  plugins: [
    vue(),
    // Mirror Nuxt's runtime auto-imports for the test files only. The public
    // app gets `ref`, `computed`, `watch`, etc. injected by Nuxt at build
    // time, but unit tests run under plain Vitest where those globals don't
    // exist. Scoping `include` to the spec files keeps the composable sources
    // untouched — they still read the globals provided via `vi.stubGlobal(...)`
    // (e.g. the deliberate no-op `watch` stub), so test behaviour is unchanged.
    // `dts: false` because Nuxt already declares these globals in `.nuxt`;
    // emitting another declaration would clash under `nuxt typecheck`.
    AutoImport({
      include: [/tests\/unit\/.*\.spec\.ts$/],
      imports: ['vue'],
      dts: false,
    }),
  ],
  resolve: {
    // Mirrors Nuxt 4's tsconfig path mapping: most `@/*` paths resolve to
    // srcDir `app/*`, but specific top-level dirs (types, services, config,
    // *-config) live at the project root and are aliased there explicitly.
    alias: {
      '@/types': fileURLToPath(new URL('./types', import.meta.url)),
      '@/services': fileURLToPath(new URL('./services', import.meta.url)),
      '@/config': fileURLToPath(new URL('./config', import.meta.url)),
      '@/layout-config': fileURLToPath(
        new URL('./layout-config', import.meta.url)
      ),
      '@/standard-config': fileURLToPath(
        new URL('./standard-config', import.meta.url)
      ),
      '@/utils': fileURLToPath(new URL('./app/utils', import.meta.url)),
      '@/composables': fileURLToPath(
        new URL('./app/composables', import.meta.url)
      ),
      '@/components': fileURLToPath(
        new URL('./app/components', import.meta.url)
      ),
      '@/assets': fileURLToPath(new URL('./app/assets', import.meta.url)),
      // `~~` is rootDir, but nuxt.config.ts remaps these two subpaths into
      // srcDir (`app/`). Must be listed before the bare `~~` to win.
      '~~/composables': fileURLToPath(
        new URL('./app/composables', import.meta.url)
      ),
      '~~/utils': fileURLToPath(new URL('./app/utils', import.meta.url)),
      '~/types': fileURLToPath(new URL('./types', import.meta.url)),
      '@': fileURLToPath(new URL('./app', import.meta.url)),
      '~': fileURLToPath(new URL('./app', import.meta.url)),
      '~~': fileURLToPath(new URL('.', import.meta.url)),
    },
  },
  test: {
    environment: 'happy-dom',
    include: ['tests/unit/**/*.spec.ts'],
    setupFiles: ['tests/unit/setup.ts'],
    coverage: {
      // Istanbul instead of v8 — istanbul handles TS generics in composables;
      // v8 uses rollup's parser which chokes on `useState<T>(...)` etc.
      provider: 'istanbul',
      // lcov paths relative to the repo root, like the two admin apps, so
      // Sonar (scanning from the root) resolves every record to one file.
      reporter: [
        'text',
        'html',
        [
          'lcov',
          { projectRoot: fileURLToPath(new URL('..', import.meta.url)) },
        ],
        'cobertura',
        'json-summary',
      ],
      include: [
        'services/**/*.ts',
        'app/composables/**/*.ts',
        'app/utils/**/*.ts',
      ],
      // index.ts and fetchApi.ts are thin Nuxt auto-import glue; the same two
      // are in sonar-project.properties' sonar.coverage.exclusions. Listing
      // utils one by one here left new ones (canonical-path.ts) tested but
      // unreported, while Sonar counted them as 0%.
      exclude: [
        'node_modules/',
        '.nuxt/',
        'tests/e2e/',
        '**/*.spec.ts',
        'app/utils/index.ts',
        'app/utils/fetchApi.ts',
      ],
      all: true,
      thresholds: {
        // Locked at the current baseline. Ratchet upward only.
        lines: 91,
        statements: 89,
        functions: 85,
        branches: 55,
      },
    },
  },
})
