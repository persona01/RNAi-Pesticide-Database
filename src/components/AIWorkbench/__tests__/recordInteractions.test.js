import { readFileSync } from 'node:fs'
import { describe, expect, it, vi } from 'vitest'
import { compileScript, compileTemplate, parse } from '@vue/compiler-sfc'
import * as Vue from 'vue'
import { extractionRecordMatches } from '../recordNavigation.js'
import { getAIReaderDisplayModel } from '../../AIArticleSearch/aiReaderResultAdapter.js'

function compile(file, imports) {
  const { descriptor } = parse(readFileSync(new URL(file, import.meta.url), 'utf8'))
  const compiled = compileScript(descriptor, { id: file })
  expect(compileTemplate({ source: descriptor.template.content, filename: file, id: file,
    compilerOptions: { bindingMetadata: compiled.bindings } }).errors).toEqual([])
  const script = compiled.content.replace(/^import (.+) from ['"]([^'"]+)['"]/gm, (_, names, path) =>
    `const ${names.replace(/\bas\b/g, ':')} = imports[${JSON.stringify(path)}]`)
    .replace('export default', 'return')
  return new Function('imports', script)({ vue: Vue, ...imports })
}

const network = { nodes: [
  { id: 'paper', label: 'Paper record 1', kind: 'paper' },
  { id: 'database', label: 'SIGS 42', kind: 'database' },
], edges: [], content_hash: 'test' }
const Graph = compile('../../DataAssociation/MatchOverviewNetwork.vue', {
  'echarts/core': { use() {} }, 'echarts/charts': { GraphChart: {} },
  'echarts/components': { TooltipComponent: {} }, 'echarts/renderers': { CanvasRenderer: {} },
  'vue-echarts': {}, './matchNetworkAdapter.js': { buildMatchOption() {}, categoryLabels: {}, relationshipColors: {} },
  './matchNetworkPopover.js': { placePopover: () => ({}) },
  './matchNetworkSelection.js': { DEFAULT_MATCH_LIMIT: 15, rankNetworkMatches: () => new Map(),
    selectNetworkMatches: () => ({ sourceCounts: {} }) },
})
const Table = compile('../../AIArticleSearch/AIArticleSearchResultTable.vue', {
  './aiReaderResultAdapter.js': { getAIReaderDisplayModel },
  '../AIWorkbench/recordNavigation.js': { extractionRecordMatches },
})

describe('knowledge graph record interactions', () => {
  it('keeps clicked details open, replaces them, and closes without clearing focus or resetting the graph', async () => {
    const scope = Vue.effectScope()
    const emit = vi.fn()
    const props = Vue.reactive({ network, focusedId: '', recordLinks: { paper: '/paper', database: '/sigs/42' } })
    const state = scope.run(() => Graph.setup(props, { emit, expose() {} }))
    state.selectItem({ dataType: 'node', data: { id: 'paper' } })
    props.focusedId = 'paper'
    await Vue.nextTick()
    expect(state.selected.value.id).toBe('paper')
    expect(state.selectedLink.value).toBe('/paper')
    state.selectItem({ dataType: 'node', data: { id: 'database' } })
    props.focusedId = 'database'
    await Vue.nextTick()
    expect(state.selected.value.id).toBe('database')
    const option = state.option.value
    const positions = state.positions.value
    const chartKey = state.chartKey.value
    emit.mockClear()
    state.closeDetails()
    expect(state.selected.value).toBeUndefined()
    expect(props.focusedId).toBe('database')
    expect(state.option.value).toBe(option)
    expect(state.positions.value).toBe(positions)
    expect(state.chartKey.value).toBe(chartKey)
    expect(emit).not.toHaveBeenCalled()
    // Clicking the already-highlighted node reopens its details.
    state.selectItem({ dataType: 'node', data: { id: 'database' } })
    expect(state.selected.value.id).toBe('database')
    scope.stop()
  })
  it('preserves browser-native database and modified paper clicks; handles ordinary paper clicks locally', () => {
    const scope = Vue.effectScope()
    const emit = vi.fn()
    const state = scope.run(() => Graph.setup(Vue.reactive({ network, focusedId: '', recordLinks: {} }), { emit, expose() {} }))
    const event = { button: 0, preventDefault: vi.fn() }
    state.selectNode('database')
    emit.mockClear()
    state.followRecordLink(event)
    expect(event.preventDefault).not.toHaveBeenCalled()
    expect(emit).not.toHaveBeenCalled()
    state.selectNode('paper')
    emit.mockClear()
    state.followRecordLink({ ...event, ctrlKey: true })
    expect(emit).not.toHaveBeenCalled()
    state.followRecordLink(event)
    expect(event.preventDefault).toHaveBeenCalledOnce()
    expect(emit).toHaveBeenCalledWith('open-paper', network.nodes[0])
    expect(state.selected.value).toBeUndefined()
    scope.stop()
  })
  it('moves to page 2 and highlights a late extraction record after async data arrives', async () => {
    const scope = Vue.effectScope()
    const props = Vue.reactive({ resultData: null, focusedRecordId: 'v12' })
    const state = scope.run(() => Table.setup(props, { expose() {} }))
    props.resultData = { schema_version: 'ai-reader-result', display_columns: ['Target Gene'],
      display_records: Array.from({ length: 12 }, (_, index) => ({ projection_id: `p${index + 1}`,
        evidence_variant_id: `v${index + 1}`, record: { 'Target Gene': `gene${index + 1}` } })) }
    await Vue.nextTick()
    expect(state.pagination.value.page).toBe(2)
    expect(state.isFocused(state.displayRows.value[11])).toBe(true)
    expect(state.isFocused(state.displayRows.value[0])).toBe(false)
    props.focusedRecordId = 'missing-record'
    await Vue.nextTick()
    expect(state.focusedRecordIndex.value).toBe(-1)
    scope.stop()
  })
})
