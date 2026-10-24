import { useAiChatStream } from './useAiChatStream.js'

// A report run must outlive the page that started it. Route changes tear down
// component scopes and the page used to cancel its stream on leave, which killed
// the connection and left the report "interrupted". The stream therefore belongs
// to this module, not to a component.
const reportStream = useAiChatStream()
const runs = new Map()

export { reportStream }

export function isWorkbenchReportRunning(workspaceId) {
  return Boolean(workspaceId) && runs.has(workspaceId)
}

export function startWorkbenchReport({ workspaceId, reportId, messages }) {
  if (!workspaceId || !reportId) throw new Error('A workspace and report are required.')
  const active = runs.get(workspaceId)
  if (active) return active.promise
  const promise = reportStream
    .sendMessage(messages, { workbenchContext: { workspace_id: workspaceId, report_id: reportId } })
    .finally(() => {
      if (runs.get(workspaceId)?.promise === promise) runs.delete(workspaceId)
    })
  runs.set(workspaceId, { reportId, promise })
  return promise
}

export function cancelWorkbenchReport(workspaceId) {
  if (!workspaceId || !runs.has(workspaceId)) return false
  reportStream.cancel()
  return true
}
