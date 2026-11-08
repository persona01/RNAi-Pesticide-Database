import { readFileSync } from 'node:fs'
import { describe, expect, it } from 'vitest'
import * as adapter from '../../src/components/DataAssociation/evidenceNetworkAdapter.js'
import { init, use } from 'echarts/core'
import { GraphChart } from 'echarts/charts'
import { SVGRenderer } from 'echarts/renderers'
import { TooltipComponent } from 'echarts/components'

const fixture = () => JSON.parse(readFileSync(new URL('../fixtures/workbench_report/artifact.json', import.meta.url), 'utf8'))
const memory = () => {
  const values = new Map()
  return { getItem: (key) => values.get(key), setItem: (key, value) => values.set(key, value), removeItem: (key) => values.delete(key) }
}

describe('evidence network contract and layout', () => {
  it('consumes each supported evidence index shape without changing the backend artifact', () => {
    const artifact = fixture()
    const before = JSON.stringify(artifact)
    for (const view of [artifact, { network: artifact.network, evidence_index: artifact.evidence }, { network: artifact.network, evidence: artifact.evidence }, { network: artifact.network, evidence: Object.values(artifact.evidence) }]) {
      const graph = adapter.adaptEvidenceNetwork(view)
      expect(graph.nodes).toHaveLength(4)
      expect(graph.edges).toHaveLength(2)
      expect(graph.entries).toHaveLength(3)
      expect(graph.warnings).toEqual([])
    }
    expect(adapter.adaptEvidenceNetwork({ ...artifact, report: { evidence_index: {} } }).edges).toEqual([])
    expect(JSON.stringify(artifact)).toBe(before)
  })

  it('omits malformed, unsupported and duplicate edges, leaving all evidence accessible', () => {
    const artifact = fixture()
    const edge = artifact.network.edges[0]
    artifact.network.edges.push(null, edge, { ...edge, id: 'dangling', target: 'absent' }, { ...edge, id: 'no-source', evidence_unit_ids: [] }, { ...edge, id: 'bad-source', evidence_unit_ids: ['absent'] }, { ...edge, id: 'untyped', claim_type: 'related' })
    artifact.network.nodes.push(null, artifact.network.nodes[0])
    const graph = adapter.adaptEvidenceNetwork(artifact)
    expect(graph.edges).toHaveLength(2)
    expect(graph.nodes).toHaveLength(4)
    expect(graph.entries).toHaveLength(3)
    expect(graph.warnings).toHaveLength(8)
    expect(adapter.adaptEvidenceNetwork({ ...artifact, network: { nodes: 'bad', edges: {} } }).entries).toHaveLength(3)
    expect(adapter.adaptEvidenceNetwork(null).nodes).toEqual([])
  })

  it('hides hypotheses until explicitly enabled and preserves relation style under selection', () => {
    const artifact = fixture()
    artifact.network.edges.push({ ...artifact.network.edges[0], id: 'hypothesis', claim_type: 'hypothesis' })
    expect(adapter.adaptEvidenceNetwork(artifact).hiddenHypotheses).toBe(1)
    const graph = adapter.adaptEvidenceNetwork(artifact, { showHypotheses: true })
    const selected = artifact.network.edges[0].evidence_unit_ids
    const series = adapter.buildNetworkOption(graph, selected).series[0]
    expect(series).toMatchObject({ type: 'graph', layout: 'none', draggable: true, roam: true })
    expect(series.links.map((edge) => edge.lineStyle.type).sort()).toEqual(['dashed', 'dotted', 'solid'])
    const selectedEdge = series.links.find((edge) => edge.evidence_unit_ids.includes(selected[0]))
    expect(selectedEdge.lineStyle).toMatchObject({ width: 3, color: '#087f72' })
    const selectedNode = series.data.slice(0, graph.nodes.length).find((node) => node.evidence_unit_ids.includes(selected[0]))
    expect(selectedNode.itemStyle).toMatchObject({ color: '#e7f7f2', borderColor: '#087f72' })
    expect(series.data.slice(0, graph.nodes.length).map((node) => node.symbol)).toEqual(['roundRect', 'roundRect', 'roundRect', 'roundRect'])
    expect(series.data.slice(-2).every((node) => node.isLayoutAnchor && node.symbolSize === 0)).toBe(true)
    expect(adapter.buildNetworkOption(graph).series[0].links[0].lineStyle.width).toBe(1.5)
    const focused = adapter.buildNetworkOption(graph, [], {}, graph.nodes[0].id).series[0]
    const unrelated = focused.links.filter((edge) => edge.source !== graph.nodes[0].id && edge.target !== graph.nodes[0].id)
    expect(unrelated.length).toBeGreaterThan(0)
    expect(unrelated.every((edge) => edge.lineStyle.opacity === 0.1)).toBe(true)
    expect(adapter.networkCanvasHeight(graph)).toBeGreaterThanOrEqual(620)
    const tooltip = adapter.buildNetworkOption(graph).tooltip.formatter
    expect(tooltip({ dataType: 'node', data: { name: '<paper>' } })).toBe('&lt;paper&gt;')
  })

  it('offers only unambiguous explicitly database-located comparison sources', () => {
    const entry = Object.values(fixture().evidence)[1]
    expect(adapter.databaseComparisonSource(entry)).toEqual({ table: 'sigs', row_id: 'fixture-1' })
    expect(adapter.databaseComparisonSource({ content: entry.content })).toEqual({ table: 'sigs', row_id: 'fixture-1' })
    expect(adapter.databaseComparisonSource({ source_kind: 'database', source_ref: { table: 'sigs', row_id: 1 } })).toEqual({ table: 'sigs', row_id: 1 })
    expect(adapter.databaseComparisonSource({ ...entry, source_kind: 'reader' })).toBe(null)
    expect(adapter.databaseComparisonSource({ source_kind: 'database', subject_ref: entry.subject_ref })).toBe(null)
    expect(adapter.databaseComparisonSource({ ...entry, source_locators: [{ source_table: 'other', row_id: 1 }] })).toBe(null)
  })

  it('isolates, validates and resets report layouts; handles denied storage', () => {
    const storage = memory()
    const saved = { positions: { n1: [100, 200], bad: ['x', null] }, fixed: true, pinnedIds: ['n1'], center: [1, 2], zoom: 2 }
    expect(adapter.saveNetworkLayout(storage, 'r1', saved)).toBe(true)
    expect(adapter.loadNetworkLayout(storage, 'r1')).toEqual({ ...saved, positions: { n1: [100, 200] } })
    expect(adapter.loadNetworkLayout(storage, 'r2')).toEqual(adapter.emptyLayout())
    adapter.removeNetworkLayout(storage, 'r1')
    expect(adapter.loadNetworkLayout(storage, 'r1')).toEqual(adapter.emptyLayout())
    expect(adapter.loadNetworkLayout({ getItem: () => '{broken' }, 'r1')).toEqual(adapter.emptyLayout())
    const denied = { getItem() { throw Error('denied') }, setItem() { throw Error('denied') }, removeItem() { throw Error('denied') } }
    expect(adapter.loadNetworkLayout(denied, 'r1')).toEqual(adapter.emptyLayout())
    expect(adapter.saveNetworkLayout(denied, 'r1', saved)).toBe(false)
    expect(adapter.removeNetworkLayout(denied, 'r1')).toBe(false)
    expect(adapter.saveNetworkLayout(storage, '', saved)).toBe(false)
  })

  it('groups nodes by entity type instead of one research-object lane', () => {
    const node = (id, kind, label, type) => ({
      id, kind, label, evidence_unit_ids: ['u'],
      object_ref: { object_type: type, object_id: id },
    })
    const graph = {
      nodes: [
        node('m', 'input', 'Input', 'material'),
        node('v', 'object', 'Variant 1', 'evidence_variant'),
        node('g', 'object', 'GeneA', 'gene'),
        node('t', 'object', 'ncbi_taxonomy:10090', 'taxon'),
      ],
      edges: [],
    }
    expect(adapter.graphLanes(graph).map((lane) => lane.id)).toEqual(['input', 'paper', 'entity'])
    const series = adapter.buildNetworkOption(graph).series[0]
    const data = series.data.slice(0, graph.nodes.length)
    expect(data.map((item) => item.entityType)).toEqual(['material', 'evidence_variant', 'gene', 'taxon'])
    expect(data[0].label.formatter).toBe('{kind|Material}\n{title|Input}')
    expect(data[2].label.formatter).toBe('{kind|Gene}\n{title|GeneA}')
    // Lanes spread left to right: input, paper, entity.
    expect(data[1].x).toBeGreaterThan(data[0].x)
    expect(data[2].x).toBeGreaterThan(data[1].x)
    expect(adapter.networkCanvasHeight(graph)).toBeGreaterThanOrEqual(620)
  })

  it('marks an unresolved entity with a dashed border and keeps kind fallback', () => {
    const resolved = { id: 'g', kind: 'object', label: 'GeneA', evidence_unit_ids: ['u'],
      object_ref: { object_type: 'gene', object_id: 'g' } }
    const unresolved = { id: 'u', kind: 'object', label: 'unknown gene', evidence_unit_ids: ['u'],
      object_ref: { object_type: 'unresolved_gene', object_id: 'u' } }
    const series = adapter.buildNetworkOption({ nodes: [resolved, unresolved], edges: [] }).series[0]
    expect(series.data[0].itemStyle.borderType).toBe('solid')
    expect(series.data[1].itemStyle.borderType).toBe('dashed')
    expect(series.data[1].label.formatter).toBe('{kind|Unresolved gene}\n{title|unknown gene}')
    // A node without object_ref still renders through its report role.
    const legacy = adapter.buildNetworkOption({ nodes: [{ id: 'x', kind: 'input', label: 'x', evidence_unit_ids: ['u'] }], edges: [] }).series[0]
    expect(legacy.data[0].entityType).toBe('input')
  })

  it('renders the ECharts evidence graph, captures positions and restores fixed coordinates', () => {
    use([GraphChart, SVGRenderer, TooltipComponent])
    const artifact = fixture()
    const before = JSON.stringify(artifact)
    const graph = adapter.adaptEvidenceNetwork(artifact)
    const chart = init(null, null, { renderer: 'svg', ssr: true, width: 760, height: 480 })
    try {
      chart.setOption(adapter.buildNetworkOption(graph))
      expect(chart.renderToSVGString()).toContain('<svg')
      const layout = adapter.captureNetworkLayout(chart, graph.nodes)
      expect(Object.keys(layout.positions)).toHaveLength(4)
      layout.positions[graph.nodes[0].id] = [150, 160]
      layout.fixed = true
      chart.setOption(adapter.buildNetworkOption(graph, [], layout), { notMerge: true })
      expect(adapter.captureNetworkLayout(chart, graph.nodes).positions[graph.nodes[0].id]).toEqual([150, 160])
      expect(chart.getOption().series[0].draggable).toBe(false)
      expect(JSON.stringify(artifact)).toBe(before)
    } finally { chart.dispose() }
  })
})
