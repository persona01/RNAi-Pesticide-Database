<template>
  <section aria-label="Evidence network">
    <div class="network-topbar">
      <div>
        <p class="network-eyebrow">Evidence map</p>
        <p class="network-count" role="status">{{ graph.nodes.length }} nodes · {{ graph.edges.length }} relations</p>
      </div>
      <div class="network-controls" aria-label="Network controls">
        <button type="button" @click="showAll">Show all</button>
        <button type="button" :disabled="!graph.edges.length" @click="fitNetwork">Fit view</button>
        <button type="button" :disabled="!graph.edges.length" :aria-pressed="layout.fixed" @click="toggleFixed">
          {{ layout.fixed ? 'Unlock layout' : 'Lock layout' }}
        </button>
        <button v-if="layout.pinnedIds.length && !layout.fixed" type="button" @click="releasePinned">Release dragged nodes</button>
        <button type="button" :disabled="!graph.edges.length" @click="resetLayout">Reset layout</button>
      </div>
    </div>
    <div class="network-options">
      <label class="network-toggle"><input v-model="showHypotheses" type="checkbox" /> Show testable hypotheses</label>
      <span>Select a node or relation to inspect its source evidence.</span>
    </div>
    <details v-if="graph.warnings.length" role="status">
      <summary>
        {{ graph.warnings.length }} graph data notices; the report and evidence remain available.
      </summary>
      <ul>
        <li v-for="(warning, index) in graph.warnings" :key="index">{{ warning }}</li>
      </ul>
    </details>
    <p v-if="graph.truncated" role="status">
      The server returned truncated network data; only returned relations are shown.
    </p>
    <p v-if="graph.hiddenHypotheses" role="status">
      {{ graph.hiddenHypotheses }} testable hypothesis relations are hidden.
    </p>
    <p v-if="storageWarning" role="status">
      The layout could not be saved locally; the graph remains available for this session.
    </p>
    <p v-if="graphError" role="status">
      The network graph cannot be displayed; use the node and relation list below.
    </p>
    <div v-if="graph.edges.length" class="network-stage">
      <div class="network-lanes" aria-hidden="true">
        <span>Input materials</span><span>Research objects</span><span>Database cases</span>
      </div>
      <VChart
        :key="chartKey"
        ref="chart"
        class="evidence-network"
        :style="{ height: `${canvasHeight}px` }"
        :option="option"
        :update-options="{ replaceMerge: ['series'] }"
        autoresize
        aria-label="Draggable evidence network; use the node and relation list below with a keyboard"
        @click="selectGraphItem"
        @graphroam="rememberLayout"
        @zr:dragstart="startDrag"
        @zr:dragend="finishDrag"
      />
    </div>
    <p v-else-if="!graph.nodes.length">No evidence network is available.</p>
    <div v-if="graph.nodes.length && !graph.edges.length" class="network-empty" role="status">
      <strong>No source-backed relations are available for this report.</strong>
      <span>{{ graph.nodes.length }} nodes remain available below; select one to inspect its evidence.</span>
    </div>
    <div class="network-legend" aria-label="Network legend">
      <span><i class="node-key input-key"></i> Input material</span>
      <span><i class="node-key object-key"></i> Research object</span>
      <span><i class="node-key case-key"></i> Database case</span>
      <span><i class="line-key solid-key"></i> Reported result</span>
      <span><i class="line-key dashed-key"></i> Computed relation</span>
      <span><i class="line-key dotted-key"></i> Testable hypothesis</span>
    </div>
    <p class="network-note">Node positions and line width do not indicate biological similarity, efficacy, or evidence confidence. Dragged positions are saved for this report.</p>
    <div v-if="graph.nodes.length" class="network-mobile-list" aria-label="Network relations">
      <button v-for="edge in graph.edges" :key="edge.id" type="button" @click="selectEdge(edge)">
        <strong>{{ nodeLabel(edge.source) }}</strong><span>{{ edge.relation }}</span><strong>{{ nodeLabel(edge.target) }}</strong>
      </button>
      <button v-for="node in graph.nodes.filter((item) => !graph.edges.some((edge) => edge.source === item.id || edge.target === item.id))" :key="node.id" type="button" @click="selectNode(node)">
        <strong>{{ node.label }}</strong><span>No visible relations</span>
      </button>
    </div>
    <details v-if="graph.nodes.length">
      <summary>Nodes and relations (keyboard accessible)</summary>
      <ul class="evidence-list">
        <li v-for="node in graph.nodes" :key="node.id">
          <button type="button" :aria-pressed="highlighted(node)" @click="selectNode(node)">
            {{ node.label }}{{ node.is_anchor ? ' (current input)' : '' }}
          </button>
        </li>
        <li v-for="edge in graph.edges" :key="edge.id">
          <button type="button" :aria-pressed="highlighted(edge)" @click="selectEdge(edge)">
            {{ nodeLabel(edge.source) }} → {{ nodeLabel(edge.target) }}: {{ edge.relation }}
          </button>
        </li>
      </ul>
    </details>
    <p class="network-source-note">Select a node or relation to open its traceable evidence in the workbench detail panel.</p>
  </section>
