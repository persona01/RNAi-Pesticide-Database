// Configuration for your app
// https://v2.quasar.dev/quasar-cli-vite/quasar-config-file
import { defineConfig } from '#q-app/wrappers'
import { fileURLToPath } from 'node:url'

export default defineConfig((ctx) => {
  return {
    boot: ['i18n', 'axios', 'echarts'],

    css: ['app.scss'],

    extras: ['material-icons', 'mdi-v6'],

    build: {
      target: {
        browser: ['es2022', 'firefox115', 'chrome115', 'safari14'],
        node: 'node20',
      },

      chunkSizeWarningLimit: 500,
      viteVuePluginOptions: {
        template: {
          compilerOptions: {
            whitespace: 'condense',
          },
        },
      },
      vueRouterMode: 'hash', // available values: 'hash', 'history'

      vitePlugins: [
        [
          '@intlify/unplugin-vue-i18n/vite',
          {
            ssr: ctx.modeName === 'ssr',
            include: [fileURLToPath(new URL('./src/i18n', import.meta.url))],
          },
        ],
        [
          'vite-plugin-checker',
          {
            eslint: {
              lintCommand: 'eslint -c ./eslint.config.js "./src*/**/*.{js,mjs,cjs,vue}"',
              useFlatConfig: true,
            },
          },
          { server: false },
        ],
      ],
    },

    devServer: {
      open: false,
      port: 8100,
      allowedHosts: ['vscode.lumoxuan.cn'],
      proxy: {
        '/api': {
          target: 'http://127.0.0.1:5000',
          changeOrigin: true,
        },
      },
    },

    // Framework settings.
    framework: {
      config: {
        brand: {
          primary: '#2e7d32',
          secondary: '#26A69A',
          accent: '#9C27B0',
          dark: '#1D1D1D',
          positive: '#21BA45',
          negative: '#C10015',
          info: '#31CCEC',
          warning: '#F2C037',
        },
      },
      plugins: [
        'Notify', // For user notifications.
        'Dialog', // For modal dialogs.
        'Loading', // For loading state overlays.
        'LocalStorage', // Persist lightweight client state.
        'SessionStorage', // Persist session-scoped client state.
      ],
    },
    // End framework settings.

    animations: [],

    ssr: {
      prodPort: 3000,
      middlewares: ['render'],
      pwa: false,
    },

    pwa: {
      workboxMode: 'GenerateSW',
    },

    capacitor: {
      hideSplashscreen: true,
    },

    electron: {
      preloadScripts: ['electron-preload'],
      inspectPort: 5858,
      bundler: 'packager',
      packager: {},
      builder: {
        appId: 'database',
      },
    },

    bex: {
      extraScripts: [],
    },
  }
})
