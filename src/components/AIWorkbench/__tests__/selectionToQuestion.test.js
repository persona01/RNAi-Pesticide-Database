import { describe, expect, it } from 'vitest'
import {
  QUESTION_LIMIT, SELECTION_DUPLICATE_MESSAGE, SELECTION_EMPTY_MESSAGE, SELECTION_TOO_LONG_MESSAGE,
  attachSelection, pickSelection, questionWithSelection, selectionMessage, snippetPreview, usableSelection,
} from '../selectionToQuestion.js'

describe('workbench selection chips', () => {
  it('keeps a usable selection exactly as selected', () => {
    expect(usableSelection('acg tTG  CG')).toBe('acg tTG  CG')
    expect(usableSelection(' \n\t ')).toBe('')
    expect(usableSelection(undefined)).toBe('')
  })

  it('prefers the live selection and falls back to the buffered one', () => {
    expect(pickSelection('live text', 'buffered text')).toBe('live text')
    // A click can collapse the live selection; the buffered one still works.
    expect(pickSelection('', 'buffered text')).toBe('buffered text')
    expect(pickSelection('   ', 'buffered text')).toBe('buffered text')
    expect(pickSelection('', '')).toBe('')
  })

  it('attaches the selection once and keeps its characters unchanged', () => {
    const first = attachSelection('acg tTG  CG')
    expect(first.ok).toBe(true)
    expect(first.chunks).toEqual([{ text: 'acg tTG  CG' }])
    const second = attachSelection('ATG', first.chunks)
    expect(second.chunks.map((item) => item.text)).toEqual(['acg tTG  CG', 'ATG'])
  })

  it('refuses an empty selection, a duplicate and an overflow of the limit', () => {
    expect(attachSelection('   ', [])).toMatchObject({ ok: false, reason: 'empty' })
    expect(attachSelection('ATG', [{ text: 'ATG' }])).toMatchObject({ ok: false, reason: 'duplicate' })
    const near = [{ text: 'x'.repeat(QUESTION_LIMIT - 2) }]
    expect(attachSelection('abc', near)).toMatchObject({ ok: false, reason: 'too-long' })
    expect(attachSelection('ab', near).ok).toBe(true)
    expect(selectionMessage('empty')).toBe(SELECTION_EMPTY_MESSAGE)
    expect(selectionMessage('duplicate')).toBe(SELECTION_DUPLICATE_MESSAGE)
    expect(selectionMessage('too-long')).toBe(SELECTION_TOO_LONG_MESSAGE)
  })

  it('shows a shortened chip label without touching the payload', () => {
    expect(snippetPreview('acg tTG\n\nCG')).toBe('acg tTG CG')
    expect(snippetPreview('a'.repeat(100))).toHaveLength(81)
    expect(snippetPreview('short')).toBe('short')
  })

  it('sends the question body followed by every excerpt verbatim', () => {
    expect(questionWithSelection('Why?', [{ text: 'acg\nttg' }, { text: 'ATG' }]))
      .toBe('Why?\n\nacg\nttg\n\nATG')
    expect(questionWithSelection('', [{ text: 'acg' }])).toBe('acg')
    expect(questionWithSelection('Why?', [])).toBe('Why?')
    expect(questionWithSelection('  ', [])).toBe('')
  })
})
