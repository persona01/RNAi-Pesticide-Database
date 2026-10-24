const object = (v) => v !== null && typeof v === 'object' && !Array.isArray(v)
const list = (v) => (Array.isArray(v) ? v : [])
const idString = (v) => typeof v === 'string' && v.trim().length > 0
const ids = (v) => [...new Set(list(v).filter(idString))]
export const isHypothesis = (item) =>
  ['hypothesis', 'conditional_hypothesis', 'design_hypothesis'].includes(item?.claim_type)
export const hasSelectedEvidence = (item, selectedIds = []) =>
  list(item?.evidence_unit_ids).some((id) => selectedIds.includes(id))

// An explicitly supplied (even empty) report index is authoritative.
export function adaptEvidenceNetwork(
  view = {},
  {
    showHypotheses = false,
    strictReport = !!(view?.report || view?.report_id || view?.evidence_index),
  } = {},
) {
  const raw =
    view?.report?.evidence_index ??
    view?.evidence_index ??
    view?.evidence ??
    view?.evidence_units ??
    {}
  const pairs = Array.isArray(raw)
    ? raw.map((entry) => [entry?.evidence_unit_id, entry])
    : object(raw)
      ? Object.entries(raw)
      : []
  const evidence = new Map(
    pairs
      .filter(
        ([id, entry]) =>
          idString(id) &&
          object(entry) &&
          (!entry.evidence_unit_id || entry.evidence_unit_id === id),
      )
      .map(([id, entry]) => [id, { ...entry, evidence_unit_id: id }]),
  )
  const warnings = []
  const network = view?.network ?? {}
  const nodes = new Map()
  for (const node of list(network.nodes)) {
    if (!object(node) || !idString(node.id) || nodes.has(node.id)) {
      warnings.push('Invalid or duplicate node omitted.')
      continue
    }
    const supported = ids(node.evidence_unit_ids).filter((id) => evidence.has(id))
    if (supported.length !== list(node.evidence_unit_ids).length)
      warnings.push('Invalid node evidence references omitted.')
    nodes.set(node.id, {
      ...node,
      label: idString(node.label) ? node.label : node.id,
      evidence_unit_ids: supported,
    })
  }
  const edges = []
  const edgeIds = new Set()
  let hiddenHypotheses = 0
  for (const edge of list(network.edges)) {
    const refs = ids(edge?.evidence_unit_ids)
    // Historical data-association edges predate claim_type. Preserve their
    // supplied relation without upgrading it to a reported scientific result.
    const legacyUntyped = !strictReport && edge?.claim_type == null
    if (
      !object(edge) ||
      !idString(edge.id) ||
      edgeIds.has(edge.id) ||
      !nodes.has(edge.source) ||
      !nodes.has(edge.target) ||
      !idString(edge.relation) ||
      !refs.length ||
      refs.some((id) => !evidence.has(id)) ||
      (!legacyUntyped &&
        ![
          'reported_result',
          'computed_relation',
          'hypothesis',
          'conditional_hypothesis',
          'design_hypothesis',
        ].includes(edge.claim_type))
    ) {
      warnings.push('Invalid endpoint, relationship or evidence reference: edge omitted.')
      continue
    }
    edgeIds.add(edge.id)
    if (isHypothesis(edge) && !showHypotheses) {
      hiddenHypotheses++
      continue
    }
    if (legacyUntyped)
      warnings.push(
        'Legacy relationship has no claim type; retained as an unclassified record link.',
      )
    edges.push({ ...edge, evidence_unit_ids: refs })
  }
  if (
    (network.nodes != null && !Array.isArray(network.nodes)) ||
    (network.edges != null && !Array.isArray(network.edges))
  )
    warnings.push('Malformed network; evidence remains available below.')
  return {
    nodes: [...nodes.values()],
    edges,
    entries: [...evidence.values()],
    warnings,
    hiddenHypotheses,
    truncated: network.truncated === true,
  }
}

// Parent A owns source access checks and material selection.
export function databaseComparisonSource(entry) {
  if ((entry?.source_kind ?? entry?.content?.source_kind) !== 'database') return null
  const candidates = [
    ...list(entry?.source_locators),
    ...list(entry?.content?.source_locators),
    entry?.source_ref,
  ]
  const sources = candidates.filter(
    (source) =>
      object(source) &&
      idString(source.table ?? source.source_table) &&
      (idString(source.row_id) || (Number.isSafeInteger(source.row_id) && source.row_id >= 0)),
  )
  const unique = new Map(
    sources.map((source) => [
      `${source.table ?? source.source_table}:${source.row_id}`,
      { table: source.table ?? source.source_table, row_id: source.row_id },
    ]),
  )
  return unique.size === 1 ? [...unique.values()][0] : null
}

