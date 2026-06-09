import { describe, expect, it } from 'vitest'
import { AssistantSseParser } from '../sseParser.js'

const frame = (sequence, event, payload) =>
  `data: ${JSON.stringify({ contract_version: '2.0', request_id: 'req-1', sequence, event, payload })}\n\n`

const answer = {
  contract_version: '2.0',
  request_id: 'req-1',
  kind: 'answer',
  content: '中文',
  markdown: '中文',
}

describe('AssistantSseParser', () => {
  it('parses split frames and a final frame without a trailing newline', () => {
    const parser = new AssistantSseParser()
    const status = frame(0, 'status', { status: 'Working', detail: '中文' })
    expect(parser.push(status.slice(0, 17))).toEqual([])
    expect(parser.push(status.slice(17))).toHaveLength(1)
    parser.push(frame(1, 'complete', answer).trim())
    expect(parser.finish()[0].event).toBe('complete')
  })

  it('rejects duplicate sequence, missing terminal, and data after terminal', () => {
    const duplicate = new AssistantSseParser()
    duplicate.push(frame(0, 'status', { status: 'A', detail: '' }))
    expect(() => duplicate.push(frame(0, 'status', { status: 'B', detail: '' }))).toThrow(/sequence/)

    const missing = new AssistantSseParser()
    missing.push(frame(0, 'status', { status: 'A', detail: '' }))
    expect(() => missing.finish()).toThrow(/without complete or failed/)

    const terminal = new AssistantSseParser()
    terminal.push(frame(0, 'complete', answer))
    expect(() => terminal.push(frame(1, 'status', { status: 'late', detail: '' }))).toThrow(/after terminal/)
  })

  it('rejects malformed JSON', () => {
    const parser = new AssistantSseParser()
    expect(() => parser.push('data: {bad}\n\n')).toThrow(/Invalid SSE JSON/)
  })
})
