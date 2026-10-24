import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { useAiChatStream } from '../useAiChatStream.js'

const frame = (event, payload) => `data: ${JSON.stringify({ contract_version: '2.0', request_id: 'req-1', sequence: 0, event, payload })}\n\n`
const answer = { contract_version: '2.0', request_id: 'req-1', kind: 'answer', content: 'Report saved', markdown: 'Report saved' }
const response = (text) => new Response(new ReadableStream({ start(controller) { controller.enqueue(new TextEncoder().encode(text)); controller.close() } }))

beforeEach(() => {
  vi.stubGlobal('window', { localStorage: { getItem: () => 'reader-owner' } })
  vi.stubGlobal('fetch', vi.fn())
})
afterEach(() => vi.unstubAllGlobals())

describe('optional workbench SSE context', () => {
  it('keeps ordinary chat payload and headers unchanged', async () => {
    fetch.mockResolvedValue(response(frame('complete', answer)))
    const chat = useAiChatStream()
    const messages = [{ role: 'user', content: 'Hi' }]
    const result = await chat.sendMessage(messages, { sessionId: 'chat-session' })
    expect(result.error).toBeFalsy()
    const request = fetch.mock.calls[0][1]
    expect(JSON.parse(request.body)).toEqual({ messages, session_id: 'chat-session' })
    expect(request.headers).toEqual({ 'Content-Type': 'application/json' })
  })

  it('sends Reader authorization and only report/workspace references, preserving terminal metadata', async () => {
    const metadata = { artifact_kind: 'analysis_report', workspace_id: 'w1', report_id: 'r1' }
    fetch.mockResolvedValue(response(frame('complete', { ...answer, metadata })))
    const result = await useAiChatStream().sendMessage([], { workbenchContext: { workspace_id: 'w1', report_id: 'r1', submission_ids: [999] } })
    const request = fetch.mock.calls[0][1]
    expect(request.headers['X-AI-Article-Search-Session']).toBe('reader-owner')
    expect(JSON.parse(request.body).workbench_context).toEqual({ workspace_id: 'w1', report_id: 'r1' })
    expect(result.metadata).toEqual(metadata)
  })

  it('sends a completed-report follow-up reference separately from report generation', async () => {
    fetch.mockResolvedValue(response(frame('complete', answer)))
    const reference = { workspace_id: 'w1', report_id: 'r1', evidence_unit_ids: ['unit-1'] }
    const messages = [{ role: 'user', content: 'Compare the reported results' }]
    await useAiChatStream().sendMessage(messages, { sessionId: 'followup', reportFollowup: reference })
    const request = fetch.mock.calls[0][1]
    expect(request.headers['X-AI-Article-Search-Session']).toBe('reader-owner')
    expect(JSON.parse(request.body)).toEqual({ messages, session_id: 'followup', report_followup: reference })
  })

  it('sends a viewed-paper reference without copying paper text from the browser', async () => {
    fetch.mockResolvedValue(response(frame('complete', answer)))
    const paperFollowup = { workspace_id: 'w1', material_id: 'paper-1' }
    const messages = [{ role: 'user', content: 'Explain the observed effect' }]
    await useAiChatStream().sendMessage(messages, { paperFollowup })
    const request = fetch.mock.calls[0][1]
    expect(request.headers['X-AI-Article-Search-Session']).toBe('reader-owner')
    expect(JSON.parse(request.body)).toEqual({ messages, paper_followup: paperFollowup })
  })

  it('sends a selected sequence record reference with Reader authorization', async () => {
    fetch.mockResolvedValue(response(frame('complete', answer)))
    const sequenceContext = { workspace_id: 'w1', records: [{ material_id: 'm1', record_id: '2', content_hash: 'v1' }] }
    const messages = [{ role: 'user', content: 'Analyze this sequence' }]
    await useAiChatStream().sendMessage(messages, { sessionId: 'sequence-chat', sequenceContext })
    const request = fetch.mock.calls[0][1]
    expect(request.headers['X-AI-Article-Search-Session']).toBe('reader-owner')
    expect(JSON.parse(request.body)).toEqual({ messages, session_id: 'sequence-chat', sequence_context: sequenceContext })
  })

  it('marks a truncated connection as failure instead of fabricating a report completion', async () => {
    fetch.mockResolvedValue(response(frame('status', { status: 'Working', detail: 'Reading materials' })))
    const result = await useAiChatStream().sendMessage([], { workbenchContext: { workspace_id: 'w1', report_id: 'r1' } })
    expect(result.error).toBe(true)
    expect(result.metadata).toBeUndefined()
    expect(result.content).toContain('without complete or failed')
  })

  it('cancellation aborts the active transport and does not return completed metadata', async () => {
    fetch.mockImplementation((_url, options) => new Promise((_resolve, reject) => options.signal.addEventListener('abort', () => reject(options.signal.reason))))
    const chat = useAiChatStream()
    const pending = chat.sendMessage([])
    chat.cancel()
    const result = await pending
    expect(result.error).toBe(true)
    expect(chat.isStreaming.value).toBe(false)
    expect(result.metadata).toBeUndefined()
  })
})
