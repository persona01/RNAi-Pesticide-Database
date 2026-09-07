import { describe, expect, it } from 'vitest'
import { validateAssistantResponse, validateSseEnvelope } from '../assistantV2.js'

const answer = {
  contract_version: '2.0',
  request_id: 'req-1',
  kind: 'answer',
  content: 'Answer',
  markdown: 'Answer',
}

describe('assistant v2 validators', () => {
  it('accepts a valid response and envelope', () => {
    expect(validateAssistantResponse(answer)).toBe(answer)
    expect(validateSseEnvelope({
      contract_version: '2.0',
      request_id: 'req-1',
      sequence: 0,
      event: 'complete',
      payload: answer,
    }).event).toBe('complete')
  })

  it('rejects wrong versions, unknown fields, and missing fields', () => {
    expect(() => validateAssistantResponse({ ...answer, contract_version: '1.0' })).toThrow()
    expect(() => validateAssistantResponse({ ...answer, legacy_mode: 'answer' })).toThrow()
    const missingRequest = { ...answer }
    delete missingRequest.request_id
    expect(() => validateAssistantResponse(missingRequest)).toThrow()
  })

  it('rejects removed correction responses and complete envelopes', () => {
    const correction = {
      contract_version: '2.0',
      request_id: 'req-2',
      kind: 'correction',
      message: 'Use a corrected question.',
      corrected_questions: [],
      retryable: true,
    }

    expect(() => validateAssistantResponse(correction)).toThrow()
    expect(() => validateSseEnvelope({
      contract_version: '2.0',
      request_id: 'req-2',
      sequence: 0,
      event: 'complete',
      payload: correction,
    })).toThrow()
  })
})
