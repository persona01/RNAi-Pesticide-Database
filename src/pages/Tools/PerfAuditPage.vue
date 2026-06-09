<template>
  <q-page class="perf-audit-page q-pa-lg">
    <div class="audit-shell">
      <section class="hero-panel">
        <div class="hero-copy">
          <div class="eyebrow">Performance audit</div>
          <h1>Front-end performance audit console</h1>
          <p>
            Live sample page initialization, route switching, async chunk loading, and
            first-data timing from the in-app performance tracker.
          </p>
        </div>

        <div class="hero-controls">
          <div class="toggle-row">
            <q-toggle v-model="liveEnabled" color="positive" label="Live updates" />
            <q-toggle v-model="showRawEvents" color="primary" label="Show raw events" />
          </div>

          <div class="action-row">
            <q-btn color="primary" unelevated icon="refresh" label="Refresh" @click="refreshSnapshot" />
            <q-btn color="grey-8" outline icon="delete_sweep" label="Clear" @click="clearSnapshot" />
            <q-btn color="secondary" outline icon="summarize" label="Print summary" @click="printSummary" />
            <q-btn color="accent" outline icon="download" label="Export JSON" @click="exportJson" />
          </div>
        </div>
      </section>

      <section class="status-strip">
        <q-banner class="audit-banner">
          <template #avatar>
            <q-icon name="insights" color="positive" />
          </template>
          <div class="banner-copy">
            <strong>{{ totalEvents }}</strong> events captured across
            <strong>{{ summaryRows.length }}</strong> grouped timings.
            <span v-if="activeTransitions.length" class="q-ml-sm">
              {{ activeTransitions.length }} route transition(s) still active.
            </span>
            <span v-else class="q-ml-sm">No active route transitions.</span>
          </div>
        </q-banner>
      </section>

      <section class="metric-grid">
        <article class="metric-card metric-card--primary">
          <div class="metric-label">Captured events</div>
          <div class="metric-value">{{ totalEvents }}</div>
          <div class="metric-note">Raw timing samples across all pages</div>
        </article>
        <article class="metric-card">
          <div class="metric-label">Grouped timings</div>
          <div class="metric-value">{{ summaryRows.length }}</div>
          <div class="metric-note">Route + scope + metric + label combinations</div>
        </article>
        <article class="metric-card">
          <div class="metric-label">Slow buckets</div>
          <div class="metric-value">{{ slowBucketCount }}</div>
          <div class="metric-note">Rows marked as light-slow or worse</div>
        </article>
        <article class="metric-card">
          <div class="metric-label">Last refresh</div>
          <div class="metric-value">{{ lastRefreshText }}</div>
          <div class="metric-note">Manual or live refresh timestamp</div>
        </article>
      </section>

      <section class="panel-section">
        <div class="section-heading">
          <div>
            <div class="eyebrow">Metric view</div>
            <h2>Route switching, first paint, chunks, and data requests</h2>
          </div>
          <div class="section-hint">Bars normalize against a simple per-metric threshold.</div>
        </div>

        <div class="metric-lane-grid">
          <article
            v-for="metric in metricCards"
            :key="metric.metric"
            class="lane-card"
          >
            <div class="lane-top">
              <div>
                <div class="lane-label">{{ metric.title }}</div>
                <div class="lane-subtitle">{{ metric.subtitle }}</div>
              </div>
              <q-chip dense square :color="metric.chipColor" text-color="white">
                {{ metric.severityLabel }}
              </q-chip>
            </div>

            <q-linear-progress
              rounded
              size="10px"
              :value="metric.progress"
              :color="metric.barColor"
              class="q-mt-md"
            />

            <div class="lane-stats">
              <span><strong>{{ metric.count }}</strong> samples</span>
              <span><strong>{{ formatMs(metric.p75Ms) }}</strong> p75</span>
              <span><strong>{{ formatMs(metric.maxMs) }}</strong> max</span>
            </div>
          </article>
        </div>
      </section>

      <section class="panel-section">
        <div class="section-heading">
          <div>
            <div class="eyebrow">Grouped audit</div>
            <h2>Per-page timing table</h2>
          </div>
          <div class="section-hint">Sorted by p75 descending so the bottlenecks surface first.</div>
        </div>

        <q-table
          flat
          bordered
          :rows="summaryRows"
          :columns="summaryColumns"
          row-key="id"
          class="audit-table"
          :pagination="{ rowsPerPage: 12 }"
          :rows-per-page-options="[12, 24, 48]"
        >
          <template #body-cell-severity="props">
            <q-td :props="props">
              <q-chip dense :color="severityColor(props.row.severity)" text-color="white">
                {{ severityLabel(props.row.severity) }}
              </q-chip>
            </q-td>
          </template>

          <template #body-cell-p75Ms="props">
            <q-td :props="props">
              <div class="table-metric">
                <span>{{ formatMs(props.row.p75Ms) }}</span>
                <q-linear-progress
                  rounded
                  size="6px"
                  :value="progressFor(props.row.metric, props.row.p75Ms)"
                  :color="metricColor(props.row.metric)"
                  class="q-mt-xs"
                />
              </div>
            </q-td>
          </template>

          <template #body-cell-avgMs="props">
            <q-td :props="props">{{ formatMs(props.row.avgMs) }}</q-td>
          </template>

          <template #body-cell-maxMs="props">
            <q-td :props="props">{{ formatMs(props.row.maxMs) }}</q-td>
          </template>
        </q-table>
      </section>

      <section class="panel-section" v-if="showRawEvents">
        <div class="section-heading">
          <div>
            <div class="eyebrow">Raw stream</div>
            <h2>Most recent samples</h2>
          </div>
          <div class="section-hint">Newest events first; useful for step-by-step inspection.</div>
        </div>

        <q-table
          flat
          bordered
          :rows="rawEventRows"
          :columns="rawColumns"
          row-key="rowKey"
          class="audit-table"
          :pagination="{ rowsPerPage: 10 }"
          :rows-per-page-options="[10, 20, 50]"
        >
          <template #body-cell-duration="props">
            <q-td :props="props">
              <span v-if="typeof props.row.duration === 'number'">{{ formatMs(props.row.duration) }}</span>
              <span v-else class="text-grey-6">-</span>
            </q-td>
          </template>

          <template #body-cell-ts="props">
            <q-td :props="props">{{ formatTime(props.row.ts) }}</q-td>
          </template>

          <template #body-cell-severity="props">
            <q-td :props="props">
              <q-chip dense :color="severityColor(props.row.severity)" text-color="white">
                {{ severityLabel(props.row.severity) }}
              </q-chip>
            </q-td>
          </template>
        </q-table>
      </section>

      <section class="panel-section">
        <q-banner class="audit-banner audit-banner--subtle">
          <template #avatar>
            <q-icon name="terminal" color="primary" />
          </template>
          Open the browser console and run
          <code>window.__RNAI_DB_PERF__.printSummary()</code> for the same grouped summary,
          or use <code>window.__RNAI_DB_PERF__.clearPerfSnapshot()</code> to reset captured samples.
        </q-banner>
      </section>
    </div>
  </q-page>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { clearPerfSnapshot, getPerfSnapshot, perfTracker } from 'src/utils/perfTracker.js'