const nodeKinds = {
  input: { title: 'INPUT MATERIAL', color: '#146f68', fill: '#f3faf8' },
  object: { title: 'RESEARCH OBJECT', color: '#426b91', fill: '#f4f8fc' },
  positive_case: { title: 'DATABASE CASE', color: '#a66224', fill: '#fff8f0' },
}

function shortLabel(label, limit = 42) {
  const characters = [...String(label ?? '').replace(/[{}]/g, (character) => character === '{' ? '(' : ')')]
  if (characters.length <= limit) return characters.join('')
  return `${characters.slice(0, limit - 1).join('')}…`
}

function escapeHtml(value) {
  return String(value ?? '').replace(/[&<>"']/g, (character) => ({
    '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;',
  })[character])
}

export function networkCanvasHeight(graph) {
  const largestGroup = Math.max(1, ...Object.keys(nodeKinds).map((kind) =>
    graph.nodes.filter((node) => node.kind === kind).length))
  return Math.max(620, largestGroup * 150 + 170)
}

export function buildNetworkOption(graph, selectedIds = [], layout = {}, focusedNodeId = '') {
  const columns = { input: 90, object: 350, positive_case: 610 }
  const positions = new Map()
  const height = networkCanvasHeight(graph)
  for (const kind of Object.keys(columns)) {
    const group = graph.nodes.filter((node) => node.kind === kind).sort((a, b) => a.label.localeCompare(b.label, 'zh-CN'))
    group.forEach((node, index) => {
      const saved = layout.positions?.[node.id]
      const y = height / 2 + (index - (group.length - 1) / 2) * 150
      positions.set(node.id, validPosition(saved) ? saved : [columns[kind], y])
    })
  }
  const usedIds = new Set(graph.nodes.map((node) => node.id))
  const anchors = [0, 1].map((corner) => {
    let id = `__network_canvas_corner_${corner}__`
    while (usedIds.has(id)) id += '_'
    usedIds.add(id)
    return {
      id, name: '', x: corner * 700, y: corner * height,
      symbolSize: 0, label: { show: false }, itemStyle: { opacity: 0 },
      tooltip: { show: false }, silent: true, isLayoutAnchor: true,
    }
  })
  const relatedEdges = new Set(graph.edges.filter((edge) =>
    edge.source === focusedNodeId || edge.target === focusedNodeId).map((edge) => edge.id))
  const relatedNodes = new Set([focusedNodeId])
  graph.edges.forEach((edge) => {
    if (relatedEdges.has(edge.id)) {
      relatedNodes.add(edge.source)
      relatedNodes.add(edge.target)
    }
  })
  return {
    animationDuration: 260,
    animationDurationUpdate: 220,
    tooltip: {
      formatter: (params) => params.dataType === 'edge'
        ? `${escapeHtml(params.data.relation)}<br/>${params.data.claim_type === 'reported_result' ? 'Reported result' : params.data.claim_type === 'computed_relation' ? 'Computed relation' : isHypothesis(params.data) ? 'Testable hypothesis' : 'Unclassified relation'}`
        : escapeHtml(params.data.name),
      backgroundColor: '#17343c',
      borderWidth: 0,
      textStyle: { color: '#fff', lineHeight: 21, fontSize: 12 },
    },
    series: [
      {
        id: 'evidence-network',
        type: 'graph',
        layout: 'none',
        left: 124,
        right: 124,
        top: 72,
        bottom: 72,
        draggable: !layout.fixed,
        roam: true,
        center: layout.center,
        zoom: layout.zoom ?? 1,
        scaleLimit: { min: 0.2, max: 5 },
        label: { show: true, position: 'inside' },
        edgeLabel: { show: false },
        edgeSymbol: ['none', 'none'],
        emphasis: { focus: 'adjacency', lineStyle: { opacity: 1 }, edgeLabel: { show: true, fontSize: 10 } },
        data: [...graph.nodes.map((node) => {
          const position = positions.get(node.id)
          const kind = nodeKinds[node.kind] ?? nodeKinds.object
          const selected = hasSelectedEvidence(node, selectedIds)
          const faded = !!focusedNodeId && !relatedNodes.has(node.id)
          return {
            id: node.id,
            name: node.label,
            evidence_unit_ids: [...node.evidence_unit_ids],
            ...(validPosition(position) ? { x: position[0], y: position[1] } : {}),
            fixed: !!layout.fixed || list(layout.pinnedIds).includes(node.id),
            draggable: !layout.fixed,
            symbol: 'roundRect',
            symbolSize: [224, 82],
            label: {
              formatter: `{kind|${kind.title}}\n{title|${shortLabel(node.label)}}`,
              rich: {
                kind: { color: kind.color, fontSize: 10, fontWeight: 700, lineHeight: 19, width: 158, align: 'left' },
                title: { color: '#193444', fontSize: 13, fontWeight: 600, lineHeight: 18, width: 158, align: 'left', overflow: 'break' },
              },
            },
            itemStyle: {
              color: selected ? '#e7f7f2' : kind.fill,
              borderColor: selected ? '#087f72' : node.is_anchor ? '#cf862e' : kind.color,
              borderWidth: selected || node.is_anchor ? 3 : 1.5,
              opacity: faded ? 0.27 : 1,
              shadowBlur: faded ? 0 : selected ? 20 : 9,
              shadowOffsetY: selected ? 5 : 3,
              shadowColor: 'rgba(28, 64, 75, .14)',
            },
          }
        }), ...anchors],
        links: graph.edges.map((edge) => ({
          id: edge.id,
          source: edge.source,
          target: edge.target,
          relation: edge.relation,
          claim_type: edge.claim_type,
          evidence_unit_ids: [...edge.evidence_unit_ids],
          lineStyle: {
            color: hasSelectedEvidence(edge, selectedIds) ? '#087f72' : isHypothesis(edge) ? '#9472aa' : '#8da3ae',
            width: hasSelectedEvidence(edge, selectedIds) ? 3 : 1.5,
            opacity: focusedNodeId && !relatedEdges.has(edge.id) ? 0.1 : 0.68,
            type: isHypothesis(edge)
              ? 'dotted'
              : edge.claim_type === 'computed_relation'
                ? 'dashed'
                : 'solid',
            curveness: 0.08,
          },
        })),
      },
    ],
  }
}

