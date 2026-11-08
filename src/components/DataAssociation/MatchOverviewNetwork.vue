<template>
  <section class="match-network" aria-label="Paper and database record network">
    <header>
      <div><p class="eyebrow">Paper and database records</p><h3>Record network</h3></div>
      <div class="controls">
        <button type="button" @click="emit('select-node', '')">Clear highlight</button>
        <button v-if="expanded" type="button" @click="collapse">Reset to 15 per record</button>
        <button type="button" @click="toggleFixed">{{ fixed ? 'Unlock layout' : 'Lock layout' }}</button>
        <button type="button" @click="reset">Reset view</button>
      </div>
    </header>
    <p v-if="!network" class="empty" role="status">Loading paper records and database matches.</p>
    <template v-else>
      <p class="counts" role="status">{{ visible.totalSources }} paper records · {{ visible.shownCandidates }} / {{ visible.totalCandidates }} database records · {{ visible.edges.length }} / {{ visible.totalEdges }} connected record pairs shown</p>
      <p class="display-scope">Up to 15 records per paper record by default, highest relevance first. Line width shows relevance; a dashed line means the target gene differs. Relevance compares records within one paper record and is not an efficacy score.</p>
      <div class="legend"><span><i class="paper-key" />Paper record</span><span><i class="database-key" />Database record</span><span v-for="(label, category) in categoryLabels" :key="category"><i class="relation-key" :style="{ backgroundColor: relationshipColors[category] }" />{{ label }}</span></div>
      <div ref="stageEl" class="stage-wrap">
        <div v-if="visible.nodes.length" class="stage">
          <VChart ref="chart" :key="chartKey" class="match-chart" :option="option" :update-options="{ replaceMerge: ['series'] }" autoresize
            @click="selectItem" @graphroam="reposition" @finished="reposition"
            aria-label="Zoomable, draggable record network. Hover for names or use the record list below." />
        </div>
        <p v-else class="empty">No extracted paper records are available for the selected materials.</p>
        <article v-if="selected" ref="popoverEl" class="selected-record" :style="placement" role="dialog" aria-modal="false"
          aria-labelledby="network-record-title" @keydown.esc.stop="closeDetails">
          <header class="record-header">
            <h3 id="network-record-title">Record details</h3>
            <button class="close-record" type="button" aria-label="Close record details" @click="closeDetails">×</button>
          </header>
          <a v-if="selectedLink" class="record-link" :href="selectedLink"
            :target="selected.kind === 'database' ? '_blank' : undefined"
            :rel="selected.kind === 'database' ? 'noopener noreferrer' : undefined"
            @click="followRecordLink($event)">{{ selected.label }}</a>
          <strong v-else>{{ selected.label }}</strong>
          <span>{{ selected.kind === 'paper' ? 'Extracted paper record' : 'Database record' }}</span>
          <p v-if="!selectedLink" class="note" role="status">The source link for this record is unavailable.</p>
          <p v-else-if="selected.kind === 'database'" class="note">Record details open in a new tab.</p>
          <template v-if="selectedCounts">
            <p>{{ selectedCounts.shown }} / {{ selectedCounts.total }} associations shown for this paper record.</p>
            <button v-if="selectedCounts.shown < selectedCounts.total" type="button" @click="showMore">Show 15 more for this record</button>
          </template>
          <dl v-if="selected.values"><template v-for="(value, key) in selected.values" :key="key"><template v-if="!['display_label', 'entry_id', 'evidence_variant_id', 'sequence'].includes(key) && value"><dt>{{ key }}</dt><dd>{{ value }}</dd></template></template></dl>
        </article>
      </div>
      <p class="note">Paper records are spread throughout a circular area. Shared database records sit between related centers. Each colored line represents one matching field; a record pair can have several lines. Efficacy analysis below continues to use the full dataset.</p>
    </template>
  </section>
