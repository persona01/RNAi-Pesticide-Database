import { beforeEach, describe, expect, it, vi } from 'vitest'

const sendMessage = vi.fn()
const cancel = vi.fn()

vi.mock('../useAiChatStream.js', () => ({
  useAiChatStream: () => ({
    isStreaming: { value: false },
    progress: { value: { status: '', detail: '' } },
    sendMessage,
    cancel,
  }),
}))

const {
  cancelWorkbenchReport,
  isWorkbenchReportRunning,
  startWorkbenchReport,
} = await import('../workbenchReportRunner.js')

describe('Workbench report runner', () => {
  beforeEach(() => {
    sendMessage.mockReset().mockResolvedValue({ role: 'assistant', content: 'ok' })
    cancel.mockReset()
  })

  it('requires a workspace and a report', () => {
    expect(() => startWorkbenchReport({ workspaceId: '', reportId: 'r1', messages: [] })).toThrow(/workspace and report/)
    expect(() => startWorkbenchReport({ workspaceId: 'w1', reportId: '', messages: [] })).toThrow(/workspace and report/)
  })

  it('runs one report per workspace and releases the lock afterwards', async () => {
    const promise = startWorkbenchReport({ workspaceId: 'w1', reportId: 'r1', messages: [{ role: 'user', content: 'go' }] })
    expect(isWorkbenchReportRunning('w1')).toBe(true)
    expect(sendMessage).toHaveBeenCalledExactlyOnceWith([{ role: 'user', content: 'go' }], {
      workbenchContext: { workspace_id: 'w1', report_id: 'r1' },
    })
    await promise
    expect(isWorkbenchReportRunning('w1')).toBe(false)
  })

  it('reuses the in-flight run instead of starting a duplicate', async () => {
    const first = startWorkbenchReport({ workspaceId: 'w1', reportId: 'r1', messages: [] })
    const second = startWorkbenchReport({ workspaceId: 'w1', reportId: 'r2', messages: [] })
    expect(second).toBe(first)
    await first
    expect(sendMessage).toHaveBeenCalledTimes(1)
  })

  it('cancels only a running report', async () => {
    expect(cancelWorkbenchReport('w1')).toBe(false)
    const promise = startWorkbenchReport({ workspaceId: 'w1', reportId: 'r1', messages: [] })
    expect(cancelWorkbenchReport('w1')).toBe(true)
    expect(cancel).toHaveBeenCalledTimes(1)
    await promise
  })
})
