import { describe, expect, it } from 'vitest'
import { buildAssistantMessage } from '../assistantResponseAdapter.js'

describe('buildAssistantMessage v2', () => {
  it('maps data_result into the existing SQL UI part', () => {
    const message = buildAssistantMessage({
      contract_version: '2.0',
      request_id: 'req-1',
      kind: 'data_result',
      content: 'Found one row.',
      markdown: 'Found one row.',
      tool: 'data.query_records',
      subplan_id: 'p1',
      columns: ['Target Gene'],
      rows: [{ 'Target Gene': 'ace1' }],
      row_count: 1,
      warnings: [],
      sql: 'SELECT "Target Gene" FROM others',
    })
    expect(message.parts.at(-1).type).toBe('sql')
    expect(message.parts.at(-1).data.row_count).toBe(1)
  })

  it('maps clarification and error without legacy mode fields', () => {
    const clarification = buildAssistantMessage({
      kind: 'clarification',
      message: 'Choose one.',
      options: [{ label: 'Data', value: 'data' }],
    })
    expect(clarification.clarificationOptions).toEqual([{ label: 'Data', value: 'data' }])

    const error = buildAssistantMessage({
      kind: 'error',
      code: 'FAILED',
      message: 'Failed.',
      retryable: false,
    })
    expect(error.error).toBe(true)
    expect(error.errorCode).toBe('FAILED')
  })
})
