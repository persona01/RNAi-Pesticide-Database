import { describe, expect, it } from 'vitest'

import { getAIReaderDisplayModel } from '../aiReaderResultAdapter.js'


describe('AI Reader result adapter', () => {
  it('uses only the explicit display contract and preserves curation metadata', () => {
    const result = {
      schema_version: 'ai-reader-result',
      classification: {
        is_irrelevant: false,
        primary_category: 'sigs',
        reasoning: 'final exposure is external RNA',
      },
      display_columns: ['Target Gene'],
      display_records: [{
        projection_id: 'projection-1',
        entry_id: 'entry-1',
        evidence_variant_id: 'evidence-1',
        validation_status: 'needs_review',
        review_flags: ['owner_ambiguous'],
        record: { 'Target Gene': 'GeneA' },
      }],
      normalized_records: [{ 'Target Gene': 'LegacyGene' }],
      records: [{ target_gene: 'RawGene' }],
    }

    expect(getAIReaderDisplayModel(result)).toEqual({
      columns: ['Target Gene'],
      rows: [{
        projection_id: 'projection-1',
        entry_id: 'entry-1',
        evidence_variant_id: 'evidence-1',
        validation_status: 'needs_review',
        review_flags: ['owner_ambiguous'],
        'Target Gene': 'GeneA',
      }],
      classification: {
        isIrrelevant: false,
        primaryCategory: 'sigs',
        reasoning: 'final exposure is external RNA',
      },
    })
  })

  it('rejects legacy result shapes instead of silently falling back', () => {
    expect(() => getAIReaderDisplayModel({ normalized_records: [{ gene: 'legacy' }] }))
      .toThrow(/unsupported ai reader result schema/i)
  })

  it('rejects the V2 result contract', () => {
    expect(() => getAIReaderDisplayModel({
      schema_version: 'ai-reader-result-v2',
      display_columns: [],
      display_records: [],
    })).toThrow(/unsupported ai reader result schema/i)
  })
})
