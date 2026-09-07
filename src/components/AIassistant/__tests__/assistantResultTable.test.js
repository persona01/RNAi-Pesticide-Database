import { describe, expect, it } from 'vitest'
import {
  buildInitialColumnWidths,
  normalizeAssistantTableRows,
  resizeColumnPair,
} from '../assistantResultTable.js'

describe('assistantResultTable helpers', () => {
  it('initializes equal widths and preserves row keys', () => {
    const widths = buildInitialColumnWidths(['id', 'gene', 'phenotype'])
    expect(Object.keys(widths)).toEqual(['id', 'gene', 'phenotype'])
    expect(widths.id).toBeCloseTo(widths.gene, 5)
    expect(widths.gene).toBeCloseTo(widths.phenotype, 5)

    const rows = normalizeAssistantTableRows([{ id: 'R1' }, { id: 'R2' }])
    expect(rows).toEqual([
      expect.objectContaining({ __assistantRowKey: 'row-0', id: 'R1' }),
      expect.objectContaining({ __assistantRowKey: 'row-1', id: 'R2' }),
    ])
  })

  it('rebalances adjacent columns while keeping total width stable', () => {
    const next = resizeColumnPair(
      { id: 40, gene: 30, phenotype: 30 },
      'id',
      'gene',
      10,
      12,
    )

    expect(next.id + next.gene).toBeCloseTo(70, 5)
    expect(next.phenotype).toBe(30)
    expect(next.id).toBeGreaterThan(40)
    expect(next.gene).toBeLessThan(30)
  })
})
