import { describe, expect, it } from 'vitest'
import { buildReportView, formatReportValue, getDatabaseCaseSource, getSupportedFindings, hasSelectedEvidence, narrativeFields, reportFieldLabel, summarizeInputSnapshot } from '../reportView.js'
import { createWorkbenchFixture } from '../fixtures.js'
import { createContractWorkbenchFixture } from '../contractFixture.js'
import { adaptEvidenceNetwork } from '../../DataAssociation/evidenceNetworkAdapter.js'

describe('workbench report display contract', () => {
  it('keeps authoritative source and computed relationships without requiring two source kinds', () => {
    const { artifact } = createContractWorkbenchFixture()
    const view = buildReportView(artifact)
    const graph = adaptEvidenceNetwork(view.view)
    expect(graph.warnings).toEqual([])
    expect(graph.edges.map((edge) => edge.claim_type)).toEqual(['reported_result', 'computed_relation'])
    expect(graph.entries.length).toBe(Object.keys(artifact.report.evidence_index).length)
    expect(view.report.positive_references[0].positive_evidence[0].positive_basis.status).toBe('literature_reported')
    const caseEntry = graph.entries.find((entry) => entry.source_kind === 'database')
    expect(getDatabaseCaseSource(caseEntry)).toEqual({ table: 'sigs', record_id: 'fixture-1' })
    expect(summarizeInputSnapshot(artifact.report.input_scope).materials).toHaveLength(2)
  })
  it('displays material-supported conclusions and findings in non-demo reports', () => {
    const { artifact } = createWorkbenchFixture()
    artifact.report.demo = false
    artifact.report.findings[0].evidence_unit_ids = ['demo-u-table']
    artifact.report.network.edges[0].evidence_unit_ids = ['demo-u-table']
    const result = buildReportView(artifact)
    expect(result.report.overview.conclusions).toHaveLength(1)
    expect(result.report.findings).toHaveLength(1)
    expect(result.view.network.edges).toHaveLength(1)
  })
  it('hides evidence whose source is unavailable and removes claims that depended on it', () => {
    const { artifact } = createWorkbenchFixture()
    const missingSource = artifact.report.evidence_index['demo-u-case']
    missingSource.source_ref = '无'
    missingSource.source = '无'
    missingSource.source_locators = ['无']
    missingSource.source_details = ['无']
    missingSource.content = { source_kind: 'database', source_locators: ['无'] }
    artifact.report.overview.conclusions[0].evidence_unit_ids = ['demo-u-text', 'demo-u-case']
    artifact.report.findings[0].evidence_unit_ids = ['demo-u-text', 'demo-u-case']
    const before = JSON.stringify(artifact)
    const result = buildReportView(artifact)
    expect(result.entries.some((entry) => entry.evidence_unit_id === 'demo-u-case')).toBe(false)
    expect(result.report.overview.conclusions).toEqual([])
    expect(result.report.findings).toEqual([])
    expect(result.report.implications).toEqual([])
    expect(result.view.network.edges).toEqual([])
    expect(JSON.stringify(artifact)).toBe(before)
  })
  it('adapts the GET artifact without mutating it and hides hypotheses by default', () => {
    const { artifact } = createWorkbenchFixture()
    const before = JSON.stringify(artifact)
    const result = buildReportView(artifact)
    expect(result.warnings).toEqual([])
    expect(result.view.workspace).toEqual({ current_anchor_refs: [] })
    expect(result.view.network.edges.map((edge) => edge.id)).toEqual(['demo-g-condition'])
    expect(buildReportView(artifact, { showHypotheses: true }).view.network.edges).toHaveLength(2)
    expect(JSON.stringify(artifact)).toBe(before)
  })

  it('removes invalid endpoints, duplicate identities and unsupported relationships with warnings', () => {
    const { artifact } = createWorkbenchFixture()
    const graph = artifact.report.network
    graph.nodes.push(null, graph.nodes[0])
    graph.edges.push({ ...graph.edges[0], id: 'dangling', target: 'missing' }, { ...graph.edges[0], id: 'unsupported', evidence_unit_ids: ['missing'] }, graph.edges[0])
    const result = buildReportView(artifact)
    expect(result.view.network.nodes).toHaveLength(3)
    expect(result.view.network.edges).toHaveLength(1)
    expect(result.warnings.length).toBeGreaterThan(0)
  })

  it('sanitizes nested report references, keeping valid references and the original text', () => {
    const { artifact } = createWorkbenchFixture()
    artifact.report.overview.conclusions[0].evidence_unit_ids = ['demo-u-table', 'missing', 'demo-u-table']
    artifact.report.network.nodes[0].evidence_unit_ids = null
    artifact.report.evidence_index.bad = { evidence_unit_id: 'different' }
    const result = buildReportView(artifact)
    expect(result.report.overview.conclusions[0].evidence_unit_ids).toEqual(['demo-u-table'])
    expect(result.report.overview.conclusions[0].statement).toBe(artifact.report.overview.conclusions[0].statement)
    expect(result.entries.some((entry) => entry.evidence_unit_id === 'bad')).toBe(false)
    expect(result.warnings.length).toBeGreaterThan(0)
    expect(artifact.report.overview.conclusions[0].evidence_unit_ids).toContain('missing')
  })

  it('tolerates absent and insufficient reports without generating conclusions', () => {
    expect(buildReportView(null).entries).toEqual([])
    const result = buildReportView({ status: 'completed', report: { status: 'insufficient_evidence', findings: null, network: { nodes: null, edges: 'broken' } } })
    expect(result.report.status).toBe('insufficient_evidence')
    expect(result.report.findings).toEqual([])
    expect(result.report.overview).toEqual({})
    expect(result.view.network.edges).toEqual([])
  })

  it('emits only a verifiable database reference, never accepted facts', () => {
    const entry = { source_kind: 'database', source_ref: { table: 'Sigs', record_id: 12, variant_id: 'v1', accepted: true, facts: ['fake'], owner: 'fake' }, evidence_unit_id: 'u1' }
    expect(getDatabaseCaseSource(entry)).toEqual({ table: 'Sigs', record_id: 12, variant_id: 'v1' })
    expect(getDatabaseCaseSource({ ...entry, source_kind: 'computation' })).toBeNull()
    expect(getDatabaseCaseSource({ ...entry, source_ref: { table: 'sigs', record_id: {} } })).toBeNull()
    expect(getDatabaseCaseSource({ ...entry, source_ref: { table: 'private_table', record_id: 1 } })).toBeNull()
    expect(getDatabaseCaseSource({ source_kind: 'database', accepted: true })).toBeNull()
  })

  it('links supported findings by evidence unit rather than execution evidence ID', () => {
    const { artifact } = createWorkbenchFixture()
    expect(getSupportedFindings(artifact.report.evidence_index['demo-u-table'], artifact.report.findings)).toHaveLength(1)
    expect(getSupportedFindings(artifact.report.evidence_index['demo-u-sequence'], artifact.report.findings)).toEqual([])
    expect(formatReportValue({ row: 2, value: 0, missing: null })).toContain('Value: 0')
    expect(formatReportValue('<script>alert(1)</script>')).toBe('<script>alert(1)</script>')
  })

  it('labels narrative semantics, hides internal metadata and highlights shared evidence objects', () => {
    const { artifact } = createWorkbenchFixture()
    const finding = artifact.report.findings[0]
    expect(reportFieldLabel('claim_type')).toBe('Claim type')
    expect(formatReportValue('hypothesis', 'claim_type')).toBe('Testable hypothesis')
    expect(formatReportValue('computed_relation', 'claim_type')).toBe('Computed relation')
    expect(formatReportValue(['efficacy'], 'domains')).toBe('Efficacy')
    const fields = narrativeFields({ ...finding, schema_version: 'internal' })
    expect(fields.map(([key]) => key)).not.toContain('id')
    expect(fields.map(([key]) => key)).not.toContain('schema_version')
    expect(fields.map(([key]) => key)).toContain('evidence_unit_ids')
    expect(hasSelectedEvidence(finding, ['demo-u-case'])).toBe(true)
    expect(hasSelectedEvidence(finding, ['demo-u-sequence'])).toBe(false)
  })

  it('summarizes only selected snapshot titles, requests and question without sources', () => {
    const { artifact } = createWorkbenchFixture()
    artifact.input_snapshot.material_ids = ['demo-sequence']
    const summary = summarizeInputSnapshot(artifact.input_snapshot)
    const title = artifact.input_snapshot.materials.find(item => item.id === 'demo-sequence').title
    expect(summary.materials).toEqual([{ id: 'demo-sequence', title }])
    expect(summary.requests[0]).toMatchObject({ materialTitle: title, text: artifact.input_snapshot.requests[0].text })
    expect(summary.question).toBe(artifact.input_snapshot.question)
    expect(JSON.stringify(summary)).not.toContain('ACGTACGTACGT')
    expect(summarizeInputSnapshot(null).materials).toEqual([])
    expect(summarizeInputSnapshot({ material_ids: ['missing'] }).materials[0].title).toContain('title not saved')
  })

  it('keeps fixture source references and coordinates traceable to saved materials', () => {
    const { artifact } = createWorkbenchFixture()
    const { entries } = buildReportView(artifact)
    for (const entry of entries) {
      expect(entry.source_ref).toEqual(artifact.report.evidence_index[entry.evidence_unit_id].source_ref)
      expect(entry.source_locators).toEqual(artifact.report.evidence_index[entry.evidence_unit_id].source_locators)
      if (entry.source_kind === 'database') {
        const material = artifact.input_snapshot.materials.find((item) => item.kind === 'database_case')
        expect(getDatabaseCaseSource(entry)).toEqual(material.source)
        continue
      }
      const material = artifact.input_snapshot.materials.find((item) => item.id === entry.source_ref.material_id)
      expect(material).toBeDefined()
      const locator = entry.source_locators[0]
      expect(locator.material_id).toBe(material.id)
      if (material.kind === 'table') {
        expect(locator.sheet).toBe(material.source.sheet)
        const row = material.source.rows.find((item) => item.row_number === locator.row_number)
        expect(row.cells.map((cell) => cell.column_number)).toEqual(locator.column_numbers)
      } else if (material.kind === 'text') {
        expect(material.source.raw_text.slice(locator.text_start, locator.text_end)).toBe(entry.source_excerpt)
      } else if (material.kind === 'sequence') {
        expect(material.source.raw_text).toContain('>' + locator.fasta_record)
        expect(entry.source_excerpt.length).toBe(locator.end - locator.start + 1)
      }
    }
  })

  it('provides independent fixtures and coordinate-bearing table snapshots without Reader submission', () => {
    const first = createWorkbenchFixture()
    const second = createWorkbenchFixture()
    const table = first.workspace.state.materials.find((item) => item.kind === 'table')
    expect(table.source).toMatchObject({ sheet: 'Synthetic conditions', columns: ['condition', 'dose', 'unit'], rows: [{ row_number: 2, cells: [{ column_number: 1, value: 'demo only' }, { column_number: 2, value: 10 }, { column_number: 3, value: 'µg/mL' }] }], column_mapping: {} })
    table.source.rows[0].cells[1].value = 999
    expect(first.artifact.input_snapshot.materials.find((item) => item.kind === 'table').source.rows[0].cells[1].value).toBe(10)
    expect(second.workspace.state.materials.find((item) => item.kind === 'table').source.rows[0].cells[1].value).toBe(10)
    expect(first.workspace.state.materials.some((item) => item.source.submission_id)).toBe(false)
    expect(first.artifact.report.demo).toBe(true)
  })
})
