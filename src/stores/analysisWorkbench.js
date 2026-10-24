import { computed, ref, watch } from 'vue'
import { defineStore } from 'pinia'
import { workbenchApi, workbenchError } from '../api/workbench.js'
import { createWorkbenchFixture } from '../components/AIWorkbench/fixtures.js'
import { createContractWorkbenchFixture } from '../components/AIWorkbench/contractFixture.js'

const clone = (value) => JSON.parse(JSON.stringify(value))
const newId = (prefix) => `${prefix}-${globalThis.crypto?.randomUUID?.() || `${Date.now()}-${Math.random().toString(16).slice(2)}`}`
export const LAST_WORKSPACE_KEY = 'ai-workbench:last-id'
export const emptyWorkbenchState = () => ({ schema_version: 'ai-workspace/1', materials: [], requests: [], selection: { material_ids: [], request_ids: [] } })
const sorted = (values) => [...values].sort()
const stable = (value) => JSON.stringify(value, function (key, entry) {
  return entry && !Array.isArray(entry) && typeof entry === 'object'
    ? Object.fromEntries(Object.keys(entry).sort().map((name) => [name, entry[name]])) : entry
})

export function inputSignature(state, question) {
  return stable({
    question: String(question || '').trim(),
    materials: state.materials.filter((m) => state.selection.material_ids.includes(m.id))
      .map((m) => ({ id: m.id, kind: m.kind, source: m.source })).sort((a, b) => a.id.localeCompare(b.id)),
    requests: state.requests.filter((r) => state.selection.request_ids.includes(r.id))
      .map((r) => ({ id: r.id, material_id: r.material_id, text: r.text })).sort((a, b) => a.id.localeCompare(b.id)),
  })
}

