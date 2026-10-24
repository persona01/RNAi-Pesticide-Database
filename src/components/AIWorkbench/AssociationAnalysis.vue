<template>
  <article class="association-analysis" aria-label="Database match overview">
    <section class="graph-panel" aria-label="Paper record selection and match graph">
      <q-select :model-value="selectedPaperId" :options="paperOptions" emit-value map-options dense outlined clearable
        label="Locate a paper record (keep the full network)" :disable="!paperOptions.length" @update:model-value="emit('select-paper', $event || '')" />
      <p v-if="networkError" class="error" role="alert">{{ networkError }} <button type="button" @click="emit('retry-network')">Reload</button></p>
      <MatchOverviewNetwork v-else :network="network" :focused-id="selectedPaperId" @select-node="emit('select-paper', $event)" @open-database="emit('open-database', $event)" />
    </section>
    <NetworkEfficacyAnalysis v-if="network?.analysis" :analysis="network.analysis" :busy="analysisBusy" :error="analysisError"
      @select-node="emit('select-paper', $event)" @retry="emit('retry-analysis')" />
  </article>
</template>

<script setup>
import { computed } from 'vue'
import MatchOverviewNetwork from 'src/components/DataAssociation/MatchOverviewNetwork.vue'
import NetworkEfficacyAnalysis from './NetworkEfficacyAnalysis.vue'

const props = defineProps({ model: { type: Object, required: true }, network: { type: Object, default: null }, selectedPaperId: { type: String, default: '' },
  networkError: { type: String, default: '' }, analysisBusy: Boolean, analysisError: { type: String, default: '' } })
const emit = defineEmits(['select-paper', 'use-in-next-analysis', 'retry-network', 'retry-analysis', 'open-database'])
const paperOptions = computed(() => (props.network?.nodes || []).filter((node) => node.kind === 'paper')
  .map((node) => ({ value: node.id, label: node.label })))
</script>

<style scoped>
.association-analysis { display: grid; grid-template-columns: minmax(0, 1fr); min-width: 0; gap: 18px; color: #243b53; }
.graph-panel { min-width: 0; border: 1px solid #d9e2ec; border-radius: 14px; padding: 16px; background: #fff; }
.error { color: #a54838; padding: 16px; }
</style>
