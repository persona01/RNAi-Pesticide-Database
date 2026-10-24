import { readFileSync } from 'node:fs'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { compileScript, compileTemplate, parse } from '@vue/compiler-sfc'
import * as Vue from 'vue'
import * as adapter from '../../src/components/DataAssociation/evidenceNetworkAdapter.js'

const source = readFileSync(new URL('../../src/components/DataAssociation/EvidenceNetwork.vue', import.meta.url), 'utf8')
const { descriptor } = parse(source)
const compiled = compileScript(descriptor, { id: 'evidence-network-test' })
const script = compiled.content
  .replace(/import \{([^}]+)\} from 'vue'/, 'const {$1} = Vue')
  .replace(/import \{ use \} from 'echarts\/core'/, 'const use = () => {}')
  .replace(/import \{ GraphChart \} from 'echarts\/charts'/, 'const GraphChart = {}')
  .replace(/import \{ TooltipComponent \} from 'echarts\/components'/, 'const TooltipComponent = {}')
  .replace(/import \{ CanvasRenderer \} from 'echarts\/renderers'/, 'const CanvasRenderer = {}')
  .replace(/import VChart from 'vue-echarts'/, 'const VChart = {}')
  .replace(/import EvidenceValue from '[^']+'/, 'const EvidenceValue = {}')
  .replace(/import \{([^}]+)\} from '\.\/evidenceNetworkAdapter.js'/, 'const {$1} = adapter')
  .replace('export default', 'return')
let errorHook
const component = new Function('Vue', 'adapter', script)({ ...Vue, onErrorCaptured: (callback) => { errorHook = callback } }, adapter)
const scopes = []
function setup() {
  const artifact = JSON.parse(readFileSync(new URL('../fixtures/workbench_report/artifact.json', import.meta.url), 'utf8'))
  const props = Vue.reactive({ view: artifact, selectedIds: [], reportId: '' })
  const emit = vi.fn()
  const scope = Vue.effectScope()
  scopes.push(scope)
  const state = scope.run(() => component.setup(props, { expose() {}, emit }))
  return { state, props, emit }
}
afterEach(() => { scopes.splice(0).forEach((scope) => scope.stop()); vi.unstubAllGlobals() })

describe('EvidenceNetwork component interactions', () => {
  it('compiles accessible controls, relation list and empty state', () => {
    expect(compileTemplate({ source: descriptor.template.content, filename: 'EvidenceNetwork.vue', id: 'test', compilerOptions: { bindingMetadata: compiled.bindings } }).errors).toEqual([])
    expect(source).toContain('aria-label="Network controls"')
    expect(source).toContain('class="network-mobile-list"')
    expect(source).toContain('No source-backed relations are available for this report.')
  })

  it('emits node/edge identity and evidence only, then responds to parent selection', () => {
    const { state, props, emit } = setup()
    const node = state.graph.value.nodes[0]
    const edge = state.graph.value.edges[0]
    state.selectGraphItem({ dataType: 'node', data: { id: node.id } })
    expect(emit.mock.calls).toEqual([['select-evidence', node.evidence_unit_ids]])
    expect(state.focusedNodeId.value).toBe(node.id)
    emit.mockClear()
    state.selectGraphItem({ dataType: 'edge', data: { id: edge.id } })
    expect(emit.mock.calls).toEqual([['select-evidence', edge.evidence_unit_ids]])
    expect(state.focusedNodeId.value).toBe('')
    props.selectedIds = edge.evidence_unit_ids
    expect(state.highlighted(edge)).toBe(true)
    expect(state.option.value.series[0].links[0].lineStyle.width).toBe(3)
    state.selectGraphItem({ dataType: 'edge', data: { id: 'absent' } })
    expect(emit).toHaveBeenCalledTimes(1)
    expect(component.emits).toEqual(['select-evidence'])
  })

  it('clears focus and selected evidence when showing all, and fits without moving nodes', () => {
    const { state, emit } = setup()
    state.selectNode(state.graph.value.nodes[0])
    state.fitNetwork()
    expect(state.layout.value.zoom).toBe(1)
    expect(state.focusedNodeId.value).not.toBe('')
    state.showAll()
    expect(state.focusedNodeId.value).toBe('')
    expect(emit).toHaveBeenLastCalledWith('select-evidence', [])
  })

  it('saves dragged coordinates, fixes/resets layout and isolates changed report IDs without changing facts', () => {
    const values = new Map()
    vi.stubGlobal('localStorage', { getItem: (k) => values.get(k), setItem: (k, v) => values.set(k, v), removeItem: (k) => values.delete(k) })
    const { state, props, emit } = setup()
    const before = JSON.stringify(props.view)
    const id = state.graph.value.nodes[0].id
    state.chart.value = { chart: { getModel: () => ({ getSeriesByIndex: () => ({ getData: () => ({ count: () => 1, getId: () => id, getItemLayout: () => [120, 90] }) }) }), getOption: () => ({ series: [{ center: [300, 200], zoom: 2 }] }) } }
    state.rememberLayout()
    state.toggleFixed()
    expect(state.option.value.series[0].data[0]).toMatchObject({ x: 120, y: 90, fixed: true, draggable: false })
    expect(adapter.loadNetworkLayout(globalThis.localStorage, 'fixture-report-c').positions[id]).toEqual([120, 90])
    expect(JSON.stringify(props.view)).toBe(before)
    expect(emit).not.toHaveBeenCalled()
    state.showHypotheses.value = true
    props.view.report.report_id = 'another-report'
    expect(state.layout.value).toEqual(adapter.emptyLayout())
    expect(state.showHypotheses.value).toBe(false)
    props.view.report.report_id = 'fixture-report-c'
    expect(state.layout.value.fixed).toBe(true)
    state.resetLayout()
    expect(state.layout.value).toEqual(adapter.emptyLayout())
    expect(adapter.loadNetworkLayout(globalThis.localStorage, 'fixture-report-c')).toEqual(adapter.emptyLayout())
  })

  it('retains evidence list when chart rendering fails', () => {
    const { state } = setup()
    expect(errorHook(Error('canvas unavailable'))).toBe(false)
    expect(state.graphError.value).toBe(true)
    expect(state.graph.value.entries).toHaveLength(3)
    state.resetLayout()
    expect(state.graphError.value).toBe(false)
  })
})
