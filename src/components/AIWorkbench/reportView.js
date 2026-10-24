const object = (value) => value !== null && typeof value === 'object' && !Array.isArray(value)
const list = (value) => Array.isArray(value) ? value : []
const idValue = (value) => (typeof value === 'string' && value.trim() !== '') || (Number.isSafeInteger(value) && value > 0)

const fieldLabels = {
  scope_summary: 'Scope', conclusions: 'Key conclusions', statement: 'Statement', claim_type: 'Claim type',
  domains: 'Domains', conditions: 'Conditions', limitations: 'Limitations', unresolved_questions: 'Unresolved questions',
  title: 'Title', source_kind: 'Source type', source_ref: 'Source reference', source: 'Source', source_locators: 'Source locations',
  confirmation_status: 'Confirmation status', positive_basis: 'Positive-effect basis', result: 'Result', comparison: 'Comparison',
  key_differences: 'Key differences', evidence_unit_ids: 'Evidence units',
  unresolved_issue: 'Unresolved issue', suggested_method: 'Suggested method', discriminating_outcomes: 'Discriminating outcomes',
  executed_methods: 'Executed methods', suggested_methods: 'Suggested methods', search_scope: 'Search scope',
  search_date: 'Search date', missing_fields: 'Missing fields', method: 'Method', parameters: 'Parameters',
  execution_parameters: 'Execution parameters', provenance: 'Provenance', computation: 'Computation record',
  dose: 'Dose', duration: 'Duration', endpoint: 'Endpoint', unit: 'Unit', label: 'Label',
  material_id: 'Material ID', record_id: 'Record ID', variant_id: 'Variant ID',
  table: 'Database table', field: 'Field', sheet: 'Sheet', row: 'Row', row_number: 'Row number', column_number: 'Column number',
  column_numbers: 'Column numbers', value: 'Value', text_start: 'Text start', text_end: 'Text end',
  fasta_record: 'FASTA record', start: 'Start', end: 'End', coordinate_system: 'Coordinate system',
  source_excerpt: 'Source excerpt', excerpt: 'Excerpt', locator: 'Source location', locators: 'Source locations',
  normalization: 'Normalization', execution: 'Execution', version: 'Version', algorithm: 'Algorithm',
  comparable_aspects: 'Comparable aspects', unresolved_question: 'Unresolved question', discriminating_results: 'Discriminating results',
  search_results: 'Search results', source_details: 'Source details', source_table: 'Source table', row_id: 'Row ID',
  data: 'Raw data', positive_evidence: 'Positive evidence', basis: 'Basis', status: 'Status',
  confirmation_source: 'Confirmation source', executions: 'Executions', tool: 'Tool', retrieved_at: 'Retrieved at',
}
const semanticLabels = {
  claim_type: { reported_result: 'Reported result', computed_relation: 'Computed relation', hypothesis: 'Testable hypothesis' },
  source_kind: { database: 'Database', user_material: 'User material', computation: 'Computation' },
  domains: { target: 'Target', off_target: 'Off-target', delivery: 'Delivery', efficacy: 'Efficacy' },
  status: { confirmed: 'Confirmed', literature_reported: 'Reported in source; pending verification', supported: 'Supported', partial: 'Partially supported', insufficient_evidence: 'Insufficient evidence' },
}
const narrativeHiddenFields = new Set(['id', 'schema_version', 'report_id', 'demo', 'material_ids', 'request_ids', 'finding_ids', 'evidence_id', 'evidence_unit_id', 'scope_summary', 'limitations', 'unresolved_questions'])

export const reportFieldLabel = (key) => fieldLabels[key] ?? key.replaceAll('_', ' ')
export const narrativeFields = (value) => Object.entries(value).filter(([key]) => !narrativeHiddenFields.has(key))
export const hasSelectedEvidence = (value, selectedIds = []) => list(value?.evidence_unit_ids).some((id) => list(selectedIds).includes(id))

export function reportEvidenceIds(value, found = new Set()) {
  if (Array.isArray(value)) value.forEach((item) => reportEvidenceIds(item, found))
  else if (object(value)) Object.entries(value).forEach(([key, item]) => {
    if (key === 'evidence_unit_ids') list(item).forEach((id) => found.add(id))
    else reportEvidenceIds(item, found)
  })
  return [...found]
}

export function evidenceSummary(entry) {
  const value = entry.source_excerpt ?? entry.result ?? entry.positive_basis ?? entry.content?.data ?? entry.content
  const summary = formatReportValue(value).replace(/\s+/g, ' ').trim()
  return summary.length > 420 ? `${summary.slice(0, 417)}…` : summary
}

