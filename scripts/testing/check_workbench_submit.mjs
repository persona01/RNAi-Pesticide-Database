// Standalone, dependency-free browser smoke check for A's synthetic UI only.
// Usage: node scripts/testing/check_workbench_frontend.mjs [http://localhost:8100] [output-directory]
import { spawn } from 'node:child_process'
import { existsSync, mkdtempSync, readFileSync, mkdirSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join, resolve } from 'node:path'
import assert from 'node:assert/strict'
import { createWorkbenchFixture } from '../../src/components/AIWorkbench/fixtures.js'

const base = process.argv[2] || 'http://localhost:8100'
const output = resolve(process.argv[3] || mkdtempSync(join(tmpdir(), 'workbench-smoke-output-')))
mkdirSync(output, { recursive: true })
const browser = process.env.WORKBENCH_BROWSER || [
  'C:/Program Files/Google/Chrome/Application/chrome.exe',
  'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe',
].find(existsSync)
assert(browser, 'Set WORKBENCH_BROWSER to a Chrome/Edge executable.')
const profile = mkdtempSync(join(tmpdir(), 'workbench-smoke-browser-'))
const child = spawn(browser, ['--headless=new', '--disable-gpu', '--no-first-run', '--no-default-browser-check', '--remote-debugging-port=0', `--user-data-dir=${profile}`, 'about:blank'], { windowsHide: true, stdio: 'ignore' })
const delay = (ms) => new Promise((r) => setTimeout(r, ms))
const deadline = Date.now() + 30000
const portFile = join(profile, 'DevToolsActivePort')
while (!existsSync(portFile) && Date.now() < deadline) await delay(100)
assert(existsSync(portFile), 'Browser did not expose its debugging port.')
const port = readFileSync(portFile, 'utf8').split('\n')[0]
const target = await fetch(`http://127.0.0.1:${port}/json/new?about:blank`, { method: 'PUT' }).then((r) => r.json())
const socket = new WebSocket(target.webSocketDebuggerUrl)
await new Promise((r, reject) => { socket.onopen = r; socket.onerror = reject })
let sequence = 0
const requests = new Map()
const exceptions = []
const mockFixture = createWorkbenchFixture()
let mockOwner = ''
let mockWorkspace = { ...mockFixture.workspace, id: 'mock-workspace', title: '接口模拟工作台', reports: [], state: { schema_version: 'ai-workspace/1', materials: [], requests: [], selection: { material_ids: [], request_ids: [] } } }
const mockReports = new Map()
const apiCalls = []
let uploadedTaskCancelled = false
let readerReady = false
async function mockRequest(params) {
  const { requestId, request } = params
  if (!new URL(request.url).pathname.startsWith('/api/')) return call('Fetch.continueRequest', { requestId })
  const path = new URL(request.url).pathname.replace(/^\/api/, '')
  const owner = Object.entries(request.headers).find(([key]) => key.toLowerCase() === 'x-ai-article-search-session')?.[1]
  apiCalls.push({ path, method: request.method, owner })
  const respond = (body, responseCode = 200, type = 'application/json') => call('Fetch.fulfillRequest', {
    requestId, responseCode, responseHeaders: [{ name: 'Content-Type', value: type }],
    body: Buffer.from(type === 'application/json' ? JSON.stringify(body) : body).toString('base64'),
  })
  if (!owner) return respond({ error: 'Reader identity required' }, 400)
  if (!mockOwner) mockOwner = owner
  if (owner !== mockOwner) return respond({ error: 'Not found for this session' }, 404)
  const payload = request.postData?.startsWith('{') ? JSON.parse(request.postData) : {}
  if (path === '/ai/workspaces' && request.method === 'GET') return respond({ items: [mockWorkspace] })
  if (path === '/ai/workspaces/mock-workspace') {
    if (request.method === 'PUT') {
      if (payload.expected_revision !== mockWorkspace.revision) return respond({ error: 'Revision conflict' }, 409)
      mockWorkspace = { ...mockWorkspace, ...payload, revision: mockWorkspace.revision + 1 }
    }
    return respond(mockWorkspace)
  }
  if (path === '/AI_article_search/extract') return respond({ task_id: 7001, status: 'queued' }, 202)
  if (path === '/AI_article_search/tasks/7001/cancel') { uploadedTaskCancelled = true; return respond({ task_id: 7001, status: 'cancelled' }) }
  if (path === '/AI_article_search/tasks/7001') return respond({ task_id: 7001, status: uploadedTaskCancelled ? 'cancelled' : readerReady ? 'done' : 'queued', data: readerReady ? {} : undefined })
  if (path === '/ai/workspaces/mock-workspace/reports' && request.method === 'POST') return respond({ error: 'Test stops before model analysis.' }, 503)
  if (path === '/ai/chat/stream') {
    assert.deepEqual(Object.keys(payload.workbench_context).sort(), ['report_id', 'workspace_id'])
    const reportId = payload.workbench_context.report_id
    const result = mockReports.get(reportId)
    assert(result, 'Stream must reference an existing input snapshot')
    result.status = 'completed'
    result.report = { ...structuredClone(mockFixture.artifact.report), report_id: reportId }
    mockWorkspace.reports.find((r) => r.id === reportId).status = 'completed'
    return respond(`data: ${JSON.stringify({ contract_version: '2.0', request_id: 'mock-request', sequence: 0, event: 'complete', payload: {
      contract_version: '2.0', request_id: 'mock-request', kind: 'answer', content: 'Saved mock report', markdown: 'Saved mock report',
      metadata: { artifact_kind: 'analysis_report', workspace_id: 'mock-workspace', report_id: reportId, report_schema_version: 'rna-analysis-report/1' },
    } })}\n\n`, 200, 'text/event-stream')
  }
  if (path.startsWith('/ai/workspaces/mock-workspace/reports/')) return respond(mockReports.get(path.split('/').pop()) || {}, 200)
  return respond({ error: `Unmocked API ${path}` }, 404)
}
socket.onmessage = ({ data }) => {
  const event = JSON.parse(data)
  if (event.id) {
    const pending = requests.get(event.id)
    if (pending) { requests.delete(event.id); event.error ? pending.reject(event.error) : pending.resolve(event.result) }
  }
  if (event.method === 'Runtime.exceptionThrown') exceptions.push(event.params.exceptionDetails.exception?.description || event.params.exceptionDetails.text)
  if (event.method === 'Fetch.requestPaused') void mockRequest(event.params).catch((error) => exceptions.push(String(error)))
  if (event.method === 'Page.javascriptDialogOpening') void call('Page.handleJavaScriptDialog', { accept: true })
}
function call(method, params = {}) {
  const id = ++sequence
  return new Promise((resolve, reject) => {
    const timer = setTimeout(() => { requests.delete(id); reject(new Error(`Browser command timed out: ${method}`)) }, 15000)
    requests.set(id, { resolve: (value) => { clearTimeout(timer); resolve(value) }, reject: (error) => { clearTimeout(timer); reject(error) } })
    socket.send(JSON.stringify({ id, method, params }))
  })
}
async function evaluate(expression) {
  const result = await call('Runtime.evaluate', { expression, awaitPromise: true, returnByValue: true })
  if (result.exceptionDetails) throw new Error(result.exceptionDetails.exception?.description || result.exceptionDetails.text)
  return result.result.value
}
async function until(expression, timeout = 45000) {
  const end = Date.now() + timeout
  while (Date.now() < end) { if (await evaluate(expression)) return; await delay(150) }
  throw new Error(`Timed out waiting for ${expression}; ${JSON.stringify(exceptions)}`)
}
async function reload() {
  const previous = await evaluate('performance.timeOrigin')
  await call('Page.reload')
  await until(`performance.timeOrigin !== ${previous}`)
}
async function clickText(text) {
  const clicked = await evaluate(`(() => { const element = [...document.querySelectorAll('button')].find(el => (el.querySelector('.block')?.innerText || el.innerText).trim().toLowerCase() === ${JSON.stringify(text.toLowerCase())} && el.getBoundingClientRect().width); if (!element) return false; element.click(); return true })()`)
  assert(clicked, `Button not found: ${text}`)
  await delay(180)
}
async function screenshot(name) {
  const result = await call('Page.captureScreenshot', { format: 'png', captureBeyondViewport: false })
  writeFileSync(join(output, name), Buffer.from(result.data, 'base64'))
}

