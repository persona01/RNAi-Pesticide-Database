import { describe, expect, it } from 'vitest'
import { EXPERIMENT_ENDPOINTS, createExperimentSource } from './materialImport.js'

const base = () => ({
  target_gene: '',
  target_pest: '',
  rna_type: '',
  delivery: '',
  sequence: '',
  efficacy: { endpoint: '', value: '', unit: '%' },
})

describe('createExperimentSource', () => {
  it('keeps only the filled fields and titles the record by gene and pest', () => {
    const record = createExperimentSource({
      ...base(),
      target_gene: ' Snf7 ',
      target_pest: 'Spodoptera exigua',
    })
    expect(record).toEqual({
      kind: 'experiment',
      title: 'Snf7 · Spodoptera exigua',
      source: { target_gene: 'Snf7', target_pest: 'Spodoptera exigua' },
    })
  })

  it('falls back to a neutral title and rejects an empty form', () => {
    expect(() => createExperimentSource(base())).toThrow('Fill in at least one field.')
  })

  it('titles a single-field record neutrally but keeps the source', () => {
    const record = createExperimentSource({ ...base(), delivery: 'feeding' })
    expect(record.title).toBe('My experiment')
    expect(record.source).toEqual({ delivery: 'feeding' })
  })

  it('accepts ambiguous nucleotide letters and whitespace in the sequence', () => {
    const record = createExperimentSource({ ...base(), sequence: 'acg u\nRYSW' })
    expect(record.source.sequence).toBe('acg u\nRYSW')
  })

  it('rejects a sequence with invalid characters or a FASTA header', () => {
    expect(() => createExperimentSource({ ...base(), sequence: 'ACGTX' })).toThrow(
      'only A, C, G, T, U, R, Y, S, W, K, M, B, D, H, V and N',
    )
    expect(() => createExperimentSource({ ...base(), sequence: '>rec\nACGT' })).toThrow(
      'Enter one sequence record',
    )
    expect(() => createExperimentSource({ ...base(), sequence: '   ' })).toThrow(
      'Fill in at least one field.',
    )
  })

  it('requires a complete efficacy triple when any part is filled', () => {
    expect(() =>
      createExperimentSource({ ...base(), efficacy: { endpoint: 'Mortality', value: '', unit: '%' } }),
    ).toThrow('Enter the efficacy value.')
    expect(() =>
      createExperimentSource({ ...base(), efficacy: { endpoint: '', value: '80', unit: '%' } }),
    ).toThrow('Choose the efficacy endpoint.')
    expect(() =>
      createExperimentSource({ ...base(), efficacy: { endpoint: 'Unknown', value: '80', unit: '%' } }),
    ).toThrow('Choose the efficacy endpoint.')
  })

  it('validates the efficacy value and percentage range', () => {
    expect(() =>
      createExperimentSource({ ...base(), efficacy: { endpoint: 'Mortality', value: '-1', unit: '%' } }),
    ).toThrow('non-negative number')
    expect(() =>
      createExperimentSource({ ...base(), efficacy: { endpoint: 'Mortality', value: '120', unit: '%' } }),
    ).toThrow('A percentage cannot exceed 100.')
    const record = createExperimentSource({
      ...base(),
      efficacy: { endpoint: 'Mortality', value: '82.5', unit: '%' },
    })
    expect(record.source.efficacy).toEqual({ endpoint: 'Mortality', value: 82.5, unit: '%' })
  })

  it('offers the three measurable endpoints and rejects the removed ones', () => {
    expect(EXPERIMENT_ENDPOINTS.map((item) => item.value))
      .toEqual(['Mortality', 'Survival rate', 'Knockdown efficiency'])
    expect(() =>
      createExperimentSource({
        ...base(),
        efficacy: { endpoint: 'Control efficacy', value: '82.5', unit: '%' },
      }),
    ).toThrow('Choose the efficacy endpoint.')
  })

  it('defaults the unit to percent and rejects an unknown RNA type', () => {
    expect(
      createExperimentSource({ ...base(), efficacy: { endpoint: 'Mortality', value: 90, unit: '' } }).source
        .efficacy.unit,
    ).toBe('%')
    expect(() => createExperimentSource({ ...base(), rna_type: 'mRNA' })).toThrow(
      'Choose siRNA, dsRNA or unclassified',
    )
  })
})
