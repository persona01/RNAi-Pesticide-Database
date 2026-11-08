import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

const runReport = vi.fn()
const cancelReport = vi.fn()
const getReport = vi.fn()

vi.mock('../../api/workbench.js', () => ({
  workbenchApi: { runReport, cancelReport, getReport },
}))

const {
  cancelWorkbenchReport,
  isWorkbenchReportRunning,
  startWorkbenchReport,
} = await import('../workbenchReportRunner.js')

describe('Workbench report runner', () => {
  beforeEach(() => {
    vi.useFakeTimers()
    runReport.mockReset().mockResolvedValue({ report_id: 'r1', status: 'pending', stage: 'starting' })
    cancelReport.mockReset().mockResolvedValue({ status: 'cancelling' })
    getReport.mockReset()
  })

  afterEach(() => {
    vi.useRealTimers()
  })

  it('requires a workspace and a report', () => {
    expect(() => startWorkbenchReport({ workspaceId: '', reportId: 'r1' })).toThrow(/workspace and report/)
    expect(() => startWorkbenchReport({ workspaceId: 'w1', reportId: '' })).toThrow(/workspace and report/)
  })

  it('queues the report once and resolves after the saved status is terminal', async () => {
    getReport
      .mockResolvedValueOnce({ status: 'running', stage: 'drafting' })
      .mockResolvedValueOnce({ status: 'completed', stage: 'completed' })
    const promise = startWorkbenchReport({ workspaceId: 'w1', reportId: 'r1' })
    expect(isWorkbenchReportRunning('w1')).toBe(true)
    await vi.advanceTimersByTimeAsync(0)
    expect(runReport).toHaveBeenCalledExactlyOnceWith('w1', 'r1')
    await vi.advanceTimersByTimeAsync(2000)
    await vi.advanceTimersByTimeAsync(2000)
    const result = await promise
    expect(result.status).toBe('completed')
    expect(isWorkbenchReportRunning('w1')).toBe(false)
    expect(getReport).toHaveBeenCalledTimes(2)
  })

  it('reuses the in-flight run instead of queueing a duplicate', async () => {
    getReport.mockResolvedValue({ status: 'running' })
    const first = startWorkbenchReport({ workspaceId: 'w1', reportId: 'r1' })
    const second = startWorkbenchReport({ workspaceId: 'w1', reportId: 'r2' })
    expect(second).toBe(first)
    await vi.advanceTimersByTimeAsync(0)
    expect(runReport).toHaveBeenCalledTimes(1)
    cancelWorkbenchReport('w1')
    await first
  })

  it('cancels a running report on the server', async () => {
    getReport.mockResolvedValue({ status: 'running' })
    expect(cancelWorkbenchReport('w1')).toBe(false)
    const promise = startWorkbenchReport({ workspaceId: 'w1', reportId: 'r1' })
    await vi.advanceTimersByTimeAsync(0)
    expect(cancelWorkbenchReport('w1')).toBe(true)
    expect(cancelReport).toHaveBeenCalledExactlyOnceWith('w1', 'r1')
    const result = await promise
    expect(result.status).toBe('cancelling')
    expect(isWorkbenchReportRunning('w1')).toBe(false)
  })

  it('stops polling after repeated read failures without cancelling the run', async () => {
    getReport.mockResolvedValue({ status: 'running' })
    const promise = startWorkbenchReport({ workspaceId: 'w1', reportId: 'r1' })
    await vi.advanceTimersByTimeAsync(0)
    getReport.mockRejectedValue(new Error('network down'))
    for (let attempt = 0; attempt < 6; attempt += 1) await vi.advanceTimersByTimeAsync(2000)
    const result = await promise
    expect(result.status).toBe('unknown')
    expect(cancelReport).not.toHaveBeenCalled()
    expect(isWorkbenchReportRunning('w1')).toBe(false)
  })
})