</template>

<script setup>
import { computed, onErrorCaptured, shallowRef, ref, watch } from 'vue'
import { use } from 'echarts/core'
import { GraphChart } from 'echarts/charts'
import { TooltipComponent } from 'echarts/components'
import { CanvasRenderer } from 'echarts/renderers'
import VChart from 'vue-echarts'
import {
  adaptEvidenceNetwork,
  buildNetworkOption,
  captureNetworkLayout,
  draggedNetworkNode,
  emptyLayout,
  hasSelectedEvidence,
  loadNetworkLayout,
  networkCanvasHeight,
  pinDraggedNetworkNode,
  removeNetworkLayout,
  saveNetworkLayout,
} from './evidenceNetworkAdapter.js'

use([GraphChart, CanvasRenderer, TooltipComponent])
const props = defineProps({
  view: { type: Object, required: true },
  selectedIds: { type: Array, default: () => [] },
  reportId: { type: String, default: '' },
})
const emit = defineEmits(['select-evidence'])
const chart = shallowRef(null)
const layout = shallowRef(emptyLayout())
const chartKey = ref(0)
const showHypotheses = ref(false)
const graphError = ref(false)
const storageWarning = ref(false)
const focusedNodeId = ref('')
let draggingId = null
const reportKey = computed(
  () => props.view?.report?.report_id || props.view?.report_id || props.reportId,
)
const graph = computed(() =>
  adaptEvidenceNetwork(props.view, {
    showHypotheses: showHypotheses.value,
    strictReport: !!(reportKey.value || props.view?.report || props.view?.evidence_index),
  }),
)
const canvasHeight = computed(() => networkCanvasHeight(graph.value))
const option = computed(() => buildNetworkOption(graph.value, props.selectedIds, layout.value, focusedNodeId.value))
function storage() {
  try {
    return globalThis.localStorage
  } catch {
    return undefined
  }
}
watch(
  reportKey,
  () => {
    layout.value = loadNetworkLayout(storage(), reportKey.value)
    showHypotheses.value = false
    graphError.value = false
    storageWarning.value = false
    focusedNodeId.value = ''
    draggingId = null
    chartKey.value++
  },
  { immediate: true, flush: 'sync' },
)
onErrorCaptured(() => {
  graphError.value = true
  return false
})

function rememberLayout() {
  if (!chart.value?.chart || graphError.value) return
  try {
    // Mutate the shallow value without triggering another force-layout render.
    Object.assign(
      layout.value,
      captureNetworkLayout(chart.value.chart, graph.value.nodes, layout.value),
    )
    if (reportKey.value)
      storageWarning.value = !saveNetworkLayout(storage(), reportKey.value, layout.value)
  } catch {
    graphError.value = true
  }
}
function toggleFixed() {
  rememberLayout()
  layout.value = { ...layout.value, fixed: !layout.value.fixed, pinnedIds: [] }
  if (reportKey.value)
    storageWarning.value = !saveNetworkLayout(storage(), reportKey.value, layout.value)
}
function releasePinned() {
  rememberLayout()
  layout.value = { ...layout.value, pinnedIds: [] }
  if (reportKey.value)
    storageWarning.value = !saveNetworkLayout(storage(), reportKey.value, layout.value)
}
function startDrag(event) {
  draggingId = draggedNetworkNode(chart.value?.chart, event?.target)
}
function finishDrag() {
  const id = draggingId
  draggingId = null
  if (!id || !graph.value.nodes.some((node) => node.id === id)) return
  if (!pinDraggedNetworkNode(chart.value?.chart, id)) return
  rememberLayout()
  layout.value = { ...layout.value, pinnedIds: [...new Set([...layout.value.pinnedIds, id])] }
  if (reportKey.value)
    storageWarning.value = !saveNetworkLayout(storage(), reportKey.value, layout.value)
}
function resetLayout() {
  storageWarning.value = !removeNetworkLayout(storage(), reportKey.value)
  layout.value = emptyLayout()
  graphError.value = false
  chartKey.value++
}
function fitNetwork() {
  layout.value = { ...layout.value, center: undefined, zoom: 1 }
  chartKey.value++
  if (reportKey.value)
    storageWarning.value = !saveNetworkLayout(storage(), reportKey.value, layout.value)
}
function showAll() {
  focusedNodeId.value = ''
  emit('select-evidence', [])
}
const highlighted = (item) => hasSelectedEvidence(item, props.selectedIds)
const nodeLabel = (id) => graph.value.nodes.find((node) => node.id === id)?.label || id
function selectNode(node) {
  focusedNodeId.value = node.id
  emit('select-evidence', [...node.evidence_unit_ids])
}
function selectEdge(edge) {
  focusedNodeId.value = ''
  emit('select-evidence', [...edge.evidence_unit_ids])
}
function selectGraphItem(event) {
  if (event?.dataType === 'node') {
    const node = graph.value.nodes.find((item) => item.id === event.data?.id)
    if (node) selectNode(node)
  } else if (event?.dataType === 'edge') {
    const edge = graph.value.edges.find((item) => item.id === event.data?.id)
    if (edge) selectEdge(edge)
  }
}
</script>