try {
  await call('Runtime.enable')
  await call('Page.enable')
  await call('Emulation.setDeviceMetricsOverride', { width: 1440, height: 1050, deviceScaleFactor: 1, mobile: false })
  await call('Fetch.enable', { patterns: [{ urlPattern: '*/api/*', requestStage: 'Request' }] })
  await call('Page.navigate', { url: `${base}/#/ai-workbench?workspace=mock-workspace` })
  await until("Boolean(document.querySelector('.material-panel'))")
  await clickText('Add material')
  await until("Boolean(document.querySelector('.q-dialog input[type=file]'))")
  const doc = await call('DOM.getDocument')
  const input = await call('DOM.querySelector', { nodeId: doc.root.nodeId, selector: '.q-dialog input[type=file]' })
  await call('DOM.setFileInputFiles', { nodeId: input.nodeId, files: [resolve('data/fixtures/ai_reader/9.pdf')] })
  await delay(800)
  assert.equal(apiCalls.filter(c => c.path === '/AI_article_search/extract').length, 0, 'Selecting a PDF must not upload')
  assert(await evaluate("document.querySelector('.q-dialog').innerText.includes('9.pdf')"))
  await evaluate("(() => { const text = document.querySelector('.q-dialog textarea'); text.value = 'Summarize pesticide performance.'; text.dispatchEvent(new Event('input', { bubbles: true })); })()")
  await clickText('SUBMIT')
  await until("!document.querySelector('.q-dialog')")
  assert.equal(apiCalls.filter(c => c.path === '/AI_article_search/extract').length, 1)
  assert.equal(mockWorkspace.state.materials.length, 2)
  assert.equal(mockWorkspace.state.materials.find(m => m.kind === 'text').source.raw_text, 'Summarize pesticide performance.')
  await delay(2300)
  assert.equal(apiCalls.filter(c => c.path.endsWith('/reports') && c.method === 'POST').length, 0, 'Report must wait for extraction')
  readerReady = true
  for (let i = 0; i < 60 && !apiCalls.some(c => c.path.endsWith('/reports') && c.method === 'POST'); i++) await delay(150)
  assert.equal(apiCalls.filter(c => c.path.endsWith('/reports') && c.method === 'POST').length, 1, 'Extraction completion must start report once')
  assert.equal(exceptions.length, 0, JSON.stringify(exceptions))
  await screenshot('submit-materials.png')
  writeFileSync(join(output, 'submit-materials-result.json'), JSON.stringify({ passed: true, uploadRequestsBeforeSubmit: 0, uploadRequestsAfterSubmit: 1, savedMaterialKinds: mockWorkspace.state.materials.map(m => m.kind), reportRequestsBeforeExtraction: 0, reportRequestsAfterExtraction: 1 }, null, 2))
  console.log('PASS: PDF selection stays local; Submit saves PDF + text once; report waits for extraction.')
} finally {
  socket.close()
  child.kill()
}
