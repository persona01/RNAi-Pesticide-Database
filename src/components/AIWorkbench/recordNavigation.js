const tables = new Set(['sigs', 'higs', 'migs', 'vigs', 'others'])

// Use stable source references, never display labels, to construct record links.
export function networkRecordLocation(node, { workspaceId, reportId, materials = [] } = {}) {
  if (node?.kind === 'database') {
    const { table, row_id: rowId } = node.database_ref || {}
    if (!tables.has(table) || !/^[1-9]\d*$/.test(String(rowId))) return null
    return { name: `${table}-detail`, params: { key: String(rowId) } }
  }
  if (node?.kind !== 'paper' || !workspaceId) return null
  const source = node.source_ref || {}
  if (!source.object_id) return null
  const papers = materials.filter((material) => material.kind === 'paper')
  const matches = source.material_id
    ? papers.filter((material) => material.id === source.material_id)
    : source.submission_id != null
      ? papers.filter((material) => String(material.source?.submission_id) === String(source.submission_id)) : []
  if (matches.length !== 1) return null
  return { name: 'ai-workbench', query: {
    workspace: workspaceId, ...(reportId ? { report: reportId } : {}),
    tab: 'extraction', material: matches[0].id, record: String(source.object_id),
  } }
}

export function extractionRecordMatches(row, recordId) {
  return !!recordId && [row.evidence_variant_id, row.projection_id, row.entry_id]
    .some((id) => id != null && String(id) === String(recordId))
}

export function normalizeWorkbenchTab(tab) {
  return tab === 'association' ? 'report' : ['extraction', 'report'].includes(tab) ? tab : null
}
