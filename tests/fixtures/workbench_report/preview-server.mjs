import { createServer } from 'vite'
import vue from '@vitejs/plugin-vue'
import { fileURLToPath } from 'node:url'

const root = fileURLToPath(new URL('../../../', import.meta.url))
const server = await createServer({
  root,
  configFile: false,
  plugins: [vue()],
  server: { host: '127.0.0.1', port: 5187, strictPort: true },
})
await server.listen()
console.log('C fixture: http://127.0.0.1:5187/tests/fixtures/workbench_report/preview.html')
