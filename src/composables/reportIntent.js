// The intent to generate a report survives route changes, reloads and closed tabs.
// It is deliberately tiny metadata: the workspace and (when known) the report id.
const STORAGE_KEY = 'ai-workbench-report-intent-v1'

function readAll() {
  try {
    const raw = window.localStorage.getItem(STORAGE_KEY)
    const parsed = raw ? JSON.parse(raw) : {}
    return parsed && typeof parsed === 'object' && !Array.isArray(parsed) ? parsed : {}
  } catch {
    return {}
  }
}

function writeAll(all) {
  try {
    window.localStorage.setItem(STORAGE_KEY, JSON.stringify(all))
  } catch {
    // Losing the intent only means the next visit will not resume automatically.
  }
}

export function reportIntentStorageKey() {
  return STORAGE_KEY
}

export function readReportIntent(workspaceId) {
  if (!workspaceId) return null
  const intent = readAll()[workspaceId]
  return intent && typeof intent === 'object' && !Array.isArray(intent) ? intent : null
}

export function writeReportIntent(workspaceId, patch = {}) {
  if (!workspaceId) return null
  const previous = readReportIntent(workspaceId) || {}
  const intent = { ...previous, ...patch, workspaceId, updatedAt: Date.now() }
  if (!previous.createdAt) intent.createdAt = intent.updatedAt
  writeAll({ ...readAll(), [workspaceId]: intent })
  return intent
}

export function clearReportIntent(workspaceId) {
  if (!workspaceId) return
  const all = readAll()
  if (!(workspaceId in all)) return
  delete all[workspaceId]
  writeAll(all)
}
