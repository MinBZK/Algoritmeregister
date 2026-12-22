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
      // lcov paths relative to the repo root, not this app: frontend-cms has
      // the same src/store/auth.ts and src/store/snackbar.ts, and Sonar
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
      include: [
        'src/services/**/*.ts',
        'src/store/**/*.ts',
        'src/utils/**/*.ts',
      ],
      exclude: ['node_modules/', 'tests/e2e/', '**/*.spec.ts'],
      all: true,
      thresholds: {
        // Locked at the current baseline. Ratchet upward only.
        lines: 83,
        statements: 83,
        functions: 84,
        branches: 80,
      },
    },
  },
})
