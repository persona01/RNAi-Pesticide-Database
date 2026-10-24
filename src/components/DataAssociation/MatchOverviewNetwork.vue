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
      <p class="display-scope">Up to 15 priority matches per paper record by default. Same-species and comparable experiments come first, followed by gene or sequence matches. Within each priority group, different publications are shown before repeated records. This display order is not an efficacy score.</p>
      <div class="legend"><span><i class="paper-key" />Paper record</span><span><i class="database-key" />Database record</span><span v-for="(label, category) in categoryLabels" :key="category"><i class="relation-key" :style="{ backgroundColor: relationshipColors[category] }" />{{ label }}</span></div>
      <div v-if="visible.nodes.length" class="stage">
        <VChart ref="chart" :key="chartKey" class="match-chart" :option="option" :update-options="{ replaceMerge: ['series'] }" autoresize @click="selectItem"
          aria-label="Zoomable, draggable record network. Hover for names or use the record list below." />
      </div>
      <p v-else class="empty">No extracted paper records are available for the selected materials.</p>
      <p class="note">Paper records are spread throughout a circular area. Shared database records sit between related centers. Each colored line represents one matching field; a record pair can have several lines. Efficacy analysis below continues to use the full dataset.</p>
      <details @toggle="recordListOpen = $event.target.open"><summary>Locate any record, including hidden matches (keyboard accessible)</summary>
        <div v-if="recordListOpen" class="node-list"><button v-for="node in network.nodes" :key="node.id" type="button" :aria-pressed="focusedId === node.id" @click="emit('select-node', node.id)">{{ node.label }}</button></div>
      </details>
      <article v-if="selected" class="selected-record" aria-live="polite"><strong>{{ selected.label }}</strong><span>{{ selected.kind === 'paper' ? 'Extracted paper record' : 'Database record' }}</span>
        <template v-if="selectedCounts">
          <p>{{ selectedCounts.shown }} / {{ selectedCounts.total }} associations shown for this paper record.</p>
          <button v-if="selectedCounts.shown < selectedCounts.total" type="button" @click="showMore">Show 15 more for this record</button>
        </template>
        <button v-if="selected.database_ref" type="button" @click="emit('open-database', selected.database_ref)">Open database record</button>
        <dl v-if="selected.values"><template v-for="(value, key) in selected.values" :key="key"><template v-if="!['display_label', 'entry_id', 'evidence_variant_id', 'sequence'].includes(key) && value"><dt>{{ key }}</dt><dd>{{ value }}</dd></template></template></dl>
      </article>
    </template>
  </section>
</template>
<script setup>
import { computed, ref, shallowRef, watch } from 'vue'
import { use } from 'echarts/core'
import { GraphChart } from 'echarts/charts'
import { TooltipComponent } from 'echarts/components'
import { CanvasRenderer } from 'echarts/renderers'
import VChart from 'vue-echarts'
import { buildMatchOption, categoryLabels, relationshipColors } from './matchNetworkAdapter.js'
import { DEFAULT_MATCH_LIMIT, rankNetworkMatches, selectNetworkMatches } from './matchNetworkSelection.js'
use([GraphChart, TooltipComponent, CanvasRenderer])
const props = defineProps({ network: { type: Object, default: null }, focusedId: { type: String, default: '' } })
const emit = defineEmits(['select-node', 'open-database'])
const chart = shallowRef(null)
const fixed = ref(false)
const chartKey = ref(0)
const positions = shallowRef({})
const limits = shallowRef({})
const recordListOpen = ref(false)
const ranked = computed(() => rankNetworkMatches(props.network))
const visible = computed(() => selectNetworkMatches(props.network, { ranked: ranked.value, limits: limits.value, focusedId: props.focusedId }))
const expanded = computed(() => Object.keys(limits.value).length > 0)
const selected = computed(() => props.network?.nodes.find((n) => n.id === props.focusedId))
const selectedCounts = computed(() => visible.value.sourceCounts[props.focusedId])
const option = computed(() => buildMatchOption(visible.value, props.focusedId, fixed.value, positions.value))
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
  limits.value = { ...limits.value, [props.focusedId]: (limits.value[props.focusedId] || DEFAULT_MATCH_LIMIT) + DEFAULT_MATCH_LIMIT }
}
function collapse() { limits.value = {}; reset() }
function selectItem(event) { if (event.dataType === 'node') emit('select-node', event.data.id) }
watch(() => props.focusedId, rememberPositions, { flush: 'pre' })
watch(() => props.network?.content_hash, () => { limits.value = {}; recordListOpen.value = false; reset() })
</script>
<style scoped>
.match-network { color: #2b443c; } header { display: flex; flex-wrap: wrap; gap: 12px; justify-content: space-between; align-items: center; }
h3, p { margin: 0; } h3 { font-size: 19px; } .eyebrow { font-size: 12px; color: #648276; margin-bottom: 5px; }
.controls, .legend { display: flex; gap: 10px; flex-wrap: wrap; } button { cursor: pointer; font: inherit; font-size: 12px; border: 1px solid #d7e4dd; border-radius: 9px; background: #fff; color: #385d4e; padding: 7px 11px; }
button:hover, button[aria-pressed='true'] { background: #edf5ef; border-color: #89b39e; } button:focus-visible, summary:focus-visible { outline: 3px solid #829fc5; outline-offset: 3px; }
.counts, .note, .display-scope { font-size: 12px; color: #667c71; margin-top: 12px; line-height: 1.7; } .legend { font-size: 12px; margin: 14px 0; color: #60786b; } .legend span { display: flex; align-items: center; gap: 6px; }
.legend .paper-key, .legend .database-key { width: 13px; height: 13px; border-radius: 50%; }
.paper-key { background: radial-gradient(circle at 30% 30%, #d6efdf, #79bca0); } .database-key { background: radial-gradient(circle at 30% 30%, #dceaf9, #8aaed6); }
.relation-key { width: 20px; height: 2px; background: #899a94; }
.stage { background: radial-gradient(ellipse at 40% 35%, #f2f8f3, #fcfdfb 70%); border: 1px solid #e0e9e1; border-radius: 18px; overflow: hidden; }
.match-chart { width: 100%; height: 580px; } .empty { padding: 25px; background: #f4f8f4; border-radius: 12px; } details { margin-top: 14px; font-size: 12px; } summary { cursor: pointer; }
.node-list { display: flex; flex-wrap: wrap; gap: 8px; padding-top: 12px; max-height: 280px; overflow: auto; } .node-list button { text-align: left; overflow-wrap: anywhere; }
.selected-record { display: grid; gap: 6px; padding: 16px; margin-top: 14px; background: #f4f8f3; border-radius: 12px; font-size: 13px; overflow-wrap: anywhere; } .selected-record span { color: #697f71; font-size: 12px; }
dl { display: grid; grid-template-columns: minmax(100px, 1fr) 3fr; gap: 6px 14px; } dd { margin: 0; }
@media (max-width: 720px) { .match-chart { height: 430px; } dl { grid-template-columns: 1fr; } }
</style>