const validPosition = (p) => Array.isArray(p) && p.length === 2 && p.every(Number.isFinite)
const layoutKey = (reportId) => `workbench:evidence-layout:v4:${encodeURIComponent(reportId)}`
export const emptyLayout = () => ({ positions: {}, fixed: false, pinnedIds: [] })
export function loadNetworkLayout(storage, reportId) {
  if (!reportId) return emptyLayout()
  try {
    const saved = JSON.parse(storage?.getItem(layoutKey(reportId)) ?? 'null')
    if (!object(saved)) return emptyLayout()
    return {
      positions: Object.fromEntries(
        Object.entries(object(saved.positions) ? saved.positions : {}).filter(([, position]) =>
          validPosition(position),
        ),
      ),
      fixed: saved.fixed === true,
      pinnedIds: ids(saved.pinnedIds).filter((id) => validPosition(saved.positions?.[id])),
      ...(validPosition(saved.center) ? { center: saved.center } : {}),
      ...(Number.isFinite(saved.zoom) && saved.zoom >= 0.2 && saved.zoom <= 5
        ? { zoom: saved.zoom }
        : {}),
    }
  } catch {
    return emptyLayout()
  }
}
export function saveNetworkLayout(storage, reportId, layout) {
  if (!reportId) return false
  try {
    storage.setItem(layoutKey(reportId), JSON.stringify(layout))
    return true
  } catch {
    return false
  }
}
export function removeNetworkLayout(storage, reportId) {
  if (!reportId) return true
  try {
    storage.removeItem(layoutKey(reportId))
    return true
  } catch {
    return false
  }
}

// Force positions live in series data, not getOption().data.x/y.
export function captureNetworkLayout(instance, nodes, previous = emptyLayout()) {
  const data = instance?.getModel()?.getSeriesByIndex(0)?.getData()
  const positions = { ...previous.positions }
  if (data)
    for (let i = 0; i < data.count(); i++) {
      const id = data.getId(i)
      const position = data.getItemLayout(i)
      if (nodes.some((node) => node.id === id) && validPosition(position))
        positions[id] = [...position]
    }
  const series = instance?.getOption()?.series?.[0]
  return {
    ...previous,
    positions,
    ...(validPosition(series?.center) ? { center: [...series.center] } : {}),
    ...(Number.isFinite(series?.zoom) ? { zoom: series.zoom } : {}),
  }
}

// ZRender drag events identify a graphic element (often a child of the symbol),
// not an ECharts node ID. Resolve it from the current rendered series only.
export function draggedNetworkNode(instance, target) {
  const data = instance?.getModel()?.getSeriesByIndex(0)?.getData()
  if (!data || !target) return null
  for (let element = target; element; element = element.parent) {
    for (let i = 0; i < data.count(); i++) {
      if (data.getItemGraphicEl(i) === element) return data.getId(i)
    }
  }
  return null
}

export function pinDraggedNetworkNode(instance, nodeId) {
  const series = instance?.getModel()?.getSeriesByIndex(0)
  const data = series?.getData()
  if (!data) return false
  for (let i = 0; i < data.count(); i++) {
    if (data.getId(i) !== nodeId) continue
    // GraphView's element dragend calls setUnfixed before ZRender dispatches
    // its global dragend. Re-pin immediately, before the next force step;
    // the subsequent option update persists fixed:true across re-renders.
    series.forceLayout?.setFixed(i)
    return true
  }
  return false
}
