import { describe, it, expect } from 'vitest'
import { buildMatchOption } from '../../src/components/DataAssociation/matchNetworkAdapter.js'
import { readFileSync } from 'node:fs'
import { parse, compileScript, compileTemplate } from '@vue/compiler-sfc'

describe('combined record graph', () => {
  const network = {
    nodes: [{ id: 'p1', kind: 'paper', label: '论文 · 001' }, { id: 'p2', kind: 'paper', label: '论文 · 002' },
      ...Array.from({ length: 20 }, (_, index) => ({ id: `d${index}`, kind: 'database', label: `数据库 · ${index}` }))],
    edges: [{ id: 'one', source: 'p1', target: 'd0', matched_categories: ['gene', 'pest'] },
      { id: 'two', source: 'p2', target: 'd0', matched_categories: ['gene'] }],
  }
  it('shows all records with shared database nodes, solid gradient circles and hidden labels', () => {
    const option = buildMatchOption(network)
    const series = option.series[0]
    expect(series.data).toHaveLength(22)
    expect(series.links).toHaveLength(3)
    expect(series.label.show).toBe(false)
    for (const node of series.data) {
      expect(node.symbol).toBe('circle')
      expect(node.itemStyle.color.type).toBe('radial')
      expect(node.label.show).toBe(false)
    }
    expect(option.tooltip.formatter({ dataType: 'node', data: series.data[0] })).toContain('论文 · 001')
  })
  it('selection highlights without removing nodes; saved positions and locking are honored', () => {
    const option = buildMatchOption(network, 'p1', true, { p1: [100, 200] })
    expect(option.series[0].data).toHaveLength(22)
    expect(option.series[0].layout).toBe('none')
    expect(option.series[0].draggable).toBe(false)
    expect(option.series[0].data[0]).toMatchObject({ x: 100, y: 200 })
    expect(option.series[0].data[1].itemStyle.opacity).toBeLessThan(1)
  })
  it('escapes hover content supplied by papers', () => {
    const option = buildMatchOption(network)
    expect(option.tooltip.formatter({ dataType: 'node', data: { name: '<script>bad</script>', kind: 'paper' } })).not.toContain('<script>')
  })
  it('uses a stable initial layout for large networks without dropping records', () => {
    const large = { nodes: Array.from({ length: 1000 }, (_, i) => ({ id: `node:${i}`, label: `${i}`, kind: 'database' })), edges: [] }
    const option = buildMatchOption(large).series[0]
    expect(option.layout).toBe('none')
    expect(option.data).toHaveLength(1000)
  })
  for (const file of ['DataAssociation/MatchOverviewNetwork.vue', 'AIWorkbench/NetworkEfficacyAnalysis.vue', 'AIWorkbench/AssociationAnalysis.vue']) {
    it(`compiles ${file}`, () => {
      const source = readFileSync(new URL(`../../src/components/${file}`, import.meta.url), 'utf8')
      const { descriptor } = parse(source)
      const script = compileScript(descriptor, { id: 'test' })
      expect(compileTemplate({ source: descriptor.template.content, filename: file, id: 'test', compilerOptions: { bindingMetadata: script.bindings } }).errors).toEqual([])
    })
  }
})
