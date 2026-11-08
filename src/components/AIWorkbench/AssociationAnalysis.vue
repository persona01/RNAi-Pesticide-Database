<template>
  <div class="association-analysis" aria-label="Association Knowledge Graph">
    <section class="graph-panel" aria-label="Paper record selection and match graph">
      <p v-if="networkError" class="error" role="alert">{{ networkError }} <button type="button" @click="emit('retry-network')">Reload</button></p>
      <template v-else>
        <MatchOverviewNetwork :network="network" :focused-id="selectedPaperId" :record-links="recordLinks"
          @select-node="emit('select-paper', $event)" @open-paper="emit('open-paper', $event)" />
        <!-- The selector sits under the graph: the record chosen here drives the
             comparison and the improvement items below, so it must read as a
             switch of the current record, not as a figure control. -->
        <q-select class="record-switch" :model-value="selectedPaperId" :options="paperOptions" emit-value map-options
          dense outlined clearable label="Record shown in comparisons and improvements"
          :disable="!paperOptions.length" @update:model-value="emit('select-paper', $event || '')" />
      </template>
    </section>
    <NetworkEfficacyAnalysis v-if="network?.analysis" :analysis="network.analysis" :selected-source-id="selectedPaperId"
      :busy="analysisBusy" :error="analysisError"
      @select-node="emit('select-paper', $event)" @retry="emit('retry-analysis')" />
  </div>
</template>

<script setup>
import { computed } from 'vue'
import MatchOverviewNetwork from 'src/components/DataAssociation/MatchOverviewNetwork.vue'
import NetworkEfficacyAnalysis from './NetworkEfficacyAnalysis.vue'

const props = defineProps({ model: { type: Object, required: true }, network: { type: Object, default: null }, selectedPaperId: { type: String, default: '' },
  recordLinks: { type: Object, default: () => ({}) },
  networkError: { type: String, default: '' }, analysisBusy: Boolean, analysisError: { type: String, default: '' } })
const emit = defineEmits(['select-paper', 'use-in-next-analysis', 'retry-network', 'retry-analysis', 'open-paper'])
const paperOptions = computed(() => (props.network?.nodes || []).filter((node) => node.kind === 'paper')
  .map((node) => ({ value: node.id, label: node.label })))
</script>

<style scoped>
.association-analysis { display: grid; grid-template-columns: minmax(0, 1fr); min-width: 0; gap: 26px; color: var(--ui-text); font-size: 15px; line-height: 1.95; }
.graph-panel { min-width: 0; }
.record-switch { margin-top: 14px; }
.error { color: #a54838; padding: 16px; }
</style>
