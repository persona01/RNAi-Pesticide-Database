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
    expect(series.links.map((edge) => edge.lineStyle.type)).toEqual(['solid', 'dashed', 'dotted'])
    expect(series.links[0].lineStyle).toMatchObject({ width: 3, color: '#087f72' })
    expect(series.data[0].itemStyle).toMatchObject({ color: '#e7f7f2', borderColor: '#087f72' })
    expect(series.data.slice(0, graph.nodes.length).map((node) => node.symbol)).toEqual(['roundRect', 'roundRect', 'roundRect', 'roundRect'])
    expect(series.data.slice(-2).every((node) => node.isLayoutAnchor && node.symbolSize === 0)).toBe(true)
    expect(adapter.buildNetworkOption(graph).series[0].links[0].lineStyle.width).toBe(1.5)
    expect(adapter.buildNetworkOption(graph, [], {}, graph.nodes[0].id).series[0].links[1].lineStyle.opacity).toBe(0.1)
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
