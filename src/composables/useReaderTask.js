import { reactive, onScopeDispose } from 'vue'
import { readerApi, workbenchError } from '../api/workbench.js'

const terminal = new Set(['done', 'completed', 'reviewed', 'failed', 'cancelled'])
const legacySlowRequestWarning = 'AI_article_search extraction is congested. Please try again later.'
const slowRequestWarning = 'A paper extraction request has exceeded 90 seconds. The task is still running.'

// Polling is a view concern; stopping it never cancels the server's Reader job.
export function createReaderTaskTracker({ api = readerApi, onUpdate = () => {}, interval = 2000 } = {}) {
  const tasks = reactive({})
  const timers = new Map()
  const generations = new Map()

  function stop(materialId) {
    clearTimeout(timers.get(materialId))
    timers.delete(materialId)
    generations.set(materialId, (generations.get(materialId) || 0) + 1)
    if (tasks[materialId]) tasks[materialId].polling = false
  }

  async function poll(materialId, generation) {
    const item = tasks[materialId]
    if (!item || generations.get(materialId) !== generation) return
    try {
      const task = await api.get(item.submissionId)
      if (generations.get(materialId) !== generation) return
      Object.assign(item, {
        status: task.status, stage: task.stage || '', progress: task.progress,
        warning: task.warning_message === legacySlowRequestWarning ? slowRequestWarning : task.warning_message || '',
        error: task.error_message || '', failures: 0,
        result: ['done', 'completed', 'reviewed'].includes(task.status) ? task.data : item.result,
        completedSubmissionId: ['done', 'completed', 'reviewed'].includes(task.status) ? item.submissionId : item.completedSubmissionId,
      })
      item.polling = !terminal.has(task.status)
      onUpdate(materialId, item)
    } catch (error) {
      if (generations.get(materialId) !== generation) return
      item.failures += 1
      item.error = workbenchError(error)
      item.polling = ![401, 403, 404].includes(error?.response?.status) && item.failures < 5
      // A lost status connection does not imply failure/cancellation of the job.
      item.warning = 'Extraction status is temporarily unavailable. The task may still be running; refresh its status.'
      onUpdate(materialId, item)
    }
    if (item.polling && generations.get(materialId) === generation) {
      timers.set(materialId, setTimeout(() => poll(materialId, generation), Math.min(interval * 2 ** item.failures, 15000)))
    }
  }

  function track(materialId, submissionId) {
    if (!Number.isSafeInteger(Number(submissionId)) || Number(submissionId) <= 0) throw new Error('The paper does not have a valid submission ID.')
    stop(materialId)
    tasks[materialId] = {
      submissionId: Number(submissionId), status: 'checking', result: null,
      completedSubmissionId: null, error: '', warning: '', polling: true, failures: 0,
    }
    return poll(materialId, generations.get(materialId))
  }

  async function cancel(materialId) {
    const item = tasks[materialId]
    if (!item || terminal.has(item.status)) return
    stop(materialId)
    try {
      await api.cancel(item.submissionId)
      // Re-read: completion may have won the cancellation race.
      item.polling = true
      await poll(materialId, generations.get(materialId))
    } catch (error) {
      item.error = workbenchError(error)
      onUpdate(materialId, item)
      throw error
    }
  }

  function stopAll() { Object.keys(tasks).forEach(stop) }
  return { tasks, track, cancel, stop, stopAll }
}

export function useReaderTask(options) {
  const tracker = createReaderTaskTracker(options)
  onScopeDispose(tracker.stopAll)
  return tracker
}
