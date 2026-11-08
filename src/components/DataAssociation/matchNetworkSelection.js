/** Display selection only. Never remove records from the analysis input. */
export const DEFAULT_MATCH_LIMIT = 15
const key = (source, target) => JSON.stringify([source, target])
const missing = new Set(['', 'n/a', 'na', 'unknown', 'none', 'not reported', 'not specified', 'not available'])
const populated = (value) => value != null && !missing.has(String(value).trim().toLowerCase())
const stableCompare = (a, b) => a.localeCompare(b, 'en', { numeric: true })

function publicationKey(reference, fallback) {
  const text = String(reference || '').trim().toLowerCase()
  const doi = text.match(/10\.\d{4,9}\/[^\s"<>]+/i)?.[0]
  return doi ? doi.replace(/[.,;)]+$/, '') : text ? text.replace(/\s+/g, ' ') : `unresolved:${fallback}`
}

const priorityLabels = [
  'Same target species with a comparable endpoint and experimental conditions',
  'Same target species and matching target gene or RNA sequence',
  'Same target species; related treatment for further comparison',
  'Different target species; supplementary reference only',
]

export function rankNetworkMatches(network) {
  const nodes = new Map((network?.nodes || []).map((node) => [node.id, node]))
  const evidence = new Map()
  for (const item of network?.analysis?.comparisons || []) {
    const id = key(item.source_id, item.database_id)
    const previous = evidence.get(id)
    const complete = Object.values(item.database_conditions || {}).filter(populated).length
    evidence.set(id, {
      comparable: !!item.comparable || !!previous?.comparable,
      completeness: Math.max(previous?.completeness || 0, complete),
      reference: item.reference || previous?.reference || '',
    })
  }
  const bySource = new Map((network?.nodes || []).filter((node) => node.kind === 'paper').map((node) => [node.id, []]))
  const seen = new Set()
  for (const edge of network?.edges || []) {
    if (!bySource.has(edge.source) || nodes.get(edge.target)?.kind !== 'database') continue
    const id = key(edge.source, edge.target)
    if (seen.has(id)) continue
    seen.add(id)
    const facts = evidence.get(id)
    const categories = edge.matched_categories || []
    const sameSpecies = categories.includes('pest')
    const tier = sameSpecies && facts?.comparable ? 0
      : sameSpecies && categories.some((value) => value === 'sequence' || value === 'gene') ? 1
        : sameSpecies ? 2 : 3
    bySource.get(edge.source).push({ ...edge, score: Number.isFinite(edge.score) ? edge.score : 0,
      display_priority: tier, display_reason: priorityLabels[tier],
      completeness: facts?.completeness || 0, publication: publicationKey(facts?.reference, edge.target) })
  }
  for (const edges of bySource.values()) {
    // The relevance score decides the order; the remaining keys only settle ties.
    const compare = (a, b) => b.score - a.score || b.completeness - a.completeness
      || b.matched_categories.length - a.matched_categories.length || stableCompare(a.target, b.target)
    edges.sort(compare)
    const occurrences = new Map()
    for (const edge of edges) {
      const id = key(edge.score, edge.publication)
      edge.publication_round = occurrences.get(id) || 0
      occurrences.set(id, edge.publication_round + 1)
    }
    // At the same relevance, show one record per known paper before repeats.
    edges.sort((a, b) => b.score - a.score || a.publication_round - b.publication_round || compare(a, b))
  }
  return bySource
}

export function selectNetworkMatches(network, { ranked = rankNetworkMatches(network), limits = {}, focusedId = '' } = {}) {
  const selected = new Map()
  for (const [source, edges] of ranked) {
    const limit = Number.isSafeInteger(limits[source]) && limits[source] > 0 ? limits[source] : DEFAULT_MATCH_LIMIT
    selected.set(source, edges.slice(0, limit))
  }
  // A record selected in the full comparison table must remain locatable.
  // Include it in its best source group, replacing a displayed edge if needed.
  if (focusedId && !ranked.has(focusedId) && ![...selected.values()].some((edges) => edges.some((e) => e.target === focusedId))) {
    const options = [...ranked.values()].flatMap((edges) => edges.filter((e) => e.target === focusedId))
      .sort((a, b) => a.display_priority - b.display_priority || stableCompare(a.source, b.source))
    if (options.length) {
      const edge = options[0]
      const chosen = selected.get(edge.source)
      const limit = Number.isSafeInteger(limits[edge.source]) && limits[edge.source] > 0 ? limits[edge.source] : DEFAULT_MATCH_LIMIT
      if (chosen.length >= limit) chosen.pop()
      chosen.push({ ...edge, located_from_details: true })
    }
  }
  const edges = [...selected.values()].flat()
  const ids = new Set([...ranked.keys(), ...edges.flatMap((edge) => [edge.source, edge.target])])
  const nodes = (network?.nodes || []).filter((node) => ids.has(node.id))
  return { nodes, edges,
    totalSources: ranked.size,
    totalCandidates: (network?.nodes || []).filter((node) => node.kind === 'database').length,
    shownCandidates: nodes.filter((node) => node.kind === 'database').length,
    totalEdges: [...ranked.values()].reduce((sum, matches) => sum + matches.length, 0),
    sourceCounts: Object.fromEntries([...ranked].map(([id, matches]) => [id, { total: matches.length, shown: selected.get(id).length }])),
  }
}

export function initialMatchPositions(graph, saved = {}) {
  const positions = new Map()
  const papers = graph.nodes.filter((node) => node.kind === 'paper')
  // Equal area per point throughout a disk, including its interior.
  const angleStep = Math.PI * (3 - Math.sqrt(5))
  const valid = (point) => Array.isArray(point) && point.length === 2 && point.every(Number.isFinite)
  papers.forEach((node, index) => {
    const radius = 170 * Math.sqrt(index)
    const angle = index * angleStep
    positions.set(node.id, valid(saved[node.id]) ? [...saved[node.id]]
      : [radius * Math.cos(angle), radius * Math.sin(angle)])
  })
  const parents = new Map()
  const bestScore = new Map()
  for (const edge of graph.edges) {
    if (!parents.has(edge.target)) parents.set(edge.target, new Set())
    parents.get(edge.target).add(edge.source)
    const score = Number.isFinite(edge.score) ? edge.score : 0
    if (!bestScore.has(edge.target) || score > bestScore.get(edge.target)) bestScore.set(edge.target, score)
  }
  const groups = new Map()
  for (const node of graph.nodes.filter((item) => item.kind !== 'paper')) {
    if (valid(saved[node.id])) { positions.set(node.id, [...saved[node.id]]); continue }
    const sources = [...(parents.get(node.id) || [])].filter((id) => positions.has(id)).sort(stableCompare)
    const id = JSON.stringify(sources)
    if (!groups.has(id)) groups.set(id, { sources, nodes: [] })
    groups.get(id).nodes.push(node)
  }
  for (const group of groups.values()) {
    const center = group.sources.length ? [0, 1].map((axis) => group.sources.reduce((sum, id) => sum + positions.get(id)[axis], 0) / group.sources.length) : [0, 0]
    const radius = group.sources.length === 1 ? 110 : Math.max(45, Math.sqrt(group.nodes.length) * 24)
    group.nodes.sort((a, b) => (bestScore.get(b.id) || 0) - (bestScore.get(a.id) || 0) || stableCompare(a.id, b.id)).forEach((node, index) => {
      const angle = -Math.PI / 2 + index * 2 * Math.PI / group.nodes.length
      positions.set(node.id, [center[0] + Math.cos(angle) * radius, center[1] + Math.sin(angle) * radius])
    })
  }
  // Separate overlapping groups while leaving centers and user-dragged nodes intact.
  const gap = 45
  for (let pass = 0; pass < 8; pass++) {
    const occupied = new Map()
    for (const node of [...papers, ...graph.nodes.filter((item) => item.kind !== 'paper')]) {
      const point = positions.get(node.id)
      if (!point) continue
      const pinned = node.kind === 'paper' || valid(saved[node.id])
      if (!pinned) {
        for (let attempt = 0; attempt < 3; attempt++) {
          const x = Math.floor(point[0] / gap), y = Math.floor(point[1] / gap)
          for (let dx = -1; dx <= 1; dx++) for (let dy = -1; dy <= 1; dy++) {
            for (const other of occupied.get(`${x + dx}:${y + dy}`) || []) {
              let vx = point[0] - other[0], vy = point[1] - other[1]
              const distance = Math.hypot(vx, vy)
              if (distance >= gap) continue
              if (!distance) { vx = 1; vy = 1 }
              const length = Math.hypot(vx, vy)
              point[0] += vx / length * (gap - distance + 1)
              point[1] += vy / length * (gap - distance + 1)
            }
          }
        }
      }
      const cell = `${Math.floor(point[0] / gap)}:${Math.floor(point[1] / gap)}`
      if (!occupied.has(cell)) occupied.set(cell, [])
      occupied.get(cell).push(point)
    }
  }
  return positions
}
