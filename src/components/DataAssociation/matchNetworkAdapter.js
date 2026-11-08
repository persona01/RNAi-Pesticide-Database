import { initialMatchPositions } from './matchNetworkSelection.js'
const palette = { paper: ['#d6efdf', '#79bca0'], database: ['#dceaf9', '#8aaed6'] }
export const categoryLabels = { sequence: 'RNA sequence', gene: 'Target gene', pest: 'Target species', delivery: 'Delivery method' }
export const relationshipColors = { sequence: '#4477aa', gene: '#228833', pest: '#cc8a28', delivery: '#9955aa' }
const escape = (v) => String(v ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c])
const relevanceOf = (edge) => (Number.isFinite(edge?.score) ? edge.score : 0)
const lineWidth = (score) => score >= 0.8 ? 4.6 : score >= 0.55 ? 3.2 : score >= 0.3 ? 2 : 1.2
const lineOpacity = (score) => score >= 0.8 ? 0.95 : score >= 0.55 ? 0.75 : score >= 0.3 ? 0.55 : 0.35
export function buildMatchOption(network, focusedId = '', fixed = false, positions = {}) {
  const nodes = network?.nodes || []
  const edges = network?.edges || []
  const labels = new Map(nodes.map((node) => [node.id, node.label]))
  const large = nodes.length > 80
  const initialPositions = initialMatchPositions({ nodes, edges }, positions)
  const adjacent = new Set([focusedId])
  edges.forEach((e) => { if (e.source === focusedId || e.target === focusedId) { adjacent.add(e.source); adjacent.add(e.target) } })
  return {
    animationDurationUpdate: 200,
    tooltip: { trigger: 'item', confine: true, renderMode: 'html', backgroundColor: '#f9fcfb', borderColor: '#d8e5df',
      textStyle: { color: '#29443e', fontSize: 12 }, extraCssText: 'max-width: min(360px, 80vw); white-space: normal; overflow-wrap: anywhere;',
      formatter: ({ dataType, data }) => dataType === 'edge'
        ? `${escape(data.sourceLabel)} → ${escape(data.targetLabel)}<br/>Matching field: ${escape(categoryLabels[data.category])}${Number.isFinite(data.score) ? `<br/>Relevance ${data.score.toFixed(2)}` : ''}<br/>${escape(data.reason || '')}${data.locatedFromDetails ? '<br/>Selected from comparison details; included in this view.' : ''}`
        : `${escape(data.name)}<br/>${data.kind === 'paper' ? 'Extracted paper record' : 'Database record'}` },
    series: [{ id: 'paper-database-matches', type: 'graph', layout: 'none', roam: true, draggable: !fixed,
      // Leave both dimensions automatic so ECharts preserves the data aspect
      // ratio; setting all four margins stretches circular symbols into ovals.
      left: 'center', top: 'middle', right: null, bottom: null, width: null, height: null,
      scaleLimit: { min: 0.15, max: 6 },
      label: { show: false }, edgeLabel: { show: false }, emphasis: { scale: 1.3, label: { show: false } },
      data: nodes.map((node) => {
        const [light, dark] = palette[node.kind] || palette.database
        const position = initialPositions.get(node.id)
        return { id: node.id, name: node.label, kind: node.kind, x: position[0], y: position[1],
          symbol: 'circle', symbolSize: node.kind === 'paper' ? (large ? 24 : 30) : large ? 10 : 16, label: { show: false },
          itemStyle: { color: { type: 'radial', x: 0.32, y: 0.28, r: 0.85, colorStops: [{ offset: 0, color: light }, { offset: 1, color: dark }] },
            borderWidth: node.id === focusedId ? 3 : node.kind === 'paper' ? 1.5 : 0,
            borderColor: node.id === focusedId ? '#365e54' : '#ffffff', opacity: focusedId && !adjacent.has(node.id) ? 0.5 : 1,
            shadowBlur: 8, shadowColor: 'rgba(54, 94, 84, 0.10)' } }
      }),
      links: edges.flatMap((edge) => {
        const score = relevanceOf(edge)
        const geneMatched = (edge.matched_categories || []).includes('gene')
        const focusedEdge = Boolean(focusedId) && (edge.source === focusedId || edge.target === focusedId)
        const dimmedEdge = Boolean(focusedId) && !focusedEdge
        return [...new Set(edge.matched_categories || [])].filter((category) => category in relationshipColors).map((category, index, categories) => ({
          id: `${edge.id}:${category}`, recordEdgeId: edge.id, source: edge.source, target: edge.target, category, score,
          reason: edge.display_reason, locatedFromDetails: edge.located_from_details,
          sourceLabel: labels.get(edge.source), targetLabel: labels.get(edge.target),
          lineStyle: { color: relationshipColors[category],
            width: lineWidth(score),
            opacity: dimmedEdge ? 0.3 : focusedEdge ? Math.max(lineOpacity(score), 0.9) : lineOpacity(score),
            type: geneMatched ? 'solid' : 'dashed',
            curveness: (index - (categories.length - 1) / 2) * 0.12 },
        }))
      }) }],
  }
}
