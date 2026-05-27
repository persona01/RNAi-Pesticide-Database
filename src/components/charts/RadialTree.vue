<template>
  <div class="radial-tree-container">
    <!-- Loading Overlay -->
    <q-inner-loading :showing="loading">
      <q-spinner-gears size="50px" color="primary" />
    </q-inner-loading>

    <!-- Chart Wrapper -->
    <div ref="chartRef" class="chart-wrapper"></div>
    
    <!-- Empty State -->
    <div v-if="!loading && (!treeData || !treeData.children || treeData.children.length === 0)" class="absolute-center text-grey-6 text-center">
      <q-icon name="warning" size="40px" class="q-mb-sm" />
      <div>No phylogenetic data available.</div>
    </div>
  </div>
</template>

<script setup>
import { ref, onMounted, onUnmounted, nextTick, watch } from 'vue'
import * as echarts from 'echarts'
// We will need a new API endpoint or use an existing one that returns hierarchical data
import { fetchRadialTreeStats } from '../../api/api.js'

// --- State ---
const chartRef = ref(null)
let chartInstance = null
const loading = ref(false)

// Initialize with empty object
const treeData = ref({})

// --- Data Fetching ---
const fetchData = async () => {
  loading.value = true
  try {
    const rawData = await fetchRadialTreeStats()
    if(rawData) {
      treeData.value = rawData
    }
    renderChart()
  } catch (err) {
    console.error("Failed fetching radial tree data:", err)
  } finally {
    loading.value = false
  }
}

// --- Chart Rendering ---
const renderChart = () => {
  if (!chartRef.value) return
  if (!chartInstance) chartInstance = echarts.init(chartRef.value)

  if (!treeData.value || !treeData.value.children || treeData.value.children.length === 0) {
    chartInstance.clear()
    return
  }

  const option = {

    roam: true,

    tooltip: {
        trigger: 'item',
        triggerOn: 'mousemove',
        formatter: function (params) {
            if (params.data.value) {
                 return `<b>Species:</b> ${params.data.name}<br/><b>Records:</b> ${params.data.value}`;
            }
            return `<b>Order:</b> ${params.data.name}`;
        }
    },
    
    series: [
        {
            type: 'tree',
            data: [treeData.value],

            layout: 'radial',

            expandAndCollapse: false,


            // 100% - (5%*2) = 90%
            top: '5%',
            bottom: '5%',
            left: '5%',
            right: '5%',

            symbol: 'emptyCircle',
            symbolSize: 0, 

            lineStyle: {
                color: '#000000',
                width: 1,
                opacity: 0.8,
                type: 'solid'
            },

            label: {
                show: false // Hide intermediate nodes
            },
            leaves: {
                label: {
                    show: true, // Show labels only for leaf nodes
                    position: 'right', // Spread labels outward to the right
                    verticalAlign: 'middle',
                    align: 'left', // Align text to the left
                    fontSize: 10, // Use a 10px font size
                    color: '#000000', // Black text
                    distance: 10 // Gap between the text and the link endpoint
                }
            }
        }
    ]
  };

  chartInstance.setOption(option, true)
}

// --- Lifecycle ---

const debounce = (func, wait) => {
  let timeout
  return function executedFunction(...args) {
    const later = () => {
      clearTimeout(timeout)
      func(...args)
    }
    clearTimeout(timeout)
    timeout = setTimeout(later, wait)
  }
}

const handleResize = debounce(() => {
  if (chartInstance) {
    chartInstance.resize()
  }
}, 300)

onMounted(() => {
  setTimeout(async () => {
    await nextTick()
    fetchData()
  }, 100)
  
  window.addEventListener('resize', handleResize)
})

onUnmounted(() => {
  window.removeEventListener('resize', handleResize)
  if (chartInstance) echarts.dispose(chartInstance)
})

defineExpose({
  resize: handleResize,
  reinitChart: () => {
    setTimeout(() => {
      renderChart()
      if (chartInstance) {
        chartInstance.resize()
      }
    }, 100)
  }
})
</script>

<style scoped>
.radial-tree-container {
  width: 100%;
  height: 100%;
  min-height: 800px; 
  display: flex;
  position: relative;
}

.chart-wrapper {
  width: 100%;
  height: 100%;
  min-height: 800px;
}
</style>
