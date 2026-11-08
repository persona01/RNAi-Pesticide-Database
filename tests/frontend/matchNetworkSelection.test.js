import { describe, expect, it } from 'vitest'
import { initialMatchPositions, rankNetworkMatches, selectNetworkMatches } from '../../src/components/DataAssociation/matchNetworkSelection.js'
import { buildMatchOption, relationshipColors } from '../../src/components/DataAssociation/matchNetworkAdapter.js'

const paper = (id) => ({ id, kind: 'paper', label: `Paper ${id}` })
const database = (id) => ({ id, kind: 'database', label: `Database ${id}` })
const edge = (source, target, categories = ['pest', 'gene']) => ({ id: `${source}:${target}`, source, target, matched_categories: categories })
function fixture(count = 40) {
  return { nodes: [paper('p1'), paper('p2'), paper('isolated'), ...Array.from({ length: count }, (_, i) => database(`d${i}`))],
    edges: ['p1', 'p2'].flatMap((source) => Array.from({ length: count }, (_, i) => edge(source, `d${i}`))),
    analysis: { comparisons: [], positions: [{ source_id: 'p1', value: 60 }] } }
}

describe('network display selection', () => {
  it('limits each paper to 15 associations, shares database nodes and retains unmatched paper records', () => {
    const network = fixture()
    const before = JSON.stringify(network)
    const visible = selectNetworkMatches(network)
    expect(visible.edges).toHaveLength(30)
    expect(visible.sourceCounts.p1).toEqual({ shown: 15, total: 40 })
    expect(visible.sourceCounts.isolated).toEqual({ shown: 0, total: 0 })
    expect(visible.nodes.filter((node) => node.kind === 'database')).toHaveLength(15)
    expect(new Set(visible.nodes.map((node) => node.id)).size).toBe(18)
    expect(visible.nodes.some((node) => node.id === 'isolated')).toBe(true)
    expect(JSON.stringify(network)).toBe(before)
    expect(network.analysis.positions[0].value).toBe(60)
  })

  it('orders candidates by the relevance score, not by match counts or tiers', () => {
    const scores = { strong: 0.79, middle: 0.66, weak: 0.47 }
    const network = { nodes: [paper('p'), ...['strong', 'middle', 'weak'].map(database)],
      edges: [edge('p', 'weak', ['pest']), edge('p', 'strong', ['pest', 'gene']), edge('p', 'middle', ['pest', 'delivery'])]
        .map((item) => ({ ...item, score: scores[item.target] })) }
    expect(rankNetworkMatches(network).get('p').map((item) => item.target)).toEqual(['strong', 'middle', 'weak'])
  })

  it('shows different publications before repeated treatments at the same relevance level', () => {
    const network = { nodes: [paper('p'), ...['d1', 'd2', 'd3'].map(database)],
      edges: ['d1', 'd2', 'd3'].map((id) => edge('p', id)), analysis: { comparisons: [
        { source_id: 'p', database_id: 'd1', reference: 'https://doi.org/10.1234/one', database_conditions: { dose: '10 ng', time: '48 h' } },
        { source_id: 'p', database_id: 'd2', reference: 'doi:10.1234/ONE', database_conditions: { dose: '10 ng', time: '48 h' } },
        { source_id: 'p', database_id: 'd3', reference: 'Other study', database_conditions: { dose: '10 ng' } },
      ] } }
    expect(rankNetworkMatches(network).get('p').map((item) => item.target)).toEqual(['d1', 'd3', 'd2'])
  })

  it('expands only the requested source and does not fill absent associations to meet a quota', () => {
    const network = fixture(22)
    const visible = selectNetworkMatches(network, { limits: { p1: 30 } })
    expect(visible.sourceCounts.p1.shown).toBe(22)
    expect(visible.sourceCounts.p2.shown).toBe(15)
    expect(visible.sourceCounts.isolated.shown).toBe(0)
    expect(selectNetworkMatches(fixture(2)).edges).toHaveLength(4)
  })

  it('can locate a hidden database record without exceeding the per-source limit or inventing edges', () => {
    const network = fixture()
    const visible = selectNetworkMatches(network, { focusedId: 'd39' })
    expect(visible.nodes.some((node) => node.id === 'd39')).toBe(true)
    expect(visible.edges.some((item) => item.target === 'd39')).toBe(true)
    expect(Object.values(visible.sourceCounts).every((item) => item.shown <= 15)).toBe(true)
    expect(visible.edges.every((item) => network.edges.some((original) => original.id === item.id))).toBe(true)
  })

  it('uses two semantic node colors, keeps all selected lines visible and hides text until hover', () => {
    const visible = selectNetworkMatches(fixture())
    const option = buildMatchOption(visible, 'p1')
    const data = option.series[0].data
    const paperColors = data.filter((n) => n.kind === 'paper').map((n) => JSON.stringify(n.itemStyle.color))
    const databaseColors = data.filter((n) => n.kind === 'database').map((n) => JSON.stringify(n.itemStyle.color))
    expect(new Set(paperColors).size).toBe(1)
    expect(new Set(databaseColors).size).toBe(1)
    expect(paperColors[0]).not.toBe(databaseColors[0])
    expect(data.every((node) => node.label.show === false)).toBe(true)
    expect(option.series[0].links).toHaveLength(visible.edges.reduce((count, item) => count + item.matched_categories.length, 0))
    expect(option.series[0].links.every((link) => link.lineStyle.opacity >= 0.3 && link.lineStyle.width >= 1)).toBe(true)
    expect(option.tooltip.formatter({ dataType: 'edge', data: option.series[0].links[0] })).toContain('Same target species')
  })

  it('positions shared nodes between paper centers, surrounds individual centers and respects dragged positions', () => {
    const graph = { nodes: [paper('p1'), paper('p2'), database('shared'), database('leaf')],
      edges: [edge('p1', 'shared'), edge('p2', 'shared'), edge('p1', 'leaf')] }
    const positions = initialMatchPositions(graph)
    expect(positions.get('shared')[0]).toBeGreaterThan(Math.min(positions.get('p1')[0], positions.get('p2')[0]))
    expect(positions.get('shared')[0]).toBeLessThan(Math.max(positions.get('p1')[0], positions.get('p2')[0]))
    expect(Math.hypot(...positions.get('leaf'))).toBeCloseTo(110)
    expect(initialMatchPositions(graph, { leaf: [123, 456] }).get('leaf')).toEqual([123, 456])
  })

  it('spreads paper records evenly through the area of a disk, including its center', () => {
    const graph = { nodes: Array.from({ length: 101 }, (_, i) => paper(`p${i}`)), edges: [] }
    const positions = initialMatchPositions(graph)
    const radii = [...positions.values()].map((point) => Math.hypot(...point))
    const radius = Math.max(...radii)
    expect(positions.get('p0')).toEqual([0, 0])
    // Half the disk area contains approximately half the points.
    expect(radii.filter((value) => value <= radius / Math.sqrt(2)).length).toBeGreaterThanOrEqual(50)
    expect(radii.filter((value) => value <= radius / Math.sqrt(2)).length).toBeLessThanOrEqual(51)
    const quadrants = [0, 0, 0, 0]
    for (const [x, y] of positions.values()) quadrants[(x < 0 ? 1 : 0) + (y < 0 ? 2 : 0)]++
    expect(quadrants.every((count) => count >= 23 && count <= 27)).toBe(true)
  })

  it('draws all four relationships as separate colored arcs and preserves their colors when highlighted', () => {
    const graph = { nodes: [paper('p'), database('d')],
      edges: [{ ...edge('p', 'd', ['sequence', 'gene', 'pest', 'delivery']), score: 0.9 }] }
    const links = buildMatchOption(graph, 'p').series[0].links
    expect(links).toHaveLength(4)
    expect(new Set(links.map((item) => item.lineStyle.curveness)).size).toBe(4)
    expect(new Set(links.map((item) => item.id)).size).toBe(4)
    for (const link of links) {
      expect(link.lineStyle.color).toBe(relationshipColors[link.category])
      expect(link.lineStyle.width).toBe(4.6)
      expect(link.lineStyle.opacity).toBeGreaterThanOrEqual(0.9)
      expect(link.lineStyle.type).toBe('solid')
      expect(link.recordEdgeId).toBe(graph.edges[0].id)
    }
    const option = buildMatchOption(graph)
    expect(option.tooltip.formatter({ dataType: 'edge', data: links[0] })).toContain('RNA sequence')
  })

  it('widens lines by score and dashes pairs without a shared target gene', () => {
    const graph = { nodes: [paper('p'), database('high'), database('low')],
      edges: [{ ...edge('p', 'high', ['gene', 'pest']), score: 0.89 },
        { ...edge('p', 'low', ['pest']), score: 0.47 }] }
    const links = buildMatchOption(graph).series[0].links
    const high = links.find((item) => item.recordEdgeId === 'p:high')
    const low = links.find((item) => item.recordEdgeId === 'p:low')
    expect(high.lineStyle.width).toBe(4.6)
    expect(low.lineStyle.width).toBe(2)
    expect(high.lineStyle.type).toBe('solid')
    expect(low.lineStyle.type).toBe('dashed')
    expect(buildMatchOption(graph).tooltip.formatter({ dataType: 'edge', data: high })).toContain('Relevance 0.89')
    expect(buildMatchOption(graph).tooltip.formatter({ dataType: 'edge', data: low })).toContain('Relevance 0.47')
  })
})
