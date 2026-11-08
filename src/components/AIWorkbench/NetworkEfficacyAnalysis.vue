<template>
  <section class="efficacy-analysis" aria-label="Efficacy comparison and improvement suggestions">
    <header><h3>Efficacy comparison and improvement suggestions</h3><span>{{ analysis.scope.candidate_records }} public records searched</span></header>
    <p class="intro">Compare actual experimental conditions. Evaluate biological effects and molecular endpoints separately. Each assessment links to the corresponding records.</p>
    <h4>Relative efficacy</h4>
    <div class="table-scroll"><table><thead><tr><th>Paper record</th><th>Endpoint and value</th><th>Comparison</th></tr></thead><tbody>
      <tr v-for="(position, index) in visiblePositions" :key="index"><td><button type="button" @click="emit('select-node', position.source_id)">{{ position.source_label }}</button></td><td>{{ position.endpoint }}<template v-if="position.value !== null"> · {{ position.value }}{{ position.unit }}</template></td><td>{{ position.text }}</td></tr>
    </tbody></table></div>
    <button v-if="analysis.positions.length > 3" class="expand-positions" type="button" @click="showAllPositions = !showAllPositions">{{ showAllPositions ? 'Show fewer records' : `View all ${analysis.positions.length} endpoint comparisons` }}</button>
    <h4>Strengths and limitations</h4>
    <div class="table-scroll"><table><thead><tr><th>Assessment</th><th>Basis</th></tr></thead><tbody>
      <template v-for="(items, kind) in { 'Strengths': analysis.strengths, 'Limitations': analysis.weaknesses }" :key="kind">
        <tr v-for="item in items.slice(0, 3)" :key="item.comparison_id"><th>{{ kind }}</th><td><button type="button" @click="showEvidence(item.comparison_id)">{{ item.text }}</button></td></tr>
        <tr v-if="!items.length"><th>{{ kind }}</th><td>Comparable data are insufficient for an assessment.</td></tr>
      </template>
    </tbody></table></div>
    <h4>Improvements to prioritize for testing</h4>
    <p class="record-scope" v-if="selectedLabel">Shown for <strong>{{ selectedLabel }}</strong>. Switch records in the graph or the selector below it.</p>
    <p v-if="busy" role="status">Selecting suggestions based on database records. Calculated comparisons remain available.</p>
    <p v-if="error" class="error" role="alert">{{ error }} <button type="button" @click="emit('retry')">Retry suggestion analysis</button></p>
    <p v-if="!visibleSuggestions.length && !busy && !error" class="note">{{ emptyReason }}</p>
    <div v-else-if="visibleSuggestions.length" class="table-scroll"><table><thead><tr><th>Suggestion</th><th>Database evidence</th><th>How to test</th></tr></thead><tbody>
      <tr v-for="item in visibleSuggestions" :key="item.id"><td>{{ item.suggestion }}<p class="note">{{ matchNote(item) }}</p></td><td><button type="button" @click="showEvidence(item.comparison_id)">{{ item.basis }}</button></td><td>{{ item.validation }}<p v-if="item.limitations.length" class="note">{{ item.limitations.join('；') }}</p></td></tr>
    </tbody></table></div>
    <details><summary>Comparison details and scope ({{ analysis.comparisons.length }} comparisons)</summary>
      <ul><li v-for="limit in analysis.limits" :key="limit">{{ limit }}</li></ul>
      <div class="pagination"><button type="button" :disabled="page === 0" @click="page--">Previous</button><span>{{ page + 1 }} / {{ pageCount }} · 20 per page</span><button type="button" :disabled="page + 1 >= pageCount" @click="page++">Next</button></div>
      <div class="table-scroll"><table><thead><tr><th>Paper / database record</th><th>Endpoint</th><th>Paper / reference</th><th>Comparability</th><th>Source</th></tr></thead><tbody>
        <tr v-for="item in visibleComparisons" :key="item.id" :class="{ active: evidenceId === item.id }" :data-comparison-id="item.id"><td><button type="button" @click="emit('select-node', item.source_id)">{{ item.source_label }}</button><br/><button type="button" @click="emit('select-node', item.database_id)">{{ item.database_label }}</button></td><td>{{ item.endpoint }}</td><td>{{ item.source_value ?? 'Not reported' }} / {{ item.database_value ?? 'Not reported' }} {{ item.unit }}</td><td>{{ item.comparable ? 'Comparable conditions; descriptive numerical differences only' : item.reasons.join('；') }}</td><td>{{ item.reference || 'Source unavailable' }}<details><summary>Original data and conditions</summary><p>Paper: {{ item.source_original || 'No explicit numeric value extracted' }}</p><p>Reference: {{ item.database_original || 'No explicit numeric value extracted' }}</p><dl><template v-for="(label, key) in conditionLabels" :key="key"><dt>{{ label }}</dt><dd>{{ item.source_conditions[key] || 'Not reported' }} / {{ item.database_conditions[key] || 'Not reported' }}</dd></template></dl></details></td></tr>
      </tbody></table></div>
    </details>
  </section>
