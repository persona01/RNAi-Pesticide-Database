<template>
  <article class="analysis-report" aria-label="Analysis report">
    <p v-if="!artifact?.report" class="empty">No analysis report is available.</p>
    <template v-else>
      <section aria-labelledby="paper-overview-title">
        <h2 id="paper-overview-title">1. Paper overview and effect charts</h2>
        <p class="summary">{{ paper.summary }}</p>
        <figure v-for="chart in paper.charts || []" :key="chart.kind" class="effect-chart">
          <h3>{{ chart.title }}</h3>
          <p class="conditions">{{ chart.treatment }}<template v-if="chart.conditions"> · {{ chart.conditions }}</template></p>
          <EffectChart :chart="chart" />
          <figcaption>{{ chart.caption }}</figcaption>
        </figure>
      </section>
      <section aria-labelledby="paper-methods-title">
        <h2 id="paper-methods-title">2. Experimental methods and assessment</h2>
        <div class="method-table-scroll">
          <table>
            <thead><tr><th>Aspect</th><th>Methods</th><th>Assessment</th></tr></thead>
            <tbody><tr v-for="row in paper.methods" :key="row.aspect">
              <th scope="row">{{ labels[row.aspect] }}</th><td>{{ row.description }}</td><td>{{ row.evaluation }}</td>
            </tr></tbody>
          </table>
        </div>
        <p class="assessment">{{ paper.assessment }}</p>
      </section>
    </template>
  </article>
</template>

<script setup>
import { computed } from 'vue'
import EffectChart from './EffectChart.vue'
const props = defineProps({ artifact: { type: Object, default: null }, model: { type: Object, required: true } })
const labels = { biological_effect: 'Biological effects', dose_and_time: 'Dose and observation time', statistics: 'Statistical analysis', use_conditions: 'Application conditions' }
const paper = computed(() => {
  const value = props.artifact?.report?.paper_analysis
  if (value && !/[\u3400-\u9fff\uf900-\ufaff\u3040-\u30ff\uac00-\ud7af]/.test(JSON.stringify(value))) return value
  return {
  summary: 'This older report is not available in English. Generate a new report to view the English paper overview.',
  methods: Object.keys(labels).map(aspect => ({ aspect, description: 'This older report does not contain a methods summary.', evaluation: 'The extracted information is insufficient for an assessment.' })),
  assessment: 'Generate a new report to view the paper overview and methods assessment in English.', charts: [],
  }
})
</script>

<style scoped>
.analysis-report { color: #243b53; overflow-wrap: anywhere; }
section + section { border-top: 1px solid #e1e9e5; margin-top: 26px; padding-top: 22px; }
h2 { font-size: 20px; line-height: 1.5; font-weight: 650; margin: 0 0 16px; }
h3 { font-size: 16px; line-height: 1.5; margin: 0 0 6px; }
.summary, .assessment { font-size: 15px; line-height: 1.95; white-space: pre-line; margin: 0; }
.assessment { margin-top: 18px; }
.effect-chart { margin: 24px 0 0; padding: 16px; border: 1px solid #e1e9e5; border-radius: 10px; }
.conditions, figcaption { font-size: 13px; line-height: 1.7; color: #526779; }
.method-table-scroll { overflow-x: auto; }
table { width: 100%; border-collapse: collapse; font-size: 14px; line-height: 1.8; }
th, td { border: 1px solid #dfe8e3; padding: 12px; text-align: left; vertical-align: top; }
thead { background: #f3f7f5; } tbody th { min-width: 95px; font-weight: 600; }
td { min-width: 160px; } .empty { color: #607487; }
</style>
