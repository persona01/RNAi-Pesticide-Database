import { describe, expect, it } from 'vitest'
import { createMemoryHistory, createRouter } from 'vue-router'
import { extractionRecordMatches, networkRecordLocation, normalizeWorkbenchTab } from '../recordNavigation.js'

const materials = [{ id: 'paper-1', kind: 'paper', source: { submission_id: 7 } }]
const context = { workspaceId: 'workbench-1', reportId: 'report-2', materials }
const paper = { kind: 'paper', label: 'Human-readable label, not a route', source_ref: {
  material_id: 'paper-1', submission_id: 7, object_id: 'variant:12',
} }
const router = createRouter({ history: createMemoryHistory(), routes: [
  { path: '/ai-workbench', name: 'ai-workbench', component: {} },
  ...['sigs', 'higs', 'migs', 'vigs', 'others'].map(table => ({ path: `/${table}/:key`, name: `${table}-detail`, component: {} })),
] })

describe('knowledge graph source navigation', () => {
  it('resolves real detail URLs for each database table, without using display labels', () => {
    for (const table of ['sigs', 'higs', 'migs', 'vigs', 'others']) {
      const location = networkRecordLocation({ kind: 'database', label: 'not-a-key', database_ref: { table, row_id: 42 } })
      expect(router.resolve(location).href).toBe(`/${table}/42`)
    }
  })
  it('rejects missing or malformed database identities instead of guessing a link', () => {
    for (const database_ref of [{ table: 'private', row_id: 1 }, { table: 'sigs', row_id: '../2' }, { table: 'sigs', row_id: 0 }, {}]) {
      expect(networkRecordLocation({ kind: 'database', database_ref })).toBeNull()
    }
  })
  it('retains workspace, report, paper and precise extraction identity in a shareable link', () => {
    const location = networkRecordLocation(paper, context)
    const roundtrip = router.resolve(router.resolve(location).href)
    expect(roundtrip.query).toEqual({ workspace: 'workbench-1', report: 'report-2', tab: 'extraction', material: 'paper-1', record: 'variant:12' })
  })
  it('falls back to a unique submission reference but never an ambiguous or removed paper', () => {
    const legacy = { ...paper, source_ref: { submission_id: 7, object_id: 'variant:12' } }
    expect(networkRecordLocation(legacy, context).query.material).toBe('paper-1')
    expect(networkRecordLocation(legacy, { ...context, materials: [...materials, { ...materials[0], id: 'paper-2' }] })).toBeNull()
    expect(networkRecordLocation(paper, { ...context, materials: [] })).toBeNull()
    expect(networkRecordLocation({ ...paper, source_ref: {} }, context)).toBeNull()
  })
  it('matches stable extraction identities rather than a similar display label', () => {
    expect(extractionRecordMatches({ evidence_variant_id: 'v12' }, 'v12')).toBe(true)
    expect(extractionRecordMatches({ projection_id: 'p12' }, 'p12')).toBe(true)
    expect(extractionRecordMatches({ entry_id: 'e12' }, 'e12')).toBe(true)
    expect(extractionRecordMatches({ display_label: 'v12' }, 'v12')).toBe(false)
    expect(extractionRecordMatches({}, '')).toBe(false)
  })
  it('maps legacy association URLs to the report without creating a third tab', () => {
    expect(normalizeWorkbenchTab('association')).toBe('report')
    expect(normalizeWorkbenchTab('report')).toBe('report')
    expect(normalizeWorkbenchTab('extraction')).toBe('extraction')
    expect(normalizeWorkbenchTab('unknown')).toBeNull()
  })
})
