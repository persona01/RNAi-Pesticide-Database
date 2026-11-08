<template>
  <div class="sankey-chart-container column">
    
    <!-- Controls Section: Button Group -->
    <div class="controls-section row items-center q-py-md q-mb-md">
      <div class="row q-gutter-sm">
        <q-btn
          v-for="opt in fieldOptions"
          :key="opt.label"
          :label="opt.label"
          outline
          rounded
          dense
          :class="['q-px-md select-btn', { 'is-selected': isFieldSelected(opt.value) }]"
          @click="toggleField(opt.value)"
        />
      </div>
    </div>

    <!-- Chart Wrapper -->
    <div class="chart-content relative-position col">
      <!-- Loading Overlay -->
      <q-inner-loading :showing="loading">
        <q-spinner-gears size="50px" color="primary" />
      </q-inner-loading>

      <div ref="chartRef" class="chart-wrapper"></div>
      
      <!-- Empty State -->
      <div v-if="!loading && (!sankeyData.nodes.length || selectedFields.length < 2)" class="absolute-center text-grey-6 text-center">
        <q-icon name="warning" size="40px" class="q-mb-sm" />
        <div class="q-mt-md">Please select at least 2 distinct fields to visualize the flow relationship.</div>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, onMounted, onUnmounted, nextTick } from 'vue'
import * as echarts from 'echarts'
import { fetchSankeyStats } from '../../api/api.js'

const now = () => (typeof performance !== 'undefined' ? performance.now() : Date.now())
const logPerf = (label, startTime) => {
  const duration = now() - startTime
  console.log(`[SankeyChart][perf] ${label}: ${duration.toFixed(1)}ms`)
}

// --- State ---
const chartRef = ref(null)
let chartInstance = null
const loading = ref(false)

const sankeyData = ref({ nodes: [], links: [] })

// Preset fields with labels for display and values for DB columns
const fieldOptions = [
  { label: 'Pesticide Type', value: 'Pesticide Type'},
  { label: 'Target Pest Order', value: 'Pest Order' },
  { label: 'Gene Type', value: 'Gene Type' },
  { label: 'Knockdown Efficiency', value: 'Knockdown Efficiency' },
  { label: 'RNAi Efficiency on Phenotype', value: 'RNAi Efficiency on Phenotype' }
]

// Default to all original options selected
const selectedFields = ref(['Pest Order', 'Gene Type', 'Knockdown Efficiency', 'RNAi Efficiency on Phenotype'])

const isFieldSelected = (val) => selectedFields.value.includes(val)

const toggleField = (val) => {
  const index = selectedFields.value.indexOf(val)
  if (index > -1) {
    selectedFields.value.splice(index, 1)
  } else {
    // Maintain a fixed logical order based on fieldOptions array
    const newFields = []
    fieldOptions.forEach(opt => {
      if (opt.value === val || selectedFields.value.includes(opt.value)) {
        newFields.push(opt.value)
      }
    })
    selectedFields.value = newFields
  }
  fetchData()
}

// --- Data Fetching ---
const fetchData = async () => {
  const start = now()
  if (selectedFields.value.length < 2) {
    sankeyData.value = { nodes: [], links: [] }
    renderChart()
    logPerf('fetch skipped because fewer than 2 fields selected', start)
    return
  }

  loading.value = true
  try {
    const rawData = await fetchSankeyStats(selectedFields.value)
    sankeyData.value = rawData
    logPerf('data request finished', start)
  } catch (err) {
    console.error("Failed fetching sankey:", err)
    sankeyData.value = { nodes: [], links: [] }
    logPerf('data request failed', start)
  } finally {
    loading.value = false
    renderChart()
  }
}

// --- Chart Rendering ---
const renderChart = () => {
  const start = now()
  if (!chartRef.value) return
  if (!chartInstance) chartInstance = echarts.init(chartRef.value)

  if (!sankeyData.value.nodes.length) {
    chartInstance.clear()
    logPerf('chart cleared without data', start)
    return
  }

  const option = {
    tooltip: {
      trigger: 'item',
      triggerOn: 'mousemove',
      formatter: (params) => {
        if (params.dataType === 'node') {
          const cleanName = params.data.name.split(': ').slice(1).join(': ') || params.data.name
          return `<b>${cleanName}</b><br/>Value: ${params.value}`
        } else {
          const sourceName = params.data.source.split(': ').slice(1).join(': ') || params.data.source
          const targetName = params.data.target.split(': ').slice(1).join(': ') || params.data.target
          return `${sourceName} <i style="opacity: 0.5;">→</i> ${targetName}<br/><b>Records: ${params.data.value}</b>`
        }
      }
    },
    series: [
      {
        type: 'sankey',
        data: sankeyData.value.nodes,
        links: sankeyData.value.links,
        // Minimize automatic re-layout so backend ordering is preserved as much as possible.
        layoutIterations: 0,
        nodeAlign: 'left',
        draggable: false,
        nodeWidth: 20,
        nodeGap: 16,
        left: '5%',
        right: '15%',
        top: '10%',
        bottom: '10%',
        emphasis: {
          focus: 'adjacency'
        },
        itemStyle: {
          borderWidth: 1,
          borderColor: '#aaa'
        },
        lineStyle: {
          color: 'source',
          opacity: 0.3,
          curveness: 0.5
        },
        label: {
          color: 'rgba(0,0,0,0.7)',
          fontFamily: 'Roboto',
          fontSize: 12,
          formatter: (params) => {
             const parts = params.name.split(': ')
             return parts.length > 1 ? parts.slice(1).join(': ') : params.name
          }
        }
      }
    ]
  }

  chartInstance.setOption(option, true)
  logPerf('chart rendered', start)
}

// --- Lifecycle ---
const handleResize = () => chartInstance && chartInstance.resize()

onMounted(() => {
  const start = now()
  setTimeout(() => {
    fetchData()
  }, 200)
  window.addEventListener('resize', handleResize)
  nextTick(() => {
    logPerf('component mounted', start)
  })
})

onUnmounted(() => {
  window.removeEventListener('resize', handleResize)
  if (chartInstance) echarts.dispose(chartInstance)
})
</script>

<style scoped>
.sankey-chart-container {
  width: 100%;
  height: 100%;
  min-height: 600px;
  display: flex;
}

.select-btn {
  font-weight: 500;
  color: var(--ui-text-muted); /* grey-7 equivalent */
  transition: all 0.3s cubic-bezier(0.25, 0.8, 0.25, 1);
}

.select-btn.is-selected {
  color: var(--ui-primary-dark) !important;
  border-color: var(--ui-primary-dark) !important;
}

.chart-content {
  flex: 1;
  width: 100%;
  min-height: 500px;
}

.chart-wrapper {
  width: 100%;
  height: 100%;
  min-height: 500px;
}
</style>

