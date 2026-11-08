<template>
  <article class="analysis-report" aria-label="Analysis report">
    <p v-if="!artifact?.report" class="empty">No analysis report is available.</p>
    <template v-else>
      <section v-for="(section, index) in sections" :key="section.id || index" :aria-labelledby="`${section.id || index}-title`">
        <h2 :id="`${section.id || index}-title`">{{ index + 1 }}. {{ section.title }}</h2>

        <template v-if="section.id === 'paper_overview' || section.id === 'experiment_overview'">
          <p class="summary">{{ section.summary }}</p>
          <figure v-for="chart in section.charts || []" :key="chart.kind" class="effect-chart">
            <h3>{{ chart.title }}</h3>
            <p class="conditions">{{ chart.treatment }}<template v-if="chart.conditions"> · {{ chart.conditions }}</template></p>
            <EffectChart :chart="chart" />
            <figcaption>{{ chart.caption }}</figcaption>
          </figure>
          <template v-if="section.conclusion">
            <h3 class="label">Supported conclusion</h3>
            <p class="summary">{{ section.conclusion }}</p>
          </template>
          <template v-if="section.gaps">
            <h3 class="label">Not established</h3>
            <p class="summary">{{ section.gaps }}</p>
          </template>
        </template>

        <template v-else-if="section.id === 'paper_methods'">
          <div class="method-table-scroll">
            <table>
              <thead><tr><th>Aspect</th><th>Methods</th><th>Assessment</th></tr></thead>
              <tbody><tr v-for="row in section.methods" :key="row.aspect">
                <th scope="row">{{ labels[row.aspect] || row.aspect }}</th><td>{{ row.description }}</td><td>{{ row.evaluation }}</td>
              </tr></tbody>
            </table>
          </div>
          <template v-if="section.conclusion">
            <h3 class="label">Supported conclusion</h3>
            <p class="summary">{{ section.conclusion }}</p>
          </template>
          <template v-if="section.gaps">
            <h3 class="label">Not established</h3>
            <p class="summary">{{ section.gaps }}</p>
          </template>
        </template>

        <p v-else-if="section.summary" class="summary">{{ section.summary }}</p>
      </section>

      <section v-if="showGraph" id="association-knowledge-graph" aria-labelledby="knowledge-graph-title">
        <h2 id="knowledge-graph-title">{{ sections.length + 1 }}. Association Knowledge Graph</h2>
        <slot name="knowledge-graph" />
      </section>
    </template>
  </article>
</template>

<script setup>
import { computed } from 'vue'
import EffectChart from './EffectChart.vue'
const props = defineProps({ artifact: { type: Object, default: null }, model: { type: Object, required: true } })
const labels = { biological_effect: 'Biological effects', dose_and_time: 'Dose and observation time', statistics: 'Statistical analysis', use_conditions: 'Application conditions' }

// The server decides which sections a report has: a paper report, an experiment
// report, or the assistant's evidence report. The component only renders them.
const sections = computed(() => {
  const fromServer = props.artifact?.sections
  if (Array.isArray(fromServer) && fromServer.length) return fromServer
  return fallbackSections.value
})

const fallbackSections = computed(() => {
  const paper = paperAnalysis.value
  if (paper) {
    return [
      { id: 'paper_overview', title: paper.charts?.length ? 'Paper overview and effect charts' : 'Paper overview',
        summary: paper.summary, charts: paper.charts || [] },
      { id: 'paper_methods', title: 'Experimental methods and assessment',
        methods: paper.methods || [], conclusion: paper.conclusion, gaps: paper.gaps },
    ]
  }
  const experiment = experimentAnalysis.value
  if (experiment) {
    return [{ id: 'experiment_overview', title: 'Experiment overview and assessment',
      summary: experiment.summary, conclusion: experiment.conclusion, gaps: experiment.gaps }]
  }
  return []
})

// Older reports stored paper analysis without an English check; keep the guard.
const paperAnalysis = computed(() => {
  const value = props.artifact?.report?.paper_analysis
  if (value && !hasCjk(value)) return value
  if (!value) return null
  return {
    summary: 'This older report is not available in English. Generate a new report to view the English paper overview.',
    methods: Object.keys(labels).map(aspect => ({ aspect,
      description: 'This older report does not contain a methods summary.',
      evaluation: 'The extracted information is insufficient for an assessment.' })),
    conclusion: 'Generate a new report to view the supported conclusion.',
    gaps: 'Generate a new report to view what the paper does not establish.',
    charts: [],
  }
})
const experimentAnalysis = computed(() => {
  const value = props.artifact?.report?.experiment_analysis
  return value && !hasCjk(value) ? value : null
})
const showGraph = computed(() => Boolean(props.artifact?.report?.paper_analysis))

function hasCjk(value) {
  return /[\u3400-\u9fff\uf900-\ufaff\u3040-\u30ff\uac00-\ud7af]/.test(JSON.stringify(value))
}
</script>

<style scoped>
.analysis-report { color: var(--ui-text); overflow-wrap: anywhere; }
.analysis-report > section + section { border-top: 1px solid var(--ui-border); margin-top: 26px; padding-top: 22px; }
h2 { font-size: 20px; line-height: 1.5; font-weight: 600; margin: 0 0 16px; }
h3 { font-size: 16px; line-height: 1.5; margin: 0 0 6px; }
.summary, .assessment { font-size: 15px; line-height: 1.95; white-space: pre-line; margin: 0; }
.label { font-size: 14px; font-weight: 600; color: var(--ui-text-muted); margin: 18px 0 6px; }
.effect-chart { margin: 24px 0 0; padding: 16px; border: 1px solid var(--ui-border); border-radius: 10px; }
.conditions, figcaption { font-size: 13px; line-height: 1.7; color: var(--ui-text-muted); }
.method-table-scroll { overflow-x: auto; }
.directions { margin: 0; padding-left: 22px; }
.directions > li + li { margin-top: 18px; }
.directions .statement { font-size: 15px; line-height: 1.9; margin: 0 0 8px; font-weight: 600; }
.directions dl { margin: 0; font-size: 14px; line-height: 1.8; }
.directions dt { font-weight: 600; color: var(--ui-text-muted); margin-top: 6px; }
.directions dd { margin: 0; }
table { width: 100%; border-collapse: collapse; font-size: 14px; line-height: 1.8; }
th, td { border: 1px solid var(--ui-border); padding: 12px; text-align: left; vertical-align: top; }
thead { background: #f3f7f3; } tbody th { min-width: 95px; font-weight: 600; }
td { min-width: 160px; } .empty { color: #607487; }
</style>
