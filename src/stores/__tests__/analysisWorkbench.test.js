import { beforeEach, describe, expect, it, vi } from 'vitest'
import { createPinia, setActivePinia } from 'pinia'
import { workbenchApi } from '../../api/workbench.js'
import { emptyWorkbenchState, useAnalysisWorkbench } from '../analysisWorkbench.js'

vi.mock('../../api/workbench.js', () => ({
  workbenchApi: { create: vi.fn(), get: vi.fn(), save: vi.fn(), list: vi.fn(), createReport: vi.fn(), getReport: vi.fn() },
  workbenchError: (error) => error.message,
}))
const clone = (value) => JSON.parse(JSON.stringify(value))
const resource = () => ({ id: 'w1', title: 'Workspace', revision: 1, state: emptyWorkbenchState(), reports: [] })

beforeEach(() => {
  setActivePinia(createPinia())
  vi.clearAllMocks()
  vi.stubGlobal('window', { localStorage: { setItem: vi.fn(), getItem: vi.fn() } })
  workbenchApi.get.mockResolvedValue(resource())
  workbenchApi.create.mockResolvedValue(resource())
})

describe('workbench state and snapshots', () => {
  it('restores the latest completed report when a newer attempt failed', async () => {
    workbenchApi.get.mockResolvedValue({ ...resource(), reports: [
      { id: 'failed-new', status: 'failed' }, { id: 'saved-report', status: 'completed' },
    ] })
    workbenchApi.getReport.mockResolvedValue({ id: 'saved-report', status: 'completed',
      report: { overview: { conclusions: [] }, findings: [], evidence_index: {} } })
    const store = useAnalysisWorkbench()
    await store.open('w1')
    expect(workbenchApi.getReport).toHaveBeenCalledWith('w1', 'saved-report')
    expect(store.artifact.id).toBe('saved-report')
    expect(store.artifact.report).toBeTruthy()
  })

  it('keeps saved, selected, viewing and evidence state independent', () => {
    const store = useAnalysisWorkbench()
    store.loadFixture()
    const selectedBefore = clone(store.selection)
    store.viewingId = 'demo-table'
    store.selectedEvidenceIds = ['demo-u-text']
    expect(store.selection).toEqual(selectedBefore)
    expect(store.dirty).toBe(false)
    store.selectMaterial('demo-experiment', false)
    expect(store.selection.request_ids).not.toContain('demo-request')
    store.selectRequest('demo-request', true)
    expect(store.selection.material_ids).toContain('demo-experiment')
    expect(store.viewingId).toBe('demo-table')
  })

  it('ignores title/unselected-content edits for report staleness and detects source/request edits', () => {
    const store = useAnalysisWorkbench()
    store.loadFixture()
    store.updateMaterial('demo-experiment', { title: 'New display title' })
    expect(store.reportStale).toBe(false)
    store.title = 'Renamed workspace'
    expect(store.reportStale).toBe(false)
    const unselected = store.addMaterial({ kind: 'text', title: 'Unused', source: { raw_text: 'Unused' } })
    store.selectMaterial(unselected, false)
    expect(store.reportStale).toBe(false)
    store.updateMaterial(unselected, { source: { raw_text: 'Still unused' } })
    expect(store.reportStale).toBe(false)
    store.updateRequest('demo-request', 'A new scientific question')
    expect(store.reportStale).toBe(true)
  })

  it('creates separate immutable fixture snapshots without recycling old findings', async () => {
    const store = useAnalysisWorkbench()
    store.loadFixture()
    const old = clone(store.artifact)
    store.selectMaterial('demo-experiment', false)
    await store.save()
    const created = await store.createReport()
    await store.readReport(created.report_id)
    expect(store.artifact.input_snapshot.material_ids).not.toContain('demo-experiment')
    expect(store.artifact.input_snapshot.request_ids).not.toContain('demo-request')
    expect(store.artifact.report.status).toBe('insufficient_evidence')
    expect(store.artifact.report.findings).toEqual([])
    await store.readReport(old.id)
    expect(store.artifact).toEqual(old)
    expect(workbenchApi.createReport).not.toHaveBeenCalled()
  })

  it('retains local edits and revision on a 409 conflict', async () => {
    const store = useAnalysisWorkbench()
    await store.open('w1')
    store.addMaterial({ kind: 'text', title: 'New material', source: { raw_text: 'Keep me' } })
    workbenchApi.save.mockRejectedValue({ response: { status: 409 }, message: 'revision conflict' })
    await expect(store.save()).rejects.toMatchObject({ response: { status: 409 } })
    expect(store.materials[0].source.raw_text).toBe('Keep me')
    expect(store.revision).toBe(1)
    expect(store.dirty).toBe(true)
    expect(store.conflict).toBe(true)
  })

  it('does not overwrite edits made while saving; normalized server state remains the saved baseline', async () => {
    const store = useAnalysisWorkbench()
    await store.open('w1')
    store.title = 'Submitted'
    let finish
    workbenchApi.save.mockImplementation(() => new Promise((resolve) => { finish = resolve }))
    const saving = store.save()
    store.title = 'Later edit'
    finish({ ...resource(), revision: 2, title: 'Submitted' })
    await saving
    expect(store.title).toBe('Later edit')
    expect(store.saved.title).toBe('Submitted')
    expect(store.revision).toBe(2)
    expect(store.dirty).toBe(true)
  })

  it('sends only references/selection and expected revision to create-report', async () => {
    const store = useAnalysisWorkbench()
    await store.open('w1')
    store.question = 'Search the database only'
    workbenchApi.createReport.mockResolvedValue({ report_id: 'r1', status: 'pending' })
    await store.createReport()
    expect(workbenchApi.createReport).toHaveBeenCalledWith('w1', {
      expected_revision: 1, material_ids: [], request_ids: [], question: 'Search the database only',
    })
    expect(store.artifact.status).toBe('pending')
  })

  it('passes selected prior findings and evidence as references in the next report request', async () => {
    const store = useAnalysisWorkbench()
    await store.open('w1')
    store.artifact = { id: 'prior', status: 'completed', report: {
      findings: [{ id: 'finding-1' }], overview: { conclusions: [] },
      evidence_index: { 'unit-1': { evidence_unit_id: 'unit-1' } },
    } }
    store.addSourceFinding('finding-1')
    store.addSourceEvidence('unit-1')
    store.question = 'Compare this with another experiment'
    workbenchApi.createReport.mockResolvedValue({ report_id: 'next', status: 'pending' })
    await store.createReport()
    expect(workbenchApi.createReport).toHaveBeenCalledWith('w1', {
      expected_revision: 1, material_ids: [], request_ids: [],
      question: 'Compare this with another experiment', source_report_id: 'prior',
      source_finding_ids: ['finding-1'], source_evidence_unit_ids: ['unit-1'],
    })
    expect(store.sourceReportSelection.report_id).toBe('')
  })

  it('rejects denied workspace reads without substituting demo data', async () => {
    const store = useAnalysisWorkbench()
    workbenchApi.get.mockRejectedValue({ response: { status: 404 }, message: 'not found' })
    await expect(store.open('private')).rejects.toMatchObject({ response: { status: 404 } })
    expect(store.id).toBe('')
    expect(store.fixtureMode).toBe(false)
  })

  it('persists only a last workspace ID locally and reopens server materials with submission ID intact', async () => {
    const store = useAnalysisWorkbench()
    const savedResource = resource()
    savedResource.state.materials.push({ id: 'paper', kind: 'paper', title: 'Paper', source: { submission_id: 123 } })
    workbenchApi.get.mockResolvedValue(savedResource)
    await store.open('w1')
    expect(store.materials[0].source.submission_id).toBe(123)
    expect(window.localStorage.setItem).toHaveBeenCalledExactlyOnceWith('ai-workbench:last-id', 'w1')
    expect(store.dirty).toBe(false)
  })

  it('ignores late responses for an older report selection', async () => {
    const store = useAnalysisWorkbench()
    await store.open('w1')
    let finish
    workbenchApi.getReport.mockImplementationOnce(() => new Promise((resolve) => { finish = resolve }))
    const older = store.readReport('old')
    workbenchApi.getReport.mockResolvedValue({ id: 'new', status: 'completed' })
    await store.readReport('new')
    finish({ id: 'old', status: 'failed' })
    await older
    expect(store.artifact.id).toBe('new')
  })

  it('adding a case strips claim facts, updates next selection, and preserves the report', () => {
    const store = useAnalysisWorkbench()
    store.loadFixture()
    const report = clone(store.artifact)
    const id = store.addCase({ table: 'sigs', record_id: 25, accepted: true, conditions: 'client facts' })
    expect(store.materials.find((m) => m.id === id).source).toEqual({ table: 'sigs', record_id: 25 })
    expect(store.selection.material_ids).toContain(id)
    expect(store.artifact).toEqual(report)
    expect(store.reportStale).toBe(true)
  })

  it('queues upload-reference persistence after a pending save', async () => {
    const store = useAnalysisWorkbench()
    await store.open('w1')
    let finish
    workbenchApi.save.mockImplementationOnce(() => new Promise((resolve) => { finish = resolve }))
    const first = store.save()
    store.addMaterial({ kind: 'paper', title: 'Upload', source: { submission_id: 123 } })
    workbenchApi.save.mockImplementationOnce(async (_id, payload) => ({ id: 'w1', revision: 3, ...payload }))
    const queued = store.saveWhenReady()
    finish({ ...resource(), revision: 2 })
    await first
    await queued
    expect(workbenchApi.save).toHaveBeenLastCalledWith('w1', expect.objectContaining({ expected_revision: 2, state: expect.objectContaining({ materials: [expect.objectContaining({ source: { submission_id: 123 } })] }) }))
    expect(store.dirty).toBe(false)
    expect(store.saved.state.materials[0].source.submission_id).toBe(123)
  })

  it('freezes the signature before creating a report even if selection changes during the request', async () => {
    const store = useAnalysisWorkbench()
    const workspace = resource()
    workspace.state.materials = [{ id: 'm1', kind: 'text', title: 'Original', source: { raw_text: 'Original' } }]
    workspace.state.selection.material_ids = ['m1']
    workbenchApi.get.mockResolvedValue(workspace)
    await store.open('w1')
    let finish
    workbenchApi.createReport.mockImplementationOnce(() => new Promise((resolve) => { finish = resolve }))
    const pending = store.createReport()
    store.selectMaterial('m1', false)
    finish({ report_id: 'r1', status: 'pending' })
    await pending
    expect(store.reportStale).toBe(true)
  })

  it('refreshes an executing report without replacing a historical report being viewed', async () => {
    const store = useAnalysisWorkbench()
    await store.open('w1')
    workbenchApi.getReport.mockResolvedValueOnce({ id: 'history', status: 'completed' }).mockResolvedValueOnce({ id: 'current', status: 'completed' })
    await store.readReport('history')
    await store.readReport('current', { activate: false })
    expect(store.artifact.id).toBe('history')
    expect(store.reports.find((r) => r.id === 'current').status).toBe('completed')
  })
})