</template>
<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, ref, shallowRef, watch } from 'vue'
import { use } from 'echarts/core'
import { GraphChart } from 'echarts/charts'
import { TooltipComponent } from 'echarts/components'
import { CanvasRenderer } from 'echarts/renderers'
import VChart from 'vue-echarts'
import { buildMatchOption, categoryLabels, relationshipColors } from './matchNetworkAdapter.js'
import { placePopover } from './matchNetworkPopover.js'
import { DEFAULT_MATCH_LIMIT, rankNetworkMatches, selectNetworkMatches } from './matchNetworkSelection.js'
use([GraphChart, TooltipComponent, CanvasRenderer])
const props = defineProps({ network: { type: Object, default: null }, focusedId: { type: String, default: '' },
  recordLinks: { type: Object, default: () => ({}) } })
const emit = defineEmits(['select-node', 'open-paper'])
const chart = shallowRef(null)
const stageEl = ref(null)
const popoverEl = ref(null)
const stageSize = ref({ width: 0, height: 0 })
const anchor = shallowRef(null)
const placement = ref({})
const fixed = ref(false)
const chartKey = ref(0)
const positions = shallowRef({})
const limits = shallowRef({})
const detailId = ref('')
const ranked = computed(() => rankNetworkMatches(props.network))
const visible = computed(() => selectNetworkMatches(props.network, { ranked: ranked.value, limits: limits.value, focusedId: props.focusedId }))
const expanded = computed(() => Object.keys(limits.value).length > 0)
const selected = computed(() => props.network?.nodes.find((n) => n.id === detailId.value))
const selectedLink = computed(() => props.recordLinks[detailId.value] || '')
const selectedCounts = computed(() => visible.value.sourceCounts[detailId.value])
const option = computed(() => buildMatchOption(visible.value, props.focusedId, fixed.value, positions.value))
let stageObserver = null

function measureStage() {
  const element = stageEl.value
  if (!element) return
  const width = element.clientWidth
  const height = element.clientHeight
  if (width === stageSize.value.width && height === stageSize.value.height) return
  stageSize.value = { width, height }
}

function nodeLayout(id) {
  const data = chart.value?.chart?.getModel()?.getSeriesByIndex(0)?.getData()
  if (!data) return null
  let index = -1
  for (let i = 0; i < data.count(); i++) if (data.getId(i) === id) { index = i; break }
  if (index < 0) return null
  const point = data.getItemLayout(index)
  return point?.every(Number.isFinite) ? { x: point[0], y: point[1] } : null
}

/** Place the popover next to its node, always inside the graph box. */
function place() {
  if (!detailId.value) { placement.value = {}; return }
  measureStage()
  anchor.value = nodeLayout(detailId.value)
  const measured = popoverEl.value?.getBoundingClientRect().height || 0
  placement.value = placePopover(anchor.value, stageSize.value, measured || undefined)
}

/** Re-anchor after the graph relays out, zooms, or the box resizes. */
function reposition() {
  if (!detailId.value) return
  place()
  // The first pass may change the width, so settle with the measured height.
  nextTick(place)
}

onMounted(() => {
  measureStage()
  if (typeof ResizeObserver === 'undefined' || !stageEl.value) return
  stageObserver = new ResizeObserver(() => reposition())
  stageObserver.observe(stageEl.value)
})

onBeforeUnmount(() => { stageObserver?.disconnect(); stageObserver = null })

