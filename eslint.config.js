import js from '@eslint/js'
import globals from 'globals'
import pluginVue from 'eslint-plugin-vue'
import pluginQuasar from '@quasar/app-vite/eslint'
import prettierSkipFormatting from '@vue/eslint-config-prettier/skip-formatting'

// Use the real parsers for Vue and TypeScript files.
import vueEslintParser from 'vue-eslint-parser'
import tsParser from '@typescript-eslint/parser'

export default [
  // Top-level parser setup for Vue files and TS/JSX support.
  {
    ignores: [],
    languageOptions: {
      parser: vueEslintParser,
      parserOptions: {
        parser: tsParser,
        ecmaVersion: 'latest',
        sourceType: 'module',
        ecmaFeatures: {
          jsx: true,
        },
      },
    },
  },

  // Quasar recommended config.
  ...pluginQuasar.configs.recommended(),
  // Base JavaScript rules.
  js.configs.recommended,

  // Vue flat essential
  ...pluginVue.configs['flat/essential'],

  {
    languageOptions: {
      ecmaVersion: 'latest',
      sourceType: 'module',
      globals: {
        ...globals.browser,
        ...globals.node,
        process: 'readonly',
        ga: 'readonly',
        cordova: 'readonly',
        Capacitor: 'readonly',
        chrome: 'readonly',
        browser: 'readonly',
      },
    },
    rules: {
      'prefer-promise-reject-errors': 'off',
      'no-debugger': process.env.NODE_ENV === 'production' ? 'error' : 'off',
      'vue/multi-word-component-names': 'off', // Allow single-word Vue component names.
      'no-unused-vars': 'error', // Let ESLint catch unused script state.
      'no-undef': 'error', // Keep undefined identifiers visible.
      'vue/no-unused-vars': 'off', // Avoid duplicate reports for template locals.
    },
  },

  {
    files: ['src-pwa/custom-service-worker.js'],
    languageOptions: {
      globals: {
        ...globals.serviceworker,
      },
    },
  },

  // Skip Prettier formatting rules here.
  prettierSkipFormatting,
]
