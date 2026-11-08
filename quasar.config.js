// Configuration for your app
// https://v2.quasar.dev/quasar-cli-vite/quasar-config-file
import { defineConfig } from '#q-app/wrappers'
import { fileURLToPath } from 'node:url'
import { existsSync, readdirSync, rmSync } from 'node:fs'

// Safety net for the built bundle: the database must never be shipped as static
// files. Facet options are served by /api/<table>/facets, and the only static
// data file the app reads is the timeline JSON.
const removePublicDataPlugin = {
  name: 'rnai-remove-public-data',
  apply: 'build',
  closeBundle() {
    for (const dir of ['./dist/spa/data', './dist/pwa/data']) {
      const target = fileURLToPath(new URL(dir, import.meta.url))
      if (!existsSync(target)) {
        continue
      }
      for (const entry of readdirSync(target, { withFileTypes: true })) {
        if (!entry.isFile()) {
          continue
        }
        const name = entry.name.toLowerCase()
        const allowed = name === 'rnai_pesticide_timeline.json'
        if (!allowed && /\.(csv|xlsx|json)$/i.test(entry.name)) {
          rmSync(fileURLToPath(new URL(`${dir}/${entry.name}`, import.meta.url)), { force: true })
        }
      }
    }
  },
}

export default defineConfig((ctx) => {
  return {
    boot: ['i18n'],

    css: ['app.scss'],

    extras: ['material-icons'],

    build: {
      target: {
        browser: ['es2022', 'firefox115', 'chrome115', 'safari14'],
        node: 'node20',
      },

      chunkSizeWarningLimit: 500,
      rollupOptions: {
        output: {
          manualChunks(id) {
            if (!id.includes('node_modules')) {
              return undefined
            }

            if (id.includes('element-plus')) {
              return 'vendor-element-plus'
            }

            if (id.includes('echarts')) {
              return 'vendor-echarts'
            }

            if (id.includes('pdfjs-dist')) {
              return 'vendor-pdfjs'
            }

            if (id.includes('xlsx')) {
              return 'vendor-xlsx'
            }

            if (id.includes('vue-easy-lightbox')) {
              return 'vendor-lightbox'
            }

            if (id.includes('@element-plus/icons-vue')) {
              return 'vendor-element-plus-icons'
            }

            return undefined
          },
        },
      },
      viteVuePluginOptions: {
        template: {
          compilerOptions: {
            whitespace: 'condense',
          },
        },
      },
      vueRouterMode: 'hash', // available values: 'hash', 'history'

      vitePlugins: [
        removePublicDataPlugin,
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
      // 这些目录不参与前端构建，但会被 chokidar 监听。编辑器在里面写临时文件时
      // watch 会抛 EPERM 让 dev server 整个退出，所以排除掉。
      watch: {
        ignored: [
          '**/docs/**',
          '**/backend/**',
          '**/tests/**',
          '**/output/**',
          '**/*.tmpdir',
          '**/.*.tmp*',
        ],
      },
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