export const useAnalysisWorkbench = defineStore('analysisWorkbench', () => {
  const id = ref('')
  const title = ref('My RNA Pesticide Workbench')
  const revision = ref(0)
  const state = ref(emptyWorkbenchState())
  const saved = ref(null)
  const workspaces = ref([])
  const reports = ref([])
  const artifact = ref(null)
  const viewingId = ref('')
  const selectedEvidenceIds = ref([])
  const sourceReportSelection = ref({ report_id: '', finding_ids: [], evidence_unit_ids: [] })
  const question = ref('')
  const busy = ref(false)
  const error = ref('')
  const conflict = ref(false)
  const fixtureMode = ref(false)
  const activeReportId = ref('')
  const connectionNotice = ref('')
  const signatures = ref({})
  let fixtureSaved = null
  let fixtureArtifacts = {}
  let loadGeneration = 0
  let reportGeneration = 0

  const dirty = computed(() => !saved.value || stable(saved.value) !== stable({ title: title.value, state: state.value }))
  const materials = computed(() => state.value.materials)
  const requests = computed(() => state.value.requests)
  const selection = computed(() => state.value.selection)
  const viewedMaterial = computed(() => materials.value.find((m) => m.id === viewingId.value) || null)
  const selectedMaterials = computed(() => materials.value.filter((m) => selection.value.material_ids.includes(m.id)))
  const selectedRequests = computed(() => requests.value.filter((r) => selection.value.request_ids.includes(r.id)))

  const reportStale = computed(() => {
    if (!artifact.value) return false
    const reportId = artifact.value.id || artifact.value.report_id
    if (signatures.value[reportId]) return signatures.value[reportId] !== inputSignature(state.value, question.value)
    const snapshot = artifact.value.input_snapshot || artifact.value.input_snapshot_json
    if (!snapshot) return false
    const materialIds = snapshot.material_ids || snapshot.materials?.map((m) => m.id || m.material_id)
    const requestIds = snapshot.request_ids || snapshot.requests?.map((r) => r.id || r.request_id)
    if (materialIds && stable(sorted(materialIds)) !== stable(sorted(selection.value.material_ids))) return true
    if (requestIds && stable(sorted(requestIds)) !== stable(sorted(selection.value.request_ids))) return true
    if (snapshot.question !== undefined && snapshot.question.trim() !== question.value.trim()) return true
    if (snapshot.requests?.some((r) => requests.value.find((q) => q.id === (r.id || r.request_id))?.text !== r.text)) return true
    return Boolean(snapshot.materials?.some((m) => {
      const current = materials.value.find((item) => item.id === (m.id || m.material_id))
      if (!current) return true
      if (m.source) return stable(m.source) !== stable(current.source)
      const hash = m.content_hash || m.hash
      return hash && hash !== (current.content_hash || current.hash)
    }))
  })

  function remember() {
    if (fixtureMode.value) return
    try { window.localStorage.setItem(LAST_WORKSPACE_KEY, id.value) } catch { /* A saved workspace remains recoverable from the server list. */ }
  }

  function applyWorkspace(workspace) {
    reportGeneration += 1
    id.value = workspace.id
    title.value = workspace.title || 'My RNA Pesticide Workbench'
    revision.value = workspace.revision
    state.value = clone(workspace.state || emptyWorkbenchState())
    reports.value = clone(workspace.reports || [])
    saved.value = clone({ title: title.value, state: state.value })
    viewingId.value = materials.value[0]?.id || ''
    artifact.value = null
    selectedEvidenceIds.value = []
    sourceReportSelection.value = { report_id: '', finding_ids: [], evidence_unit_ids: [] }
    conflict.value = false
    question.value = ''
    activeReportId.value = ''
    connectionNotice.value = ''
    remember()
  }

  async function run(action) {
    if (busy.value) throw new Error('The workbench is saving or loading. Please wait.')
    busy.value = true
    error.value = ''
    try { return await action() } catch (cause) {
      error.value = workbenchError(cause)
      if (cause?.response?.status === 409 && (!cause.response.data?.code || cause.response.data.code === 'WORKBENCH_CONFLICT')) conflict.value = true
      throw cause
    } finally { busy.value = false }
  }

  async function list() {
    const result = await workbenchApi.list()
    workspaces.value = Array.isArray(result) ? result : result.items || result.workspaces || []
    return workspaces.value
  }

  async function create() {
    return run(async () => {
      const workspace = await workbenchApi.create('My RNA Pesticide Workbench')
      fixtureMode.value = false
      loadGeneration += 1
      applyWorkspace(workspace)
    })
  }

  async function open(workspaceId) {
    return run(async () => {
      const workspace = await workbenchApi.get(workspaceId)
      fixtureMode.value = false
      loadGeneration += 1
      applyWorkspace(workspace)
      const latest = reports.value.find((item) => item.status === 'completed') || reports.value[0]
      if (latest) await readReport(latest.id || latest.report_id)
    })
  }

  function loadFixture(variant = 'simple') {
    loadGeneration += 1
    const fixture = variant === 'contract' ? createContractWorkbenchFixture() : createWorkbenchFixture()
    fixtureMode.value = true
    applyWorkspace(fixture.workspace)
    artifact.value = clone(fixture.artifact)
    const reportId = artifact.value.id || artifact.value.report_id
    question.value = artifact.value.input_snapshot?.question || ''
    signatures.value[reportId] = inputSignature(state.value, question.value)
    fixtureArtifacts = { [reportId]: clone(artifact.value) }
    fixtureSaved = clone({ ...fixture.workspace, reports: reports.value })
    error.value = ''
  }

  async function reload() {
    if (fixtureMode.value) {
      loadGeneration += 1
      applyWorkspace(clone(fixtureSaved))
      return
    }
    await open(id.value)
  }

  async function save() {
    return run(async () => {
      if (conflict.value) throw new Error('Reload the conflicting version first. Your current edits are preserved.')
      if (!id.value) throw new Error('Create or open a workbench first.')
      const submitted = clone({ title: title.value, state: state.value })
      const workspace = fixtureMode.value
        ? { id: id.value, revision: revision.value + 1, ...submitted }
        : await workbenchApi.save(id.value, { expected_revision: revision.value, ...submitted })
      revision.value = workspace.revision
      const normalized = { title: workspace.title ?? submitted.title, state: workspace.state || submitted.state }
      // Do not overwrite an edit made while a request was in flight.
      if (stable(submitted) === stable({ title: title.value, state: state.value })) {
        title.value = normalized.title
        state.value = clone(normalized.state)
      }
      saved.value = clone(normalized)
      if (fixtureMode.value) fixtureSaved = clone({ ...workspace, ...normalized, reports: reports.value })
      remember()
      return workspace
    })
  }

  async function saveWhenReady() {
    const workspaceId = id.value
    if (busy.value) await new Promise((resolve) => {
      const stop = watch(busy, (value) => { if (!value) { stop(); resolve() } }, { flush: 'sync' })
    })
    if (id.value !== workspaceId) throw new Error('The workbench has changed. Check that the uploaded material was saved.')
    return save()
  }

  function addMaterial(material) {
    if (material.kind === 'paper' && materials.value.some((m) => m.kind === 'paper' && m.source.submission_id === material.source.submission_id)) {
      const existing = materials.value.find((m) => m.kind === 'paper' && m.source.submission_id === material.source.submission_id)
      viewingId.value = existing.id
      return existing.id
    }
    const item = { id: newId('m'), kind: material.kind, title: material.title || 'Untitled material', source: clone(material.source) }
    state.value.materials.push(item)
    selectMaterial(item.id, true)
    viewingId.value = item.id
    return item.id
  }
  function updateMaterial(materialId, patch) {
    const item = materials.value.find((m) => m.id === materialId)
    if (!item) return
    if (patch.title !== undefined) item.title = patch.title
    if (patch.source) {
      const source = clone(patch.source)
      if (item.kind === 'sequence' && source.raw_text !== item.source.raw_text) delete source.record_types
      item.source = source
    }
  }
  function removeMaterial(materialId) {
    selectMaterial(materialId, false)
    state.value.materials = materials.value.filter((m) => m.id !== materialId)
    state.value.requests = requests.value.filter((r) => r.material_id !== materialId)
    if (viewingId.value === materialId) viewingId.value = materials.value[0]?.id || ''
  }
  function selectMaterial(materialId, checked) {
    if (!materials.value.some((m) => m.id === materialId)) return
    const ids = new Set(selection.value.material_ids)
    if (checked) ids.add(materialId)
    else ids.delete(materialId)
    selection.value.material_ids = [...ids]
    if (!checked) selection.value.request_ids = selection.value.request_ids.filter((id) => requests.value.find((r) => r.id === id)?.material_id !== materialId)
  }
  function selectRequest(requestId, checked) {
    const request = requests.value.find((r) => r.id === requestId)
    if (!request) return
    const ids = new Set(selection.value.request_ids)
    if (checked) { ids.add(requestId); selectMaterial(request.material_id, true) }
    else ids.delete(requestId)
    selection.value.request_ids = [...ids]
  }
  function addRequest(materialId, text) {
    if (!text.trim() || !materials.value.some((m) => m.id === materialId)) return
    const request = { id: newId('q'), material_id: materialId, text: text.trim() }
    state.value.requests.push(request)
    selectRequest(request.id, true)
  }
  function updateRequest(requestId, text) {
    const item = requests.value.find((r) => r.id === requestId)
    if (item && text.trim()) item.text = text.trim()
  }
  function removeRequest(requestId) {
    selection.value.request_ids = selection.value.request_ids.filter((id) => id !== requestId)
    state.value.requests = requests.value.filter((r) => r.id !== requestId)
  }
  function addCase(source) {
  if (!source?.table || source.record_id === undefined) throw new Error('This evidence has no verifiable database record reference.')
    const reference = { table: source.table, record_id: source.record_id }
    if (source.variant_id) reference.variant_id = source.variant_id
    const existing = materials.value.find((m) => m.kind === 'database_case' && stable(m.source) === stable(reference))
    if (existing) { selectMaterial(existing.id, true); return existing.id }
  return addMaterial({ kind: 'database_case', title: 'Database comparison case', source: reference })
  }

  function addSourceEvidence(evidenceUnitId) {
    const reportId = artifact.value?.id || artifact.value?.report_id
    if (artifact.value?.status !== 'completed' || !reportId || !artifact.value.report?.evidence_index?.[evidenceUnitId]) {
    throw new Error('Open the completed report containing this evidence first.')
    }
    const previous = sourceReportSelection.value.report_id === reportId ? sourceReportSelection.value : { finding_ids: [], evidence_unit_ids: [] }
    sourceReportSelection.value = { report_id: reportId, finding_ids: previous.finding_ids,
      evidence_unit_ids: [...new Set([...previous.evidence_unit_ids, evidenceUnitId])] }
  }

  function addSourceFinding(findingId) {
    const reportId = artifact.value?.id || artifact.value?.report_id
    const findings = [...(artifact.value?.report?.overview?.conclusions || []), ...(artifact.value?.report?.findings || [])]
    if (artifact.value?.status !== 'completed' || !reportId || !findings.some((item) => item.id === findingId)) {
    throw new Error('Open the completed report containing this finding first.')
    }
    const previous = sourceReportSelection.value.report_id === reportId ? sourceReportSelection.value : { finding_ids: [], evidence_unit_ids: [] }
    sourceReportSelection.value = { report_id: reportId, finding_ids: [...new Set([...previous.finding_ids, findingId])],
      evidence_unit_ids: previous.evidence_unit_ids }
  }

  function clearSourceReportSelection() {
    sourceReportSelection.value = { report_id: '', finding_ids: [], evidence_unit_ids: [] }
  }

  async function readReport(reportId, { activate = true } = {}) {
    const generation = loadGeneration
    const requestedReport = activate ? ++reportGeneration : reportGeneration
    const workspaceId = id.value
    const result = fixtureMode.value ? clone(fixtureArtifacts[reportId]) : await workbenchApi.getReport(workspaceId, reportId)
    if (generation !== loadGeneration || (activate && requestedReport !== reportGeneration)) return null
    const normalized = result.report ? { ...result, report: {
      ...result.report,
      evidence_index: result.report.evidence_index || result.evidence_index || result.evidence || {},
      network: result.report.network || result.network || { nodes: [], edges: [] },
    } } : result
    if (activate) {
      artifact.value = normalized
      selectedEvidenceIds.value = []
    }
    const summary = { id: reportId, report_id: reportId, status: result.status, created_at: result.created_at }
    const index = reports.value.findIndex((r) => (r.id || r.report_id) === reportId)
    if (index >= 0) reports.value.splice(index, 1, summary)
    else reports.value.unshift(summary)
    return normalized
  }

  function discardEdits() {
    if (!saved.value) return
    title.value = saved.value.title
    state.value = clone(saved.value.state)
  }

  async function createReport() {
    if (activeReportId.value) throw new Error('The current report is still running.')
    if (dirty.value) throw new Error('Save the materials and selections before confirming this input.')
    if (!selectedMaterials.value.length && !question.value.trim()) throw new Error('Select materials or enter an overall request.')
    return run(async () => {
      const payload = { expected_revision: revision.value, material_ids: [...selection.value.material_ids], request_ids: [...selection.value.request_ids], question: question.value.trim() }
      if (sourceReportSelection.value.report_id) {
        payload.source_report_id = sourceReportSelection.value.report_id
        payload.source_finding_ids = [...sourceReportSelection.value.finding_ids]
        payload.source_evidence_unit_ids = [...sourceReportSelection.value.evidence_unit_ids]
      }
        if (!payload.question && !selectedRequests.value.length) payload.question = 'Write a concise English report on the selected paper. Part 1: paper overview and biological effects, with time-effect, dose-effect and protection-interval charts when data allow. Part 2: a table assessing biological effects, dose and observation time, statistics and application conditions, followed by a brief reasoned assessment.'
      question.value = payload.question
      const signature = inputSignature(state.value, payload.question)
      const snapshotMaterials = clone(selectedMaterials.value)
      const snapshotRequests = clone(selectedRequests.value)
      const result = fixtureMode.value ? { report_id: newId('fixture-report'), status: 'completed' } : await workbenchApi.createReport(id.value, payload)
      const reportId = result.report_id
      clearSourceReportSelection()
      signatures.value[reportId] = signature
      if (fixtureMode.value) {
        // Changed input gets a new empty demo report, never reused scientific claims.
        fixtureArtifacts[reportId] = {
          id: reportId, status: 'completed',
          input_snapshot: { ...clone(payload), materials: snapshotMaterials, requests: snapshotRequests },
          report: { schema_version: 'rna-analysis-report/1', report_id: reportId, status: 'insufficient_evidence',
            overview: { scope_summary: 'Interactive example: the current selection is fixed; no research analysis was run.', conclusions: [] },
            positive_references: [], findings: [], implications: [], evidence_index: {}, network: { nodes: [], edges: [] },
            methods_and_limits: { executed_methods: [], suggested_methods: [], limitations: ['Only the input snapshot was checked; no model or database search was run.'] } },
        }
        if (fixtureSaved) fixtureSaved.reports = [{ id: reportId, status: 'completed' }, ...(fixtureSaved.reports || [])]
      }
      reports.value.unshift({ id: reportId, report_id: reportId, status: result.status })
      artifact.value = { id: reportId, status: result.status }
      return result
    })
  }

  return { id, title, revision, state, saved, workspaces, reports, artifact, viewingId, selectedEvidenceIds, sourceReportSelection, question,
    busy, error, conflict, fixtureMode, activeReportId, connectionNotice, dirty, materials, requests, selection,
    viewedMaterial, selectedMaterials, selectedRequests, reportStale,
    list, create, open, reload, save, saveWhenReady, loadFixture, discardEdits, addMaterial, updateMaterial, removeMaterial,
    selectMaterial, selectRequest, addRequest, updateRequest, removeRequest, addCase, addSourceEvidence, addSourceFinding,
    clearSourceReportSelection, readReport, createReport }
})
