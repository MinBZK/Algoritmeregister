// Plugins
import vue from '@vitejs/plugin-vue'
import vuetify, { transformAssetUrls } from 'vite-plugin-vuetify'
import AutoImport from 'unplugin-auto-import/vite'

// Utilities
import { defineConfig } from 'vite'
import { fileURLToPath, URL } from 'node:url'

// https://vitejs.dev/config/
export default defineConfig({
  base: '/selfserviceformulier',
  plugins: [
    vue({
      template: { transformAssetUrls },
    }),
    // https://github.com/vuetifyjs/vuetify-loader/tree/next/packages/vite-plugin
    vuetify({
      autoImport: true,
    }),
    // Mirrors Nuxt's behaviour for the public app: `ref`, `computed`, `watch`,
    // `onMounted`, `nextTick`, etc. are injected at build time so .vue and
    // .ts files don't need `import { ... } from 'vue'`. Type-only `Ref`,
    // `ComputedRef`, etc. are also auto-imported. Pinia helpers are included
    // because every store reaches for `defineStore`. The generated
    // src/auto-imports.d.ts is committed so vue-tsc + IDE pick up the globals
    // without requiring a build first.
    AutoImport({
      imports: ['vue', 'vue-router', 'pinia'],
      dts: 'src/auto-imports.d.ts',
      vueTemplate: true,
      eslintrc: { enabled: false },
    }),
  ],
  css: {
    preprocessorOptions: {
      scss: {
        api: 'modern',
        // https://stackoverflow.com/a/71071183
        // https://stackoverflow.com/a/71540999
        additionalData: `
          @use "@/assets/styles/colors" as *;
        `,
      },
    },
  },
  define: { 'process.env': {} },
  resolve: {
    alias: [
      {
        find: '@',
        replacement: fileURLToPath(new URL('./src', import.meta.url)),
      },
      {
        find: 'public',
        replacement: fileURLToPath(new URL('./public', import.meta.url)),
      },
      {
        find: 'assets',
        replacement: fileURLToPath(new URL('./src/assets', import.meta.url)),
      },
    ],
    extensions: ['.js', '.json', '.jsx', '.mjs', '.ts', '.tsx', '.vue'],
  },
  server: {
    port: 8080,
  },
})