export function summarizeInputSnapshot(snapshot) {
  const materials = list(snapshot?.materials).filter(object)
  const requests = list(snapshot?.requests).filter(object)
  const selected = (ids, items) => Array.isArray(ids) ? ids : items.map((item) => item.id)
  return {
    question: typeof snapshot?.question === 'string' && snapshot.question.trim() ? snapshot.question : 'No overall request provided',
    materials: selected(snapshot?.material_ids, materials).map((id) => ({ id, title: materials.find((item) => item.id === id)?.title || `Material ${id} (title not saved)` })),
    requests: selected(snapshot?.request_ids, requests).map((id) => {
      const request = requests.find((item) => item.id === id)
      return { id, text: request?.text || 'Request text not saved', materialTitle: materials.find((item) => item.id === request?.material_id)?.title || 'Material title not saved' }
    }),
  }
}

export function formatReportValue(value, field = '') {
  if (value == null) return 'Not provided'
  if (typeof value !== 'object') return semanticLabels[field]?.[value] ?? String(value)
  if (Array.isArray(value)) return value.length ? value.map((item) => formatReportValue(item, field)).join('; ') : 'None'
  return Object.entries(value).map(([key, item]) => `${reportFieldLabel(key)}: ${formatReportValue(item, key)}`).join('\n') || 'Not provided'
}

// This is a reference whitelist, not a claim that a database record is authorized.
// The parent must submit this reference to the server for verification.
export function getDatabaseCaseSource(entry) {
  if (!object(entry) || (entry.source_kind ?? entry.content?.source_kind) !== 'database') return null
  const sources = [entry.source_ref, entry.source, ...list(entry.source_locators), ...list(entry.source_details), ...list(entry.content?.source_locators)]
  const references = new Map()
  for (const source of sources.filter(object)) {
    const table = source.table ?? source.source_table
    const recordId = source.record_id ?? source.row_id
    if (!['sigs', 'higs', 'migs', 'vigs', 'others'].includes(String(table).toLowerCase()) || !idValue(recordId)) continue
    if (source.variant_id != null && !idValue(source.variant_id)) return null
    const ref = { table, record_id: recordId, ...(source.variant_id != null ? { variant_id: source.variant_id } : {}) }
    references.set(JSON.stringify(ref), ref)
  }
  return references.size === 1 ? [...references.values()][0] : null
}

const unavailableSourceText = new Set(['', '无', 'none', 'null', 'undefined', 'n/a', '未提供', 'not provided'])
const usableText = (value) => typeof value === 'string' && !unavailableSourceText.has(value.trim().toLowerCase())
const usableId = (value) => idValue(value) && usableText(String(value))

function usableLocator(locator) {
  if (typeof locator === 'string') {
    try {
      const url = new URL(locator)
      return ['http:', 'https:'].includes(url.protocol)
    } catch { return false }
  }
  if (!object(locator)) return false
  const table = locator.table ?? locator.source_table
  const row = locator.record_id ?? locator.row_id
  if (['sigs', 'higs', 'migs', 'vigs', 'others'].includes(String(table).toLowerCase()) && usableId(row)) return true
  if (usableText(locator.material_id)) return true
  if (usableText(locator.url)) return usableLocator(locator.url)
  return false
}

/** Only evidence with an actionable source destination is included in the user-facing report. */
export function hasDisplayableEvidenceSource(entry) {
  if (!object(entry)) return false
  const candidates = [entry.source_locator, entry.locator, ...list(entry.source_locators), ...list(entry.locators),
    ...list(entry.source_details), ...list(entry.content?.source_locators), entry.source_ref, entry.source,
    entry.material_id ? { material_id: entry.material_id } : null,
    list(entry.material_ids).length === 1 ? { material_id: entry.material_ids[0] } : null,
    entry.url ? { url: entry.url } : null]
  return candidates.some(usableLocator)
}

export function getSupportedFindings(entry, findings = []) {
  return list(findings).filter((finding) => list(finding?.evidence_unit_ids).includes(entry?.evidence_unit_id))
}

