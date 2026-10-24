// Maps a Reader polling task to the short "reading in progress" copy shown in
// the material list and the extraction tab. The worker already reports a fine
// grained stage (e.g. "extracting 5/12") and a percentage, so no server change
// is needed to tell the user that a paper is still being read.
const ACTIVE_STATUSES = new Set(['queued', 'pending', 'checking', 'running', 'processing', 'extracting', 'retrying'])
const TERMINAL_COPY = {
  done: ['Extraction complete', 'positive'],
  completed: ['Extraction complete', 'positive'],
  reviewed: ['Extraction complete', 'positive'],
  failed: ['Extraction failed', 'negative'],
  error: ['Extraction failed', 'negative'],
  cancelled: ['Extraction cancelled', 'muted'],
  canceled: ['Extraction cancelled', 'muted'],
}

const humanize = (value) =>
  String(value || '')
    .replace(/[_-]+/g, ' ')
    .replace(/\s+/g, ' ')
    .trim()
    .replace(/^./, (letter) => letter.toUpperCase())

const percentOf = (value) => {
  if (value === null || value === undefined || value === '') return null
  const number = typeof value === 'number' ? value : Number(value)
  if (!Number.isFinite(number)) return null
  return Math.max(0, Math.min(100, Math.round(number)))
}

function describeStage(stage, percent) {
  const parsing = /^parsing\s+(\d+)\s*\/\s*(\d+)/i.exec(stage)
  if (parsing) {
    return { label: 'Reading PDF', detail: `page ${parsing[1]} of ${parsing[2]}`, percent, active: true, terminal: false, tone: 'info' }
  }
  const extracting = /^extract(?:ing|ed)\s+(\d+)\s*\/\s*(\d+)/i.exec(stage)
  if (extracting) {
    return {
      label: 'Extracting records',
      detail: `window ${extracting[1]} of ${extracting[2]}`,
      percent,
      active: true,
      terminal: false,
      tone: 'info',
    }
  }
  if (/^finaliz/i.test(stage)) {
    return { label: 'Finalizing extraction', detail: '', percent, active: true, terminal: false, tone: 'info' }
  }
  return null
}

export function isActiveStatus(status) {
  return ACTIVE_STATUSES.has(String(status || '').toLowerCase())
}

export function describeTask(task) {
  if (!task) return null
  const status = String(task.status || '').toLowerCase()
  const stage = String(task.stage || '').trim()
  const percent = percentOf(task.progress)

  const terminal = TERMINAL_COPY[status]
  if (terminal) {
    return {
      label: terminal[0],
      detail: '',
      percent: terminal[1] === 'positive' ? 100 : percent,
      active: false,
      terminal: true,
      tone: terminal[1],
    }
  }

  const stageView = describeStage(stage, percent)
  if (stageView) return stageView

  if (isActiveStatus(status) && (!stage || ['queued', 'pending', 'processing', 'running', 'retrying', 'checking'].includes(stage.toLowerCase()))) {
    return { label: 'Waiting for worker', detail: '', percent, active: true, terminal: false, tone: 'info' }
  }

  return {
    label: humanize(stage || status) || 'Reading task',
    detail: '',
    percent,
    active: true,
    terminal: false,
    tone: 'info',
  }
}

export function formatElapsed(milliseconds) {
  const seconds = Math.max(0, Math.floor(Number(milliseconds) / 1000) || 0)
  if (seconds < 60) return `${seconds}s`
  const minutes = Math.floor(seconds / 60)
  const rest = seconds % 60
  return `${minutes}m ${rest}s`
}
