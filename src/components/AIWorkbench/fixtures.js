/** UI-only synthetic data. No Reader submission, model call, or verified experiment. */
export function createWorkbenchFixture() {
  const materials = [
    { id: 'demo-text', kind: 'text', title: 'Synthetic demo · research notes', source: { raw_text: 'Synthetic demo: compare conditions and evidence gaps; this does not represent a real experiment.' } },
    { id: 'demo-experiment', kind: 'experiment', title: 'Synthetic demo · my experiment', source: {
      target_gene: 'Synthetic gene', target_pest: 'Synthetic pest', rna_type: 'siRNA',
      sequence: 'ACGTACGTACGT', delivery: 'feeding',
      efficacy: { endpoint: 'Mortality', value: 60, unit: '%' },
    } },
    { id: 'demo-table', kind: 'table', title: 'Synthetic demo · conditions table', source: {
      sheet: 'Synthetic conditions', columns: ['condition', 'dose', 'unit'],
      rows: [{ row_number: 2, cells: [{ column_number: 1, value: 'demo only' }, { column_number: 2, value: 10 }, { column_number: 3, value: 'µg/mL' }] }],
      column_mapping: {},
    } },
    { id: 'demo-case', kind: 'database_case', title: 'Synthetic demo · database reference (server verification pending)', source: { table: 'sigs', record_id: 1 } },
  ]
  const requests = [{ id: 'demo-request', material_id: 'demo-experiment', text: 'Show traceable citations and differences in conditions; do not infer efficacy or real off-target effects.' }]
  const selection = { material_ids: materials.map((material) => material.id), request_ids: requests.map((request) => request.id) }
  const question = 'Synthetic demo: compare the conditions in the materials and reference, and list methods that were not run.'
  const evidence_index = {
    'demo-u-text': { evidence_id: 'demo-e-material', evidence_unit_id: 'demo-u-text', source_kind: 'user_material', demo: true, source_ref: { material_id: 'demo-text' }, source_locators: [{ material_id: 'demo-text', text_start: 0, text_end: materials[0].source.raw_text.length }], source_excerpt: materials[0].source.raw_text, conditions: [], limitations: ['User-provided demo text; not experimentally validated.'] },
    'demo-u-experiment': { evidence_id: 'demo-e-material', evidence_unit_id: 'demo-u-experiment', source_kind: 'user_material', demo: true, source_ref: { material_id: 'demo-experiment' }, source_locators: [{ material_id: 'demo-experiment', field: 'sequence' }], source_excerpt: 'ACGTACGTACGT', conditions: [], limitations: ['Entered by the user; no sequence search, reverse-complement analysis, or off-target assessment was run.'] },
    'demo-u-table': { evidence_id: 'demo-e-material', evidence_unit_id: 'demo-u-table', source_kind: 'user_material', demo: true, source_ref: { material_id: 'demo-table' }, source_locators: [{ material_id: 'demo-table', sheet: 'Synthetic conditions', row_number: 2, column_numbers: [1, 2, 3] }], result: { dose: 10, unit: 'µg/mL' }, conditions: { label: 'demo only' }, limitations: ['Synthetic values; domain column mapping was not confirmed and no cross-experiment summary was calculated.'] },
    'demo-u-case': { evidence_id: 'demo-e-database', evidence_unit_id: 'demo-u-case', source_kind: 'database', demo: true, source_ref: { table: 'sigs', record_id: 1 }, source_locators: [{ table: 'sigs', record_id: 1, field: 'phenotype' }], result: 'Placeholder for a conditional positive result; not the actual content of this database row.', conditions: { dose: '20 µg/mL', duration: '48 h', endpoint: 'synthetic endpoint' }, parameters: { execution: 'fixture only; no query executed' }, limitations: ['Record 1 only demonstrates the reference format; existence, access, and positive-effect basis were not verified.'] },
  }
  const report = {
    schema_version: 'rna-analysis-report/1', report_id: 'fixture-report', status: 'completed', demo: true,
    overview: { scope_summary: 'Synthetic demo: text, experiment, table, and database reference; no real paper or model was used.', material_ids: selection.material_ids, request_ids: selection.request_ids, conclusions: [{ statement: 'Demonstrates condition matching and evidence links; this is not a research conclusion.', evidence_unit_ids: ['demo-u-text', 'demo-u-table'] }], unresolved_questions: ['The actual positive-effect basis and its relationship to the entered experiment have not been verified.'] },
    positive_references: [{ id: 'demo-reference', title: 'Synthetic reference placeholder', source_kind: 'database', source_ref: { table: 'sigs', record_id: 1 }, confirmation_status: 'Pending verification (synthetic demo)', positive_basis: 'Demo result placeholder; no real positive effect has been established.', conditions: evidence_index['demo-u-case'].conditions, result: evidence_index['demo-u-case'].result, comparison: 'Demonstrates comparison of condition fields only.', key_differences: ['The demo doses differ and cannot be directly compared for efficacy.'], evidence_unit_ids: ['demo-u-case', 'demo-u-table'] }],
    findings: [{ id: 'demo-finding', statement: 'The synthetic table and synthetic reference have different dose labels.', claim_type: 'reported_result', domains: ['efficacy'], material_ids: ['demo-table', 'demo-case'], request_ids: ['demo-request'], evidence_unit_ids: ['demo-u-table', 'demo-u-case'], conditions: ['Applies only to this synthetic interface example.'], limitations: ['This is not an experimental finding and cannot support an efficacy inference.'] }],
    implications: [{ id: 'demo-implication', statement: 'If a real record becomes available, first verify the dose, duration, and endpoint.', finding_ids: ['demo-finding'], unresolved_issue: 'Comparability has not been established.', suggested_method: 'Review of original experimental conditions (not performed)', discriminating_outcomes: ['Results under the same conditions may be compared within a defined scope; different conditions should remain separate.'], evidence_unit_ids: ['demo-u-table', 'demo-u-case'] }],
    methods_and_limits: { executed_methods: [], suggested_methods: ['Verify original records', 'Sequence comparison with explicit parameters (not performed)'], search_scope: 'No database or literature search was run; only a synthetic fixture was loaded.', limitations: ['No model, Reader, sequence calculation, or database request was run.', 'Does not support positive-effect prediction, probability of success, cross-species efficacy, or off-target conclusions.'] },
    evidence_index,
    network: {
      nodes: [
        { id: 'demo-n-input', kind: 'input', label: 'Synthetic input table', is_anchor: true, evidence_unit_ids: ['demo-u-table'] },
        { id: 'demo-n-case', kind: 'positive_case', label: 'Synthetic reference (unverified)', is_anchor: false, evidence_unit_ids: ['demo-u-case'] },
        { id: 'demo-n-experiment', kind: 'input', label: 'Synthetic experiment (user entered)', is_anchor: true, evidence_unit_ids: ['demo-u-experiment'] },
      ],
      edges: [
        { id: 'demo-g-condition', source: 'demo-n-input', target: 'demo-n-case', relation: 'Synthetic dose labels differ', claim_type: 'reported_result', evidence_unit_ids: ['demo-u-table', 'demo-u-case'] },
        { id: 'demo-g-hypothesis', source: 'demo-n-experiment', target: 'demo-n-case', relation: 'Illustrative testable hypothesis (not aligned)', claim_type: 'hypothesis', evidence_unit_ids: ['demo-u-experiment', 'demo-u-case'] },
      ],
    },
  }
  // Isolate the historical snapshot from later workspace edits, including nested cells.
  const clone = (value) => JSON.parse(JSON.stringify(value))
  return {
    workspace: { id: 'fixture-workspace', title: 'Synthetic demo workbench', revision: 1, state: { schema_version: 'ai-workspace/1', materials, requests, selection }, reports: [{ id: 'fixture-report', status: 'completed', title: 'Synthetic demo report' }] },
    artifact: { id: 'fixture-report', status: 'completed', input_snapshot: clone({ ...selection, question, materials, requests }), report: clone(report) },
  }
}