</template>
<script setup>
import { computed, nextTick, ref, watch } from 'vue'
const props = defineProps({ analysis: { type: Object, required: true }, selectedSourceId: { type: String, default: '' },
  busy: Boolean, error: { type: String, default: '' } })
const emit = defineEmits(['select-node', 'retry'])
const evidenceId = ref('')
const showAllPositions = ref(false)
const visiblePositions = computed(() => showAllPositions.value ? props.analysis.positions : props.analysis.positions.slice(0, 3))
const scopedSourceId = computed(() => props.selectedSourceId || (props.analysis.per_source?.[0]?.source_id ?? ''))
const scopedSource = computed(() => (props.analysis.per_source || []).find((item) => item.source_id === scopedSourceId.value) || null)
const selectedLabel = computed(() => scopedSource.value?.source_label || '')
const visibleSuggestions = computed(() => (props.analysis.suggestions || [])
  .filter((item) => !scopedSourceId.value || item.source_id === scopedSourceId.value))
const emptyReason = computed(() => {
  const source = scopedSource.value
  if (!source) return 'No extracted record is selected.'
  const matches = source.matches || {}
  if (!matches.strong && !matches.medium) {
    return matches.weak
      ? 'Only weak matches are available for this record (delivery method or sequence only), so no improvement is suggested.'
      : 'No public record matches this record yet.'
  }
  if (!source.endpoints.length) {
    return 'No single-endpoint percentage was extracted from this record, so its effect cannot be compared with public records.'
  }
  return `Matching public records exist (${source.endpoints.join(', ')}), but none reports the same endpoint with comparable conditions yet.`
})
function matchNote(item) {
  if (item.match_strength !== 'strong') {
    return `Matched on ${(item.matched_categories || []).join(', ') || 'a shared field'} only; treat this as a lead, not a comparison.`
  }
  return `Matched on ${(item.matched_categories || []).join(', ')}.`
}
const page = ref(0)
const pageCount = computed(() => Math.max(1, Math.ceil(props.analysis.comparisons.length / 20)))
const visibleComparisons = computed(() => props.analysis.comparisons.slice(page.value * 20, page.value * 20 + 20))
watch(() => props.analysis, () => { page.value = 0; evidenceId.value = ''; showAllPositions.value = false })
const conditionLabels = { species: 'Target species', stage: 'Developmental stage', application: 'Application method', dose: 'Dose', time: 'Observation time', exposure: 'Exposure duration', environment: 'Experimental environment', control: 'Control', gene: 'Target gene', delivery: 'Delivery material' }
async function showEvidence(id) {
  evidenceId.value = id
  const index = props.analysis.comparisons.findIndex((item) => item.id === id)
  if (index >= 0) page.value = Math.floor(index / 20)
  await nextTick()
  const row = document.querySelector(`[data-comparison-id="${CSS.escape(id)}"]`)
  const details = row?.closest('section > details')
  if (details) details.open = true
  row?.scrollIntoView({ behavior: 'smooth', block: 'center' })
}
</script>
<style scoped>
.efficacy-analysis { min-width: 0; color: var(--ui-text); font-size: 15px; line-height: 1.95; }
header { display: flex; flex-wrap: wrap; justify-content: space-between; gap: 12px; align-items: baseline; } h3 { margin: 0; font-size: 16px; line-height: 1.5; } header span, .intro, .note, .record-scope { color: #6c7f72; font-size: 13px; } h4 { font-size: 16px; line-height: 1.5; margin: 24px 0 10px; }
.table-scroll { overflow: auto; } table { font-size: 14px; line-height: 1.8; width: 100%; border-collapse: collapse; min-width: 520px; } th, td { text-align: left; vertical-align: top; border: 1px solid var(--ui-border); padding: 12px; overflow-wrap: anywhere; } th { background: #f3f7f3; font-weight: 600; } td { min-width: 110px; } button { text-align: left; font: inherit; cursor: pointer; border: 0; padding: 0; background: transparent; color: var(--ui-primary-dark); text-decoration: underline; text-underline-offset: 3px; } button:focus-visible, summary:focus-visible { outline: 3px solid #829fc5; }
details { margin-top: 16px; } summary { cursor: pointer; } .active { background: #eff7ee; } .error { color: #a54838; } dl { min-width: 200px; } dt { font-weight: 600; } dd { margin: 0 0 6px; }
.pagination { display: flex; gap: 16px; align-items: center; margin: 14px 0; } button:disabled { color: #9ba69e; cursor: default; }

</style>

