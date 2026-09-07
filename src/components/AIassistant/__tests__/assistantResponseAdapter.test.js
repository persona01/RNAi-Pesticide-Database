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

  it('maps answer data_results into table parts and navigation focus', () => {
    const message = buildAssistantMessage({
      contract_version: '2.0',
      request_id: 'req-1',
      kind: 'answer',
      content: 'Found records.',
      markdown: 'Found records.',
      followup_questions: [],
      sources: [{ evidence_id: 'e1', type: 'database', executed_tables: ['sigs'] }],
      searchable_focus: [{ label: 'Target Pest - Spodoptera exigua', value: 'Spodoptera exigua', column: 'Target Pest' }],
      data_results: [{
        tool: 'rows_by_entity',
        subplan_id: 't1',
        columns: ['id', 'target_pest'],
        rows: [{ id: 'RNAI_SIGS_00055', target_pest: 'Spodoptera exigua' }],
        row_count: 15,
        warnings: [],
      }],
      metadata: { tables: ['sigs'] },
    })

    expect(message.parts.at(-1).type).toBe('sql')
    expect(message.parts.at(-1).data.rows).toHaveLength(1)
    expect(message.parts.at(-1).data.row_count).toBe(15)
    expect(message.aiNavigation).toEqual([{ table: 'sigs' }])
    expect(message.searchableFocus).toEqual([expect.objectContaining({
      column: 'Target Pest',
      value: 'Spodoptera exigua',
    })])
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

  it('does not expose removed correction fields on regular responses', () => {
    const answer = buildAssistantMessage({
      kind: 'answer',
      content: 'Supported answer.',
      markdown: 'Supported answer.',
      corrected_questions: [{ id: 'legacy', question: 'Legacy correction.' }],
      issues: [{ code: 'legacy_issue', message: 'Legacy issue.' }],
    })

    expect(answer).not.toHaveProperty('correctedQuestions')
    expect(answer).not.toHaveProperty('correctionIssues')
  })
})