const liveEnabled = ref(true)
const showRawEvents = ref(false)
const snapshot = ref(getPerfSnapshot())
const lastRefreshAt = ref(Date.now())
let refreshTimer = null

const metricMeta = {
  routeTransition: {
    title: 'Route transition',
    subtitle: 'router.beforeEach -> router.afterEach',
    threshold: 500,
    barColor: 'positive',
    chipColor: 'positive',
  },
  pageRender: {
    title: 'Page render',
    subtitle: 'mount -> frame ready',
    threshold: 350,
    barColor: 'primary',
    chipColor: 'primary',
  },
  asyncChunk: {
    title: 'Async chunk',
    subtitle: 'dynamic import loading',
    threshold: 250,
    barColor: 'secondary',
    chipColor: 'secondary',
  },
  dataRequest: {
    title: 'Data request',
    subtitle: 'first fetch or load',
    threshold: 350,
    barColor: 'accent',
    chipColor: 'accent',
  },
  generic: {
    title: 'Generic event',
    subtitle: 'auxiliary sample',
    threshold: 400,
    barColor: 'grey-7',
    chipColor: 'grey-8',
  },
}

const severityRank = {
  normal: 0,
  'light-slow': 1,
  bottleneck: 2,
  'split-needed': 3,
}

const summaryColumns = [
  { name: 'route', label: 'Route', field: 'route', align: 'left', sortable: true },
  { name: 'scope', label: 'Scope', field: 'scope', align: 'left', sortable: true },
  { name: 'metric', label: 'Metric', field: 'metric', align: 'left', sortable: true },
  { name: 'label', label: 'Label', field: 'label', align: 'left', sortable: true },
  { name: 'count', label: 'Count', field: 'count', align: 'right', sortable: true },
  { name: 'avgMs', label: 'Avg', field: 'avgMs', align: 'right', sortable: true },
  { name: 'p75Ms', label: 'P75', field: 'p75Ms', align: 'right', sortable: true },
  { name: 'maxMs', label: 'Max', field: 'maxMs', align: 'right', sortable: true },
  { name: 'severity', label: 'Severity', field: 'severity', align: 'left', sortable: true },
]

