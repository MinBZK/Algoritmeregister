import { defineConfig } from 'vitest/config'
import vue from '@vitejs/plugin-vue'
import AutoImport from 'unplugin-auto-import/vite'
import { fileURLToPath, URL } from 'node:url'

export default defineConfig({
  // Mirror vite.config.ts: source files use auto-imported `ref`, `computed`,
  // `defineStore`, etc. — vitest must apply the same transform or specs fail
  // to resolve those symbols.
  plugins: [
    vue(),
    AutoImport({
      imports: ['vue', 'vue-router', 'pinia'],
      dts: 'src/auto-imports.d.ts',
      vueTemplate: true,
      eslintrc: { enabled: false },
    }),
  ],
  resolve: {
    alias: {
      '@': fileURLToPath(new URL('./src', import.meta.url)),
    },
  },
  test: {
    environment: 'happy-dom',
    include: ['tests/unit/**/*.spec.ts', 'src/**/*.spec.ts'],
    coverage: {
      provider: 'v8',
      // lcov paths relative to the repo root, not this app: frontend-beheer-2024
      // has the same src/store/auth.ts and src/store/snackbar.ts, and Sonar
      // (scanning from the root) pinned both apps' records on one of the two.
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
      // `composables` was missing here even though it's where most of the
      // real, tested logic lives (useAkAssets.ts, useAkTree.ts) -- the old
      // include left the app's single best-tested file entirely out of the
      // report, which made the reported total look worse than reality, not
      // better. UI-layer directories (components/views/router/plugins/types)
      // stay out on purpose, same as frontend-beheer-2024's own convention --
      // see sonar-project.properties' matching sonar.coverage.exclusions.
      include: [
        'src/services/**/*.ts',
        'src/store/**/*.ts',
        'src/composables/**/*.ts',
        'src/utils/**/*.ts',
      ],
      exclude: ['node_modules/', 'tests/e2e/', '**/*.spec.ts'],
      all: true,
      // No thresholds pinned yet -- add real thresholds once coverage of the
      // logic layer above is deliberately tracked over time.
    },
  },
})
