import withNuxt from './.nuxt/eslint.config.mjs'
import prettierRecommended from 'eslint-plugin-prettier/recommended'

export default withNuxt(
  prettierRecommended,
  {
    files: ['**/*.{ts,tsx,vue,js,mjs,cjs}'],
    rules: {
      'dot-notation': 'off',
      'vue/no-v-html': 'off',
      camelcase: 'off',
      '@typescript-eslint/no-explicit-any': 'off',
    },
  },
  {
    ignores: [
      '.nuxt/**',
      '.output/**',
      'dist/**',
      'coverage/**',
      'node_modules/**',
      'public/**',
      '**/*.scss',
      '**/*.json',
      '**/*.svg',
      '**/*.woff',
      '**/*.woff2',
      'types/api.ts',
    ],
  }
)