/** Pure display adapter. Never mutates a saved artifact or infers scientific edges. */
export function buildReportView(artifact, { showHypotheses = false } = {}) {
  const warnings = new Set()
  const raw = object(artifact?.report) ? artifact.report : {}
  if (raw.evidence_index != null && !object(raw.evidence_index)) warnings.add('Invalid evidence index format; no clickable sources are available.')
  if (raw.network != null && (!object(raw.network) || !Array.isArray(raw.network.nodes) || !Array.isArray(raw.network.edges))) warnings.add('Network data is incomplete; the report and evidence list remain available.')
  const index = {}
  let hiddenUntraceable = false
  const hiddenSourceIds = new Set()
  for (const [id, entry] of Object.entries(object(raw.evidence_index) ? raw.evidence_index : {})) {
    if (!id || !object(entry) || (entry.evidence_unit_id != null && entry.evidence_unit_id !== id)) {
      warnings.add('Invalid or inconsistent evidence index entry ignored.')
      continue
    }
    if (!hasDisplayableEvidenceSource(entry)) {
      hiddenUntraceable = true
      hiddenSourceIds.add(id)
      continue
    }
    Object.defineProperty(index, id, { value: { ...entry, evidence_unit_id: id }, enumerable: true })
  }
  if (hiddenUntraceable) warnings.add('Evidence without an openable source location was hidden.')
  const cleanRefs = (value) => {
    const refs = list(value)
    const valid = refs.filter((id) => typeof id === 'string' && Object.hasOwn(index, id))
    if (!Array.isArray(value) || valid.length !== refs.length) warnings.add('Invalid evidence references were removed from clickable citations; the original report was not modified.')
    return [...new Set(valid)]
  }
  const clean = (value) => {
    if (Array.isArray(value)) return value.map(clean)
    if (!object(value)) return value
    return Object.fromEntries(Object.entries(value).map(([key, item]) => [key, key === 'evidence_unit_ids' ? cleanRefs(item) : clean(item)]))
  }
  const report = clean(raw)
  report.overview = object(report.overview) ? report.overview : {}
  report.positive_references = list(report.positive_references)
  // Cases carry IDs in C's contract. Display their frozen evidence, never infer conditions.
  report.positive_references = report.positive_references.filter((reference, index) => object(reference) &&
    !list(raw.positive_references?.[index]?.evidence_unit_ids).some((id) => hiddenSourceIds.has(id))).map((reference) => ({ ...reference,
    positive_evidence: list(reference.evidence_unit_ids).filter((id) => index[id]).map((id) => {
      const entry = index[id]
      return { evidence_unit_ids: [id], source_kind: entry.source_kind,
        source_locators: entry.source_locators, positive_basis: entry.positive_basis || entry.content?.positive_basis,
        conditions: entry.conditions, result: entry.result ?? entry.content?.data,
        limitations: entry.limitations }
    }),
  }))
  const supportedItems = (items, rawItems = items) => list(items)
    .filter((item, index) => object(item) && !list(rawItems?.[index]?.evidence_unit_ids).some((id) => hiddenSourceIds.has(id)))
    .map(clean).filter((item) => list(item?.evidence_unit_ids).length)
  if (Object.hasOwn(report.overview, 'conclusions')) report.overview.conclusions = supportedItems(report.overview.conclusions, raw.overview?.conclusions)
  report.positive_references = report.positive_references.filter((item) => list(item?.evidence_unit_ids).length)
  report.findings = supportedItems(report.findings, raw.findings)
  report.implications = list(report.implications)
  const findingIds = new Set(report.findings.map((finding) => finding.id).filter(Boolean))
  report.implications = report.implications.filter((item) => object(item) &&
    Array.isArray(item.finding_ids) && item.finding_ids.length > 0 && item.finding_ids.some((id) => findingIds.has(id)),
  ).map(clean)
  report.methods_and_limits = object(report.methods_and_limits) ? report.methods_and_limits : {}
  const nodes = []
  const nodeIds = new Set()
  for (const node of list(raw.network?.nodes)) {
    if (!object(node) || typeof node.id !== 'string' || !node.id || nodeIds.has(node.id)) {
      warnings.add('Invalid or duplicate network node ignored.')
      continue
    }
    nodeIds.add(node.id)
    const refs = cleanRefs(node.evidence_unit_ids ?? [])
    if (!refs.length) continue
    nodes.push({ ...clean(node), label: typeof node.label === 'string' ? node.label : node.id, kind: typeof node.kind === 'string' ? node.kind : 'object', evidence_unit_ids: refs })
  }
  const edgeIds = new Set()
  const edges = []
  for (const edge of list(raw.network?.edges)) {
    if (!object(edge) || typeof edge.id !== 'string' || !edge.id || edgeIds.has(edge.id) || !nodes.some((node) => node.id === edge.source) || !nodes.some((node) => node.id === edge.target)) {
      warnings.add('Network relation with invalid endpoints or duplicate identity ignored.')
      continue
    }
    edgeIds.add(edge.id)
    const refs = cleanRefs(edge.evidence_unit_ids)
    if (!refs.length || refs.length !== list(edge.evidence_unit_ids).length || list(edge.evidence_unit_ids).some((id) => hiddenSourceIds.has(id)) || !['reported_result', 'computed_relation', 'hypothesis'].includes(edge.claim_type)) {
      warnings.add('Network relation without valid evidence or claim type ignored.')
      continue
    }
    const projected = { ...clean(edge), relation: typeof edge.relation === 'string' ? edge.relation : edge.id, evidence_unit_ids: refs }
    edges.push(projected)
  }
  const hiddenHypotheses = edges.filter((edge) => edge.claim_type === 'hypothesis').length
  const network = { ...raw.network, nodes, edges: edges.filter((edge) => showHypotheses || edge.claim_type !== 'hypothesis') }
  report.evidence_index = index
  report.network = network
  return { report, entries: Object.values(index), warnings: [...warnings], hiddenHypotheses,
    view: { workspace: { current_anchor_refs: nodes.filter((n) => n.is_anchor && n.object_ref).map((n) => n.object_ref) },
      report_id: raw.report_id || artifact?.id, evidence_index: index, network } }
}