function rememberPositions() {
  const data = chart.value?.chart?.getModel()?.getSeriesByIndex(0)?.getData()
  if (!data) return
  const saved = {}
  for (let i = 0; i < data.count(); i++) { const p = data.getItemLayout(i); if (p?.every(Number.isFinite)) saved[data.getId(i)] = [...p] }
  positions.value = saved
}
function toggleFixed() { rememberPositions(); fixed.value = !fixed.value }
function reset() { fixed.value = false; positions.value = {}; chartKey.value++ }
function showMore() {
  if (!selectedCounts.value) return
  rememberPositions()
  limits.value = { ...limits.value, [detailId.value]: (limits.value[detailId.value] || DEFAULT_MATCH_LIMIT) + DEFAULT_MATCH_LIMIT }
  nextTick(reposition)
}
function collapse() { limits.value = {}; reset() }
function closeDetails() { detailId.value = ''; anchor.value = null; placement.value = {} }
function selectNode(id) { detailId.value = id; emit('select-node', id); nextTick(reposition) }
function selectItem(event) { if (event.dataType === 'node') selectNode(event.data.id) }
function followRecordLink(event) {
  if (selected.value?.kind !== 'paper' || event.button !== 0 || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return
  event.preventDefault()
  emit('open-paper', selected.value)
  closeDetails()
}
watch(() => props.focusedId, (id) => { rememberPositions(); detailId.value = id; nextTick(reposition) }, { flush: 'pre' })
watch(() => props.network?.content_hash, () => { limits.value = {}; closeDetails(); reset() })
</script>
<style scoped>
.match-network { color: var(--ui-text); font-size: 15px; line-height: 1.95; } header { display: flex; flex-wrap: wrap; gap: 12px; justify-content: space-between; align-items: center; }
h3, p { margin: 0; } h3 { font-size: 16px; line-height: 1.5; } .eyebrow { font-size: 13px; color: #648276; margin-bottom: 5px; }
.controls, .legend { display: flex; gap: 10px; flex-wrap: wrap; } button { cursor: pointer; font: inherit; font-size: 13px; border: 1px solid #d7e4dd; border-radius: 9px; background: #fff; color: #385d4e; padding: 7px 11px; }
button:hover { background: #edf5ef; border-color: #89b39e; } button:focus-visible, a:focus-visible { outline: 3px solid #829fc5; outline-offset: 3px; }
.counts, .note, .display-scope { font-size: 13px; color: #667c71; margin-top: 12px; line-height: 1.7; } .legend { font-size: 13px; margin: 14px 0; color: #60786b; } .legend span { display: flex; align-items: center; gap: 6px; }
.legend .paper-key, .legend .database-key { width: 13px; height: 13px; border-radius: 50%; }
.paper-key { background: radial-gradient(circle at 30% 30%, #d6efdf, #79bca0); } .database-key { background: radial-gradient(circle at 30% 30%, #dceaf9, #8aaed6); }
.relation-key { width: 20px; height: 2px; background: #899a94; }
.stage-wrap { position: relative; }
.stage { background: radial-gradient(ellipse at 40% 35%, #f2f8f3, #fcfdfb 70%); border: 1px solid #e0e9e1; border-radius: 18px; overflow: hidden; }
.match-chart { width: 100%; height: 580px; } .empty { padding: 25px; background: #f4f8f4; border-radius: 12px; }
.selected-record { position: absolute; z-index: 12; box-sizing: border-box; overflow: auto; overscroll-behavior: contain; display: grid; gap: 8px; padding: 20px; background: #fff; border: 1px solid var(--ui-border); border-radius: 12px; box-shadow: 0 12px 32px #203c3426; font-size: 15px; line-height: 1.95; overflow-wrap: anywhere; }
.selected-record span { color: var(--ui-text-muted); font-size: 13px; }
.record-header { flex-wrap: nowrap; }
.close-record { font-size: 24px; line-height: 1; padding: 6px 10px; }
.record-link { color: var(--ui-primary-dark); font-weight: 600; text-decoration: underline; text-underline-offset: 3px; }
.selected-record .note { margin: 0; }
dl { display: grid; grid-template-columns: minmax(100px, 1fr) 3fr; gap: 6px 14px; } dd { margin: 0; }
@media (max-width: 720px) { .match-chart { height: 430px; } dl { grid-template-columns: 1fr; } }
</style>
