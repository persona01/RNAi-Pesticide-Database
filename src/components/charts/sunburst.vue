<template>
  <div class="pest-chart-container">
    <q-inner-loading :showing="loading">
      <q-spinner-gears size="50px" color="primary" />
    </q-inner-loading>
    <div ref="chartRef" class="chart-wrapper"></div>
  </div>
</template>

<script setup>
import { ref, onMounted, onUnmounted, watch, nextTick } from 'vue'
import { chartColors } from './chartTheme.js'
import * as echarts from 'echarts'

const props = defineProps({
  data: {
    type: Array,
    default: () => [],
  },
  clockwise: {
    type: Boolean,
    default: false,
  },
  dataLoader: {
    type: Function,
    default: null,
  },
  perfLabel: {
    type: String,
    default: 'SunburstChart',
  },
})

const now = () => (typeof performance !== 'undefined' ? performance.now() : Date.now())
const logPerf = (label, startTime) => {
  const duration = now() - startTime
  console.log(`[SunburstChart][perf] ${label}: ${duration.toFixed(1)}ms`)
}

let pestData = []

const chartRef = ref(null)
const loading = ref(false)
let chartInstance = null
let isMounted = false

const syncData = () => {
  pestData = Array.isArray(props.data) ? props.data : []
}

const syncLoadedData = (payload) => {
  const rows = Array.isArray(payload) ? payload : payload?.data
  pestData = Array.isArray(rows) ? rows : []
}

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

const initChart = () => {
  const start = now()
  if (!chartRef.value) return;
  if (chartRef.value.clientWidth === 0 || chartRef.value.clientHeight === 0) return;
  
  if (chartInstance) echarts.dispose(chartInstance);
  chartInstance = echarts.init(chartRef.value);

  const sortedData = [...pestData].sort((a, b) => a.value - b.value);
  if (sortedData.length === 0) {
    chartInstance.clear()
    logPerf('chart skipped because data is empty', start)
    return;
  }

  const colorCount = sortedData.length;
  const colorPalette = sortedData.map((item, index) => {
    const ratio = index / (colorCount - 1 || 1);
    const hue = 280 - (ratio * 280);
    return `hsl(${hue}, 70%, 65%)`;
  });


  const baseHeight = 20;
  const step = 4;
  const maxValue = baseHeight + colorCount * step + 5;

  const pieSeriesList = sortedData.map((d, i) => {
    const currentVal = baseHeight + i * step; // Height value for the current bar

    const radiusPct = 15 + (currentVal / maxValue) * (80 - 15);
    
    return {
      type: 'pie',
      silent: true,
      radius: ['15%', `${radiusPct}%`], // Outer radius positioned at the top of the current bar
      clockwise: props.clockwise,
      startAngle: 90,
      data: sortedData.map((item, index) => ({
        value: 1, // Keep angles evenly aligned
        name: item.name,
        realValue: item.value,
        itemStyle: { color: 'transparent' },
        labelLine: {
          show: index === i, // Only the matching slice shows the connector line
          lineStyle: { color: colorPalette[index] },
          smooth: 0.2,
          length: 15,
          length2: 10
        },
        label: {
          show: index === i, // Only the matching slice shows the label
          position: 'outside',
          color: chartColors.text,
          formatter: `{b|${item.name}}`,
          rich: {
            b: { fontSize: 12, color: chartColors.text, fontWeight: 'bold' },
          }
        }
      }))
    };
  });
  
  const option = {

    angleAxis: {
      type: 'category',
      data: sortedData.map(d => d.name),
      startAngle: 90,
      clockwise: props.clockwise,
      axisLine: { show: false },
      axisTick: { show: false },
      axisLabel: { show: false }
    },
    radiusAxis: {
      type: 'value',
      show: false,
      max: maxValue
    },
    polar: {
      radius: ['15%', '80%']
    },
    tooltip: {
      trigger: 'item',
      formatter: (params) => {
        const index = params.dataIndex;
        const item = sortedData && sortedData[index];
        if (!item) return params.name || '';
        return `Pest Order Diversity<br/><b>${item.name}</b>: ${item.value} species`;
      }
    },
    series: [
      {

        type: 'bar',
        name: 'Pest Order Diversity',
        coordinateSystem: 'polar',
        data: sortedData.map((d, i) => ({
          value: baseHeight + i * step, // Height follows an arithmetic progression
          name: d.name,
          itemStyle: {
            color: colorPalette[i],
            borderRadius: 8,
            borderColor: '#fff',
            borderWidth: 2
          }
        })),
        barCategoryGap: '0%', // Fixed width for the fan-like bars
        emphasis: {
          itemStyle: {
            shadowBlur: 10,
            shadowColor: 'rgba(0,0,0,0.3)'
          }
        }
      },
      ...pieSeriesList 
    ]
  };

  chartInstance.setOption(option);
  logPerf('chart rendered', start)
}

const refreshFromProps = async () => {
  await nextTick()
  syncData()
  initChart();
}

const refreshFromLoader = async () => {
  if (!props.dataLoader) {
    return refreshFromProps()
  }

  const start = now()
  loading.value = true
  try {
    const payload = await props.dataLoader()
    if (!isMounted) return
    syncLoadedData(payload)
    await nextTick()
    initChart()
    logPerf(`${props.perfLabel} data loaded`, start)
  } catch (err) {
    console.error(`[${props.perfLabel}] Failed to load chart data:`, err)
    pestData = []
    initChart()
    logPerf(`${props.perfLabel} data failed`, start)
  } finally {
    if (isMounted) {
      loading.value = false
    }
  }
}

onMounted(async () => {
  isMounted = true
  const start = now()
  setTimeout(async () => {
    await nextTick()
    refreshFromLoader()
    
    window.addEventListener('resize', handleResize)
  }, 100)
  nextTick(() => {
    logPerf('component mounted', start)
  })
})

watch(() => props.data, () => {
  if (!props.dataLoader) {
    refreshFromProps()
  }
})

onUnmounted(() => {
  isMounted = false
  window.removeEventListener('resize', handleResize)
  if (chartInstance) {
    echarts.dispose(chartInstance)
  }
})

defineExpose({
  resize: handleResize,
  reinitChart: () => {
    setTimeout(() => {
      initChart()
      if (chartInstance) {
        chartInstance.resize()
      }
    }, 100)
  }
})
</script>

<style scoped>
.pest-chart-container {
  width: 100%;
  height: 100%;
  min-height: 500px;
}

.chart-wrapper {
  width: 100%;
  height: 100%;
  min-height: 500px;
}
</style>
