import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { createReaderTaskTracker } from '../useReaderTask.js'

beforeEach(() => vi.useFakeTimers())
afterEach(() => vi.useRealTimers())

describe('Reader material lifecycle', () => {
  it('describes a slow model request without claiming that the queue is congested', async () => {
    const api = { get: vi.fn().mockResolvedValue({
      status: 'processing',
      warning_message: 'AI_article_search extraction is congested. Please try again later.',
    }) }
    const reader = createReaderTaskTracker({ api })
    await reader.track('paper', 123)
    expect(reader.tasks.paper.warning).toBe('A paper extraction request has exceeded 90 seconds. The task is still running.')
    reader.stopAll()
  })

  it('keeps submission and completedSubmissionId after a single queued-to-done poll', async () => {
    const api = { get: vi.fn().mockResolvedValueOnce({ status: 'queued' }).mockResolvedValueOnce({ status: 'done', data: { schema_version: 'ai-reader-result' } }), cancel: vi.fn() }
    const reader = createReaderTaskTracker({ api })
    await reader.track('paper', 123)
    await vi.advanceTimersByTimeAsync(2000)
    expect(reader.tasks.paper.submissionId).toBe(123)
    expect(reader.tasks.paper.completedSubmissionId).toBe(123)
    expect(reader.tasks.paper.polling).toBe(false)
    expect(api.cancel).not.toHaveBeenCalled()
    reader.stopAll()
  })

  it('disposal invalidates an in-flight response and never cancels the task', async () => {
    let finish
    const api = { get: vi.fn(() => new Promise((resolve) => { finish = resolve })), cancel: vi.fn() }
    const reader = createReaderTaskTracker({ api })
    const pending = reader.track('paper', 123)
    reader.stopAll()
    finish({ status: 'processing' })
    await pending
    await vi.advanceTimersByTimeAsync(20000)
    expect(api.get).toHaveBeenCalledTimes(1)
    expect(api.cancel).not.toHaveBeenCalled()
    expect(reader.tasks.paper.polling).toBe(false)
  })

  it('only explicit cancel calls the API and verifies terminal status', async () => {
    const api = { get: vi.fn().mockResolvedValueOnce({ status: 'processing' }).mockResolvedValueOnce({ status: 'cancelled' }), cancel: vi.fn().mockResolvedValue({ status: 'processing' }) }
    const reader = createReaderTaskTracker({ api })
    await reader.track('paper', 123)
    await reader.cancel('paper')
    expect(api.cancel).toHaveBeenCalledExactlyOnceWith(123)
    expect(reader.tasks.paper.status).toBe('cancelled')
    expect(reader.tasks.paper.polling).toBe(false)
  })

  it('recognizes reviewed as complete and stops retrying unauthorized requests', async () => {
    const api = { get: vi.fn().mockResolvedValueOnce({ status: 'reviewed', data: {} }).mockRejectedValueOnce({ response: { status: 404 } }) }
    const reader = createReaderTaskTracker({ api })
    await reader.track('reviewed', 123)
    await reader.track('private', 456)
    await vi.advanceTimersByTimeAsync(20000)
    expect(reader.tasks.reviewed.completedSubmissionId).toBe(123)
    expect(reader.tasks.private.polling).toBe(false)
    expect(reader.tasks.private.status).toBe('checking')
    expect(api.get).toHaveBeenCalledTimes(2)
  })
})