const rawColumns = [
  { name: 'ts', label: 'Time', field: 'ts', align: 'left', sortable: true },
  { name: 'metric', label: 'Metric', field: 'metric', align: 'left', sortable: true },
  { name: 'route', label: 'Route', field: 'route', align: 'left', sortable: true },
  { name: 'scope', label: 'Scope', field: 'scope', align: 'left', sortable: true },
  { name: 'label', label: 'Label', field: 'label', align: 'left', sortable: true },
  { name: 'duration', label: 'Duration', field: 'duration', align: 'right', sortable: true },
  { name: 'severity', label: 'Severity', field: 'severity', align: 'left', sortable: true },
]

const normalizeRoute = (routeLike) => {
  if (!routeLike) return 'unknown'
  if (typeof routeLike === 'string') return routeLike
  return routeLike.fullPath || routeLike.path || routeLike.name || 'unknown'
}

const severityLabel = (severity) => {
  const map = {
    normal: 'normal',
    'light-slow': 'light slow',
    bottleneck: 'bottleneck',
    'split-needed': 'split needed',
  }
  return map[severity] || 'normal'
}

const severityColor = (severity) => {
  const map = {
    normal: 'positive',
    'light-slow': 'warning',
    bottleneck: 'negative',
    'split-needed': 'deep-orange',
  }
  return map[severity] || 'positive'
}

const classifyDuration = (metric, duration) => {
  const threshold = metricMeta[metric]?.threshold ?? metricMeta.generic.threshold
  if (duration <= threshold * 0.8) return 'normal'
  if (duration <= threshold * 1.2) return 'light-slow'
  if (duration <= threshold * 2) return 'bottleneck'
  return 'split-needed'
}

const formatMs = (value) => {
  if (typeof value !== 'number' || Number.isNaN(value)) return '-'
  return `${value.toFixed(1)} ms`
}

const formatTime = (timestamp) => {
  if (!timestamp) return '-'
  return new Date(timestamp).toLocaleTimeString()
}

const percentile = (values, p) => {
  if (!values.length) return 0
  const sorted = [...values].sort((a, b) => a - b)
  const index = Math.min(sorted.length - 1, Math.max(0, Math.ceil((p / 100) * sorted.length) - 1))
  return sorted[index]
}

const buildSummary = (events) => {
  const grouped = new Map()

  for (const event of events) {
    if (typeof event.duration !== 'number') continue
    const key = [
      normalizeRoute(event.route),
      event.scope || 'global',
      event.metric || 'generic',
      event.label || 'event',
    ].join('::')

    if (!grouped.has(key)) {
      grouped.set(key, [])
    }

    grouped.get(key).push(event.duration)
  }

  return [...grouped.entries()]
    .map(([key, durations]) => {
      const [route, scope, metric, label] = key.split('::')
      const p75Ms = percentile(durations, 75)
      const avgMs = durations.reduce((sum, value) => sum + value, 0) / durations.length
      const maxMs = Math.max(...durations)

      return {
        id: key,
        route,
        scope,
        metric,
        label,
        count: durations.length,
        avgMs: Number(avgMs.toFixed(1)),
        p75Ms: Number(p75Ms.toFixed(1)),
        maxMs: Number(maxMs.toFixed(1)),
        severity: classifyDuration(metric, p75Ms),
      }
    })
    .sort((a, b) => {
      const rankDiff = (severityRank[b.severity] ?? 0) - (severityRank[a.severity] ?? 0)
      if (rankDiff !== 0) return rankDiff
      if (b.p75Ms !== a.p75Ms) return b.p75Ms - a.p75Ms
      return a.route.localeCompare(b.route) || a.metric.localeCompare(b.metric) || a.label.localeCompare(b.label)
    })
}

