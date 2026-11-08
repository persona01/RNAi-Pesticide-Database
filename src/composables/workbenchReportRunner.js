import { computed, reactive } from 'vue'
import { workbenchApi } from '../api/workbench.js'

// A report is a server-side job. The browser only polls its status, so closing
// the tab, refreshing or losing the network never kills a run and never blocks
// navigation to another page.
const POLL_INTERVAL_MS = 2000
const MAX_CONSECUTIVE_FAILURES = 5
const TERMINAL = new Set(['completed', 'failed', 'cancelled', 'interrupted'])

const runs = new Map()
const state = reactive({ workspaceId: '', reportId: '', status: '', detail: '', active: false })

export const reportStream = {
  isStreaming: computed(() => state.active),
  progress: computed(() => ({ status: state.status, detail: state.detail })),
}

function publish(workspaceId, reportId, status, detail = '') {
  state.workspaceId = workspaceId
  state.reportId = reportId
  state.status = status
  state.detail = detail
  state.active = !TERMINAL.has(status) && status !== 'unknown'
}

// A queued report has no stage; show how long it has been waiting instead of
// an empty line, so "queued" never looks like progress.
function queueDetail(report) {
  const requested = report?.run_requested_at ? Date.parse(report.run_requested_at) : NaN
  if (!Number.isFinite(requested)) return 'Waiting for an analysis worker'
  const waited = Math.max(0, Math.round((Date.now() - requested) / 1000))
  const elapsed = waited >= 60 ? `${Math.floor(waited / 60)}m ${waited % 60}s` : `${waited}s`
  return `Waiting for an analysis worker · ${elapsed}`
}

function finish(run, workspaceId, result) {
  run.stopped = true
  if (run.timer) clearTimeout(run.timer)
  run.timer = null
  if (runs.get(workspaceId) === run) runs.delete(workspaceId)
  if (state.workspaceId === workspaceId) state.active = false
  run.resolve(result)
}

async function poll(run, workspaceId) {
  if (run.stopped) return
  try {
    const report = await workbenchApi.getReport(workspaceId, run.reportId)
    run.failures = 0
    const status = String(report?.status || '')
    const detail = String(report?.stage_detail || report?.stage || (status === 'pending' ? queueDetail(report) : ''))
    publish(workspaceId, run.reportId, status, detail)
    if (TERMINAL.has(status)) {
      finish(run, workspaceId, { reportId: run.reportId, status, report })
      return
    }
  } catch (error) {
    run.failures += 1
    publish(workspaceId, run.reportId, 'disconnected',
      'Connection lost. The report keeps running in the background; reopen this workbench to see it.')
    if (run.failures >= MAX_CONSECUTIVE_FAILURES) {
      finish(run, workspaceId, { reportId: run.reportId, status: 'unknown', error })
      return
    }
  }
  if (!run.stopped) run.timer = setTimeout(() => poll(run, workspaceId), POLL_INTERVAL_MS)
}

export function isWorkbenchReportRunning(workspaceId) {
  return Boolean(workspaceId) && runs.has(workspaceId)
}

export function startWorkbenchReport({ workspaceId, reportId }) {
  if (!workspaceId || !reportId) throw new Error('A workspace and report are required.')
  const active = runs.get(workspaceId)
  if (active) return active.promise

  let resolveRun
  const promise = new Promise((resolve) => { resolveRun = resolve })
  const run = { reportId, promise, timer: null, failures: 0, stopped: false, resolve: resolveRun }
  runs.set(workspaceId, run)
  publish(workspaceId, reportId, 'queued', 'Queued for the analysis worker')

  workbenchApi.runReport(workspaceId, reportId)
    .then((payload) => {
      if (run.stopped) return
      try {
        publish(workspaceId, reportId, String(payload?.status || 'pending'), String(payload?.stage_detail || ''))
      } catch (error) {
        finish(run, workspaceId, { reportId, status: 'error', error })
        return
      }
      void poll(run, workspaceId)
    })
    .catch((error) => {
      finish(run, workspaceId, { reportId, status: 'error', error })
    })

  return promise
}

export function cancelWorkbenchReport(workspaceId) {
  const run = runs.get(workspaceId)
  if (!run) return false
  run.stopped = true
  if (run.timer) clearTimeout(run.timer)
  run.timer = null
  runs.delete(workspaceId)
  if (state.workspaceId === workspaceId) state.active = false
  run.resolve({ reportId: run.reportId, status: 'cancelling' })
  workbenchApi.cancelReport(workspaceId, run.reportId).catch(() => {})
  return true
}
