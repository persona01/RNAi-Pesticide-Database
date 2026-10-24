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
let mockWorkspace = { ...mockFixture.workspace, id: 'mock-workspace', title: '接口模拟工作台', reports: [] }
const mockReports = new Map()
const apiCalls = []
let uploadedTaskCancelled = false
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
  if (path === '/AI_article_search/tasks/7001') return respond({ task_id: 7001, status: uploadedTaskCancelled ? 'cancelled' : 'queued' })
  if (path === '/ai/workspaces/mock-workspace/reports' && request.method === 'POST') {
    const reportId = `mock-report-${mockReports.size + 1}`
    const snapshot = { ...payload, materials: structuredClone(mockWorkspace.state.materials.filter((m) => payload.material_ids.includes(m.id))), requests: structuredClone(mockWorkspace.state.requests.filter((r) => payload.request_ids.includes(r.id))) }
    mockReports.set(reportId, { id: reportId, status: 'pending', input_snapshot: snapshot })
    mockWorkspace.reports.unshift({ id: reportId, status: 'pending' })
    return respond({ report_id: reportId, status: 'pending' }, 201)
  }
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
  const clicked = await evaluate(`(() => { const element = [...document.querySelectorAll('button')].find(el => (el.querySelector('.block')?.innerText || el.innerText).trim() === ${JSON.stringify(text)} && el.getBoundingClientRect().width); if (!element) return false; element.click(); return true })()`)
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
  await call('Page.navigate', { url: `${base}/#/ai-workbench?fixture=1` })
  await until("Boolean(document.querySelector('.analysis-report'))")
  assert.equal(await evaluate("document.querySelectorAll('.analysis-report section').length"), 5)
  assert.equal(await evaluate("Boolean(document.querySelector('.chat-launcher'))"), false)
  const chips = await evaluate("document.querySelectorAll('.selection-tags .q-chip').length")
  await evaluate("document.querySelector('.analysis-report .evidence-list button').click()")
  await until("Boolean(document.querySelector('.evidence-drawer'))")
  assert.equal(await evaluate("document.querySelectorAll('.selection-tags .q-chip').length"), chips)
  await evaluate("document.querySelector('.analysis-report input[type=checkbox]').click()")
  await until("Boolean(document.querySelector('.evidence-network'))")
  await until("Boolean(document.querySelector('.evidence-network canvas'))")
  assert(await evaluate("document.querySelector('.analysis-report').innerText.includes('1 unverified hypothesis relationships hidden')"), 'Hypothesis edge must be hidden')
  await evaluate("[...document.querySelectorAll('.analysis-report button')].find(el => el.innerText.includes('→') && el.innerText.includes('合成剂量标签不同')).click()")
  await until("document.querySelectorAll('.evidence-drawer article').length === 2")
  assert(await evaluate("Boolean(document.querySelector('.report-object-selected'))"), 'Graph must highlight report text')
  assert.equal(await evaluate("document.querySelectorAll('.selection-tags .q-chip').length"), chips)
  await evaluate(`window.smokeChart = (() => { let component = document.querySelector('.evidence-network').__vueParentComponent; while(component) { if(component.exposed?.chart) return component.exposed.chart.value || component.exposed.chart; component=component.parent } })(); true`)
  assert(await evaluate('Boolean(window.smokeChart?.getModel)'), 'Use the VChart exposed chart API for layout inspection')
  await evaluate("document.querySelector('.evidence-network').scrollIntoView({block:'center'})")
  await delay(250)
  const layoutBefore = await evaluate(`(() => {const chart=window.smokeChart; const series=chart.getModel().getSeriesByIndex(0); const p=series.coordinateSystem.dataToPoint(series.getData().getItemLayout(0)); const bounds=chart.getDom().getBoundingClientRect(); return {x:bounds.left+p[0],y:bounds.top+p[1],position:[...series.getData().getItemLayout(0)]} })()`)
  await call('Input.dispatchMouseEvent', { type: 'mousePressed', x: layoutBefore.x, y: layoutBefore.y, button: 'left', clickCount: 1 })
  await call('Input.dispatchMouseEvent', { type: 'mouseMoved', x: layoutBefore.x + 50, y: layoutBefore.y + 20, button: 'left', buttons: 1 })
  await call('Input.dispatchMouseEvent', { type: 'mouseReleased', x: layoutBefore.x + 50, y: layoutBefore.y + 20, button: 'left', clickCount: 1 })
  await delay(300)
  const layoutAfter = await evaluate('window.smokeChart.getModel().getSeriesByIndex(0).getData().getItemLayout(0)')
  assert.notDeepEqual(layoutAfter, layoutBefore.position, 'Dragging should change only the node layout')
  assert.equal(await evaluate("document.querySelectorAll('.selection-tags .q-chip').length"), chips)
  await clickText('Fix positions')
  assert(await evaluate("JSON.parse(localStorage.getItem('workbench:evidence-layout:v1:fixture-report')).fixed"))
  await screenshot('workbench-network.png')
  await clickText('Reset layout')
  await screenshot('workbench-desktop.png')

  await clickText('关闭证据详情')
  await evaluate("[...document.querySelectorAll('.material-panel [role=checkbox]')].find(el=>el.getAttribute('aria-label')?.includes('合成演示 · 序列')).click()")
  await delay(200)
  assert.equal(await evaluate("document.querySelectorAll('.selection-tags .q-chip').length"), chips - 2, 'Deselecting sequence must also deselect its request')
  assert(await evaluate("document.body.innerText.includes('基于较早输入')"))
  await clickText('生成分析报告')
  await until("document.body.innerText.includes('确认本次分析输入')")
  await clickText('固定输入并开始')
  await until("document.querySelector('.analysis-report')?.innerText.includes('证据不足')")
  assert(await evaluate("document.body.innerText.includes('未调用模型或数据库检索')"))

  await call('Emulation.setDeviceMetricsOverride', { width: 390, height: 844, deviceScaleFactor: 1, mobile: true })
  await evaluate('window.scrollTo(0,0)')
  await delay(250)
  assert(await evaluate("document.querySelector('.material-column').getBoundingClientRect().width === 0"))
  await clickText('材料')
  assert(await evaluate("document.querySelector('.material-column.mobile-open').getBoundingClientRect().width > 0"))
  await screenshot('workbench-mobile.png')
  await clickText('收起材料')

  // The remaining checks intercept HTTP in this isolated browser, never contacting a backend.
  await call('Emulation.setDeviceMetricsOverride', { width: 1440, height: 1050, deviceScaleFactor: 1, mobile: false })
  await call('Fetch.enable', { patterns: [{ urlPattern: '*/api/*', requestStage: 'Request' }] })
  console.log('Checking mocked HTTP workspace and Reader lifecycle')
  await clickText('打开')
  await until("[...document.querySelectorAll('.q-item')].some(el => el.innerText.includes('接口模拟工作台'))")
  await evaluate("[...document.querySelectorAll('.q-item')].find(el => el.innerText.includes('接口模拟工作台')).click()")
  await until("document.querySelector('.workspace-title input')?.value === '接口模拟工作台'")
  await clickText('添加材料')
  await until("Boolean(document.querySelector('.q-dialog .q-select'))")
  await evaluate("document.querySelector('.q-dialog .q-select').click()")
  await until("[...document.querySelectorAll('.q-menu .q-item')].some(el=>el.innerText.includes('论文'))")
  await evaluate("[...document.querySelectorAll('.q-menu .q-item')].find(el=>el.innerText.includes('论文')).click()")
  await clickText('打开 PDF 上传与自动提取')
  await until("Boolean(document.querySelector('.q-dialog input[type=file]'))")
  await evaluate(`(() => { const input = document.querySelector('.q-dialog input[type=file]'); const transfer = new DataTransfer(); transfer.items.add(new File([${JSON.stringify('%PDF-1.4\n% mock upload')}], 'smoke-paper.pdf', {type:'application/pdf'})); input.files=transfer.files; input.dispatchEvent(new Event('change',{bubbles:true})); })()`)
  await until("document.querySelector('.material-panel')?.innerText.includes('smoke-paper.pdf') && document.querySelector('.save-status')?.innerText.includes('已保存')")
  console.log('Upload reference saved')
  assert(mockWorkspace.state.materials.some((m) => m.source.submission_id === 7001), 'Uploaded task reference must be persisted immediately')
  await until("document.querySelector('.material-panel')?.innerText.includes('取消提取')")
  await clickText('取消提取')
  await until("document.querySelector('.material-panel')?.innerText.includes('已取消')")
  console.log('Explicit cancellation confirmed')
  assert.equal(apiCalls.filter((r) => r.path.endsWith('/cancel')).length, 1)
  const selectionBeforeReload = structuredClone(mockWorkspace.state.selection)
  await reload()
  await until("document.querySelector('.material-panel')?.innerText.includes('smoke-paper.pdf')")
  assert.deepEqual(mockWorkspace.state.selection, selectionBeforeReload)
  await evaluate("[...document.querySelectorAll('.material-panel [role=checkbox]')].find(el=>el.getAttribute('aria-label')?.includes('smoke-paper.pdf')).click()")
  await clickText('生成分析报告')
  await until("document.body.innerText.includes('确认本次分析输入')")
  await clickText('固定输入并开始')
  await until("document.querySelector('.analysis-report')?.innerText.includes('mock-report-1')")
  console.log('Persisted report read after SSE')
  assert(!mockReports.get('mock-report-1').input_snapshot.material_ids.some((id) => mockWorkspace.state.materials.find((m) => m.id === id)?.source.submission_id === 7001))
  assert(apiCalls.some((r) => r.path === '/ai/chat/stream' && r.owner === mockOwner))
  await reload()
  await until("Boolean(document.querySelector('.history-select input')) || document.querySelector('.history-select')?.innerText.includes('已完成')")
  await evaluate("[...document.querySelectorAll('[role=tab]')].find(el=>el.innerText.includes('分析报告')).click()")
  await until("document.querySelector('.analysis-report')?.innerText.includes('mock-report-1')")
  await evaluate("localStorage.setItem('AI_article_search-session-id','different-mock-owner')")
  await reload()
  await until("document.body.innerText.includes('当前会话无权访问')")
  assert.equal(await evaluate("Boolean(document.querySelector('.analysis-report'))"), false)
  await call('Page.navigate', { url: `${base}/?contract-check=1#/ai-workbench?fixture=contract` })
  await until("document.querySelector('.analysis-report')?.innerText.includes('fixture-report-c')")
  assert(await evaluate("document.querySelector('.analysis-report').innerText.includes('演示的相对转录本下降记录')"), 'C positive basis must be rendered from its evidence index')
  await evaluate("document.querySelector('.analysis-report input[type=checkbox]').click()")
  await until("Boolean(document.querySelector('.evidence-network canvas'))")
  await screenshot('workbench-contract.png')
  assert.equal(exceptions.length, 0, JSON.stringify(exceptions))
  console.log(JSON.stringify({ status: 'passed', checks: ['five report sections', 'hidden ChatWidget', 'report-graph-evidence highlight', 'independent input selection', 'hypothesis hidden', 'drag and per-report fixed-layout persistence', 'immutable new snapshot', 'insufficient-evidence demo', 'mobile material drawer', 'mock HTTP upload-reference persistence', 'one explicit cancellation', 'mock HTTP save/reload', 'mock SSE completion then report GET', 'mock session 404'], screenshots: output, browserProfile: profile, actualBackendCalls: 0 }))
} catch (error) {
  console.error(JSON.stringify({ error: error.message, apiCalls, exceptions }))
  await screenshot('workbench-failure.png').catch(() => {})
  throw error
} finally {
  await call('Browser.close').catch(() => {})
  socket.close()
  child.kill()
}