const summaryRows = computed(() => buildSummary(snapshot.value.events))
const rawEventRows = computed(() =>
  [...snapshot.value.events]
    .slice()
    .reverse()
    .slice(0, 120)
    .map((event, index) => ({
      ...event,
      rowKey: `${event.ts || index}-${index}`,
      severity: typeof event.duration === 'number'
        ? classifyDuration(event.metric || 'generic', event.duration)
        : event.severity || 'normal',
    })),
)

const totalEvents = computed(() => snapshot.value.events.length)
const activeTransitions = computed(() =>
  Object.entries(snapshot.value.activeTransitions || {}).map(([route, value]) => ({
    route,
    startedAt: value?.startedAt,
    from: value?.from || 'unknown',
    source: value?.source || 'unknown',
  })),
)

const slowBucketCount = computed(() => summaryRows.value.filter((row) => row.severity !== 'normal').length)
const lastRefreshText = computed(() => new Date(lastRefreshAt.value).toLocaleTimeString())

const metricCards = computed(() =>
  Object.entries(metricMeta).map(([metric, meta]) => {
    const metricDurations = snapshot.value.events
      .filter((event) => (event.metric || 'generic') === metric && typeof event.duration === 'number')
      .map((event) => event.duration)

    const count = metricDurations.length
    const p75Ms = percentile(metricDurations, 75)
    const maxMs = metricDurations.length ? Math.max(...metricDurations) : 0
    const severity = count ? classifyDuration(metric, p75Ms) : 'normal'
    const progress = Math.min(1, count ? p75Ms / meta.threshold : 0)

    return {
      metric,
      ...meta,
      count,
      p75Ms,
      maxMs,
      severity,
      severityLabel: count ? severityLabel(severity) : 'no samples',
      progress,
    }
  }),
)

const refreshSnapshot = () => {
  snapshot.value = getPerfSnapshot()
  lastRefreshAt.value = Date.now()
}

const printSummary = () => {
  perfTracker.printPerfSummary()
  refreshSnapshot()
}

const clearSnapshot = () => {
  clearPerfSnapshot()
  refreshSnapshot()
}

const exportJson = async () => {
  const payload = {
    refreshedAt: new Date(lastRefreshAt.value).toISOString(),
    totalEvents: totalEvents.value,
    summaryRows: summaryRows.value,
    events: snapshot.value.events,
  }

  const json = JSON.stringify(payload, null, 2)
  if (navigator?.clipboard?.writeText) {
    await navigator.clipboard.writeText(json)
  } else {
    const blob = new Blob([json], { type: 'application/json' })
    const url = URL.createObjectURL(blob)
    const link = document.createElement('a')
    link.href = url
    link.download = 'perf-audit.json'
    link.click()
    URL.revokeObjectURL(url)
  }
}

const progressFor = (metric, p75Ms) => {
  const threshold = metricMeta[metric]?.threshold ?? metricMeta.generic.threshold
  if (!threshold) return 0
  return Math.min(1, p75Ms / threshold)
}

const metricColor = (metric) => metricMeta[metric]?.barColor || metricMeta.generic.barColor

watch(liveEnabled, (enabled) => {
  if (refreshTimer) {
    clearInterval(refreshTimer)
    refreshTimer = null
  }

  if (enabled) {
    refreshTimer = setInterval(refreshSnapshot, 1000)
  }
})

onMounted(() => {
  refreshSnapshot()
  refreshTimer = setInterval(refreshSnapshot, 1000)
})

onBeforeUnmount(() => {
  if (refreshTimer) {
    clearInterval(refreshTimer)
  }
})
</script>