<style scoped>
.evidence-network {
  width: 100%;
  min-height: 620px;
}
.network-stage {
  margin-top: 16px;
  overflow: hidden;
  border: 1px solid #dae7e8;
  border-radius: 18px;
  background-color: #f8fbfa;
  background-image: radial-gradient(#dce9e8 0.7px, transparent 0.7px);
  background-size: 20px 20px;
}
.network-empty { display: grid; gap: 6px; margin-top: 16px; padding: 24px; border: 1px dashed #b9d1d0; border-radius: 14px; background: #f5faf8; color: #244653; }
.network-empty span { color: #617882; font-size: 12px; }
.network-lanes {
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  gap: 16px;
  padding: 14px 26px;
  border-bottom: 1px solid #e0ebeb;
  background: rgba(255, 255, 255, .86);
  color: #526c75;
  font-size: 11px;
  font-weight: 700;
  letter-spacing: .08em;
  text-align: center;
  text-transform: uppercase;
}
.network-topbar, .network-options { display: flex; align-items: center; justify-content: space-between; gap: 16px; }
.network-eyebrow { margin: 0; color: #17756f; font-size: 11px; font-weight: 700; letter-spacing: .12em; text-transform: uppercase; }
.network-count { margin: 3px 0 0; color: #244653; font-size: 15px; font-weight: 650; }
.network-controls {
  display: flex;
  flex-wrap: wrap;
  justify-content: flex-end;
  gap: 7px;
}
.network-options { margin-top: 12px; color: #60737b; font-size: 12px; }
.network-toggle { display: inline-flex; align-items: center; gap: 6px; color: #304c57; white-space: nowrap; }
.network-legend { display: flex; flex-wrap: wrap; gap: 10px 18px; padding: 16px 2px 4px; color: #435e68; font-size: 11px; }
.network-legend span { display: inline-flex; align-items: center; gap: 7px; }
.node-key { width: 13px; height: 13px; border: 2px solid; border-radius: 4px; }
.input-key { border-color: #146f68; background: #f3faf8; }
.object-key { border-color: #426b91; background: #f4f8fc; }
.case-key { border-color: #a66224; background: #fff8f0; }
.line-key { width: 20px; border-top: 2px solid #839aa5; }
.dashed-key { border-top-style: dashed; }
.dotted-key { border-top: 2px dotted #9472aa; }
.network-note, .network-source-note { margin: 8px 2px 0; color: #60737b; font-size: 11px; line-height: 1.5; }
.network-mobile-list { display: none; }
.evidence-list {
  padding-left: 20px;
  overflow-wrap: anywhere;
}
.evidence-list li {
  margin-bottom: 8px;
  padding: 4px;
}
.evidence-list .selected {
  background: #e2f4ef;
  border-left: 3px solid #138b7b;
}
button {
  cursor: pointer;
  padding: 7px 11px;
  color: #244059;
  background: #fff;
  border: 1px solid #cbdcde;
  border-radius: 8px;
  max-width: 100%;
  overflow-wrap: anywhere;
  font-size: 12px;
}
button:hover { border-color: #17756f; background: #f2faf7; }
button:disabled { cursor: default; opacity: .5; background: #f7f9f9; }
button[aria-pressed='true'] {
  background: #e2f4ef;
  border-color: #138b7b;
}
button:focus-visible,
summary:focus-visible,
input:focus-visible {
  outline: 3px solid #477ce2;
  outline-offset: 3px;
}
summary {
  cursor: pointer;
  padding: 6px 0;
}
@media (max-width: 760px) {
  .network-topbar, .network-options { align-items: flex-start; flex-direction: column; }
  .network-controls { justify-content: flex-start; }
  .network-stage { display: none; }
  .network-mobile-list { display: grid; gap: 8px; margin-top: 16px; }
  .network-mobile-list button { display: grid; gap: 3px; width: 100%; padding: 12px; text-align: left; }
  .network-mobile-list span { color: #58747f; font-size: 11px; }
}
</style>
