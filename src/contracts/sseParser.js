import { validateSseEnvelope } from './assistantV2.js'

export class AssistantSseParser {
  constructor() {
    this.buffer = ''
    this.expectedSequence = 0
    this.requestId = ''
    this.terminalSeen = false
  }

  push(text) {
    if (this.terminalSeen && text) {
      throw new Error('SSE data received after terminal event')
    }
    this.buffer += text
    const frames = this.buffer.split(/\r?\n\r?\n/)
    this.buffer = frames.pop() || ''
    return frames.filter(Boolean).map((frame) => this.#parseFrame(frame))
  }

  finish() {
    const events = []
    const trailing = this.buffer.trim()
    this.buffer = ''
    if (trailing) events.push(this.#parseFrame(trailing))
    if (!this.terminalSeen) {
      throw new Error('SSE stream ended without complete or failed event')
    }
    return events
  }

  #parseFrame(frame) {
    if (this.terminalSeen) throw new Error('SSE data received after terminal event')
    const dataLines = frame
      .split(/\r?\n/)
      .filter((line) => line.startsWith('data:'))
      .map((line) => line.slice(5).trimStart())
    if (!dataLines.length) throw new Error('SSE frame is missing data')

    let event
    try {
      event = JSON.parse(dataLines.join('\n'))
    } catch (error) {
      throw new Error(`Invalid SSE JSON: ${error.message}`)
    }
    validateSseEnvelope(event)

    if (event.sequence !== this.expectedSequence) {
      throw new Error(`Invalid SSE sequence: expected ${this.expectedSequence}, received ${event.sequence}`)
    }
    this.expectedSequence += 1

    if (!this.requestId) this.requestId = event.request_id
    if (event.request_id !== this.requestId) {
      throw new Error('SSE request_id changed during the stream')
    }
    if (event.event === 'complete' || event.event === 'failed') {
      if (this.terminalSeen) throw new Error('SSE stream emitted multiple terminal events')
      this.terminalSeen = true
    }
    return event
  }
}