<style scoped>
.perf-audit-page {
  min-height: 100vh;
  background:
    radial-gradient(circle at 15% 15%, rgba(46, 125, 50, 0.18), transparent 28%),
    radial-gradient(circle at 85% 0%, rgba(0, 121, 107, 0.16), transparent 24%),
    linear-gradient(180deg, #f7fbf7 0%, #eef5ef 100%);
}

.audit-shell {
  max-width: 1360px;
  margin: 0 auto;
}

.hero-panel,
.status-strip,
.panel-section,
.metric-card,
.lane-card {
  border: 1px solid rgba(27, 94, 32, 0.12);
  border-radius: 18px;
  background: rgba(255, 255, 255, 0.88);
  box-shadow: 0 18px 46px rgba(17, 24, 39, 0.08);
  backdrop-filter: blur(8px);
}

.hero-panel {
  display: grid;
  grid-template-columns: minmax(0, 1.3fr) minmax(340px, 0.7fr);
  gap: 20px;
  padding: 28px;
}

.eyebrow {
  color: #2e7d32;
  font-size: 0.78rem;
  font-weight: 800;
  letter-spacing: 0.14em;
  text-transform: uppercase;
}

h1,
h2,
h3,
p {
  margin: 0;
}

.hero-copy h1 {
  margin-top: 10px;
  color: #0f172a;
  font-size: clamp(2rem, 4vw, 3.6rem);
  line-height: 1.02;
}

.hero-copy p {
  max-width: 760px;
  margin-top: 14px;
  color: #4b5563;
  font-size: 1rem;
  line-height: 1.7;
}

.hero-controls {
  display: flex;
  flex-direction: column;
  justify-content: space-between;
  gap: 16px;
  padding: 12px 0 4px;
}

.toggle-row,
.action-row {
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
}

.status-strip {
  margin-top: 16px;
}

.audit-banner {
  border-radius: 18px;
  background: linear-gradient(90deg, rgba(232, 245, 233, 0.95), rgba(241, 248, 233, 0.95));
  color: #20341f;
}

.audit-banner--subtle {
  background: linear-gradient(90deg, rgba(235, 245, 236, 0.88), rgba(249, 251, 249, 0.94));
}

.banner-copy {
  line-height: 1.6;
}

.metric-grid {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 16px;
  margin-top: 16px;
}

.metric-card {
  padding: 20px;
}

.metric-card--primary {
  background: linear-gradient(135deg, rgba(27, 94, 32, 0.95), rgba(46, 125, 50, 0.9));
  color: white;
}

.metric-label {
  font-size: 0.82rem;
  font-weight: 800;
  letter-spacing: 0.08em;
  text-transform: uppercase;
  opacity: 0.82;
}

.metric-value {
  margin-top: 12px;
  font-size: 2.1rem;
  font-weight: 800;
  line-height: 1;
}

.metric-note {
  margin-top: 8px;
  font-size: 0.92rem;
  line-height: 1.55;
  opacity: 0.8;
}

.panel-section {
  margin-top: 16px;
  padding: 22px;
}

.section-heading {
  display: flex;
  align-items: end;
  justify-content: space-between;
  gap: 16px;
  margin-bottom: 16px;
}

.section-heading h2 {
  margin-top: 6px;
  color: #0f172a;
  font-size: clamp(1.2rem, 1.8vw, 1.65rem);
}

.section-hint {
  color: #6b7280;
  font-size: 0.92rem;
}

.metric-lane-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 16px;
}

.lane-card {
  padding: 18px;
}

.lane-top {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 12px;
}

.lane-label {
  color: #0f172a;
  font-size: 1.02rem;
  font-weight: 800;
}

.lane-subtitle {
  margin-top: 4px;
  color: #6b7280;
  font-size: 0.92rem;
}

.lane-stats {
  display: flex;
  flex-wrap: wrap;
  gap: 14px;
  margin-top: 12px;
  color: #334155;
  font-size: 0.92rem;
}

.audit-table {
  overflow: hidden;
  border-radius: 14px;
}

.table-metric {
  min-width: 120px;
}

code {
  padding: 2px 6px;
  border-radius: 6px;
  background: rgba(15, 23, 42, 0.06);
  color: #1b5e20;
}

@media (max-width: 1100px) {
  .hero-panel,
  .metric-grid,
  .metric-lane-grid {
    grid-template-columns: 1fr;
  }
}

@media (max-width: 640px) {
  .hero-panel,
  .panel-section {
    padding: 18px;
  }

  .metric-grid {
    grid-template-columns: 1fr;
  }
}
</style>
