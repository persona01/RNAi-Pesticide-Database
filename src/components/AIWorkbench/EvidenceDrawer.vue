<template>
  <aside class="evidence-drawer" aria-label="Evidence details">
    <header><h2>Evidence details</h2><button type="button" @click="emit('close')">Close evidence details</button></header>
    <p v-if="!entries.length">Select a report citation, node, or relation to inspect its evidence.</p>
    <article v-for="(entry, index) in entries" :key="entry.evidence_unit_id ?? index">
      <h3>{{ entry.evidence_unit_id ?? 'Evidence ID not provided' }}</h3>
      <p v-if="entry.demo" class="notice">Synthetic demonstration evidence; the database record has not been verified.</p>
      <dl>
        <dt>Execution evidence / source type</dt><dd>{{ entry.evidence_id ?? 'Not provided' }} / {{ formatReportValue(entry.source_kind, 'source_kind') }}</dd>
        <dt>Source reference</dt><dd>{{ formatReportValue(entry.source_ref ?? entry.source ?? entry.source_details) }}</dd>
        <dt>Traceable location</dt><dd>{{ formatReportValue(entry.source_locators ?? entry.locators ?? entry.locator) }}</dd>
        <dt>Source text / result</dt><dd>{{ formatReportValue(entry.source_excerpt ?? entry.excerpt ?? entry.result ?? entry.statement ?? entry.content?.data ?? entry.content) }}</dd>
        <dt>Positive-effect basis</dt><dd>{{ formatReportValue(entry.positive_basis ?? entry.content?.positive_basis) }}</dd>
        <dt>Experimental conditions</dt><dd>{{ formatReportValue(entry.conditions) }}</dd>
        <dt>Computation method and parameters</dt><dd>{{ formatReportValue(entry.execution_parameters ?? entry.parameters ?? entry.method) }}</dd>
        <dt>Computation scope / source record</dt><dd>{{ formatReportValue(entry.provenance ?? entry.computation ?? entry.executions) }}</dd>
        <dt>Limitations</dt><dd>{{ formatReportValue(entry.limitations) }}</dd>
      </dl>
      <h4>Supported findings</h4>
      <p v-if="!getSupportedFindings(entry, findings).length">No associated finding.</p>
      <ul><li v-for="finding in getSupportedFindings(entry, findings)" :key="finding.id">{{ formatReportValue(finding.claim_type, 'claim_type') }}: {{ finding.statement }}<p>Conditions: {{ formatReportValue(finding.conditions) }}</p><p>Limitations: {{ formatReportValue(finding.limitations) }}</p></li></ul>
      <button type="button" @click="emit('open-source', entry)">Open source</button>
      <button v-if="entry.evidence_unit_id && !entry.demo" type="button" @click="emit('use-in-next-analysis', entry.evidence_unit_id)">Use in next analysis</button>
      <button v-if="getDatabaseCaseSource(entry)" type="button" @click="emit('add-case', getDatabaseCaseSource(entry))">Add to next comparison</button>
      <p v-else>This evidence has no database case reference that the server can verify.</p>
    </article>
  </aside>
</template>

<script setup>
import { formatReportValue, getDatabaseCaseSource, getSupportedFindings } from './reportView.js'
defineProps({ entries: { type: Array, default: () => [] }, findings: { type: Array, default: () => [] } })
const emit = defineEmits(['close', 'open-source', 'add-case', 'use-in-next-analysis'])
</script>

<style scoped>
.evidence-drawer { padding: 16px; color: var(--ui-text); overflow-wrap: anywhere; }
header { display: flex; align-items: center; justify-content: space-between; gap: 12px; }
h2, h3 { font-size: 1.15rem; line-height: 1.5; }
article { padding: 12px 0; border-top: 1px solid #d9e2ec; }
dt { margin-top: 12px; font-weight: 600; }
dd { margin: 4px 0; white-space: pre-wrap; }
button { cursor: pointer; padding: 6px 10px; margin: 4px; color: var(--ui-text); background: white; border: 1px solid #829ab1; border-radius: 5px; }
button:focus-visible { outline: 3px solid #1765ad; outline-offset: 2px; }
.notice { background: #fff4d6; padding: 10px; }
</style>
