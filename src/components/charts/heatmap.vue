<template>
  <div class="heatmap-outer relative-position">
    <!-- Back Button for Drilldown -->
    <transition name="q-transition--fade">
      <div v-if="viewMode === 'pest'" class="absolute-top-left q-pa-sm z-top" style="top: 10px; left: 10px;">
        <q-btn
          flat
          dense
          icon="arrow_back"
          text-color="green-10"
          :label="`Back to Orders (Viewing: ${selectedOrder})`"
          class="text-weight-bold bg-white"
          style="border-radius: 8px; box-shadow: 0 2px 4px rgba(0,0,0,0.1);"
          @click="resetView"
        />
      </div>
    </transition>
    
    <div class="chart-content">
      <div ref="chartRef" class="chart-wrapper"></div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, onMounted, onBeforeUnmount, watch, PropType } from 'vue';
import * as echarts from 'echarts';

const props = defineProps({
  dataSource: {
    type: Array as PropType<any[]>,
    required: true,
    default: () => []
  }
});

const CORE_TYPES = [
  'Nervous system', 'Metabolism', 'Signaling pathway', 'Transporter', 
  'Central dogma', 'Structure', 'Metamorphosis', 'Proteasome', 'RNAi degradation',
  'RNAi', 'Stress response', 'Cellular function', 'Immunity', 'Sensory organ',
  'Reproduction', 'Morphology', 'Digestion', 'Cuticle', 'Other'
];

const normalizeGeneType = (val: string): string => {
  if (!val) return 'Other';
  let s = String(val).replace(/[[\]'"]/g, '').trim();
  const lowerS = s.toLowerCase();
  
  // Cleanly bucket known core types first
  for (const core of CORE_TYPES) {
    if (lowerS.includes(core.toLowerCase())) return core;
  }
  
  // For unknown strings, grab the first main chunk before descriptions start
  const match = s.match(/^([^(;:-]+)/);
  if (match && match[1]) s = match[1].trim();
  
  // Cap at 25 characters
  if (s.length > 25 || s.length < 2) return 'Other';
  return s.charAt(0).toUpperCase() + s.slice(1);
};

// -- Drilldown State --
const viewMode = ref<'order' | 'pest'>('order');
const selectedOrder = ref<string | null>(null);
let currentYData: string[] = [];

const resetView = () => {
  viewMode.value = 'order';
  selectedOrder.value = null;
  updateChart();
};

const chartRef = ref<HTMLDivElement | null>(null);
let chart: echarts.ECharts | null = null;

const updateChart = () => {
  if (!chart || !props.dataSource.length) return;

  // 1. Base filter and normalization
  let validData = props.dataSource
    .filter(d => d['Gene Type'] && d['Target Pest'] && d['Pest Order'])
    .map(d => ({
      ...d,
      normalizedGeneType: normalizeGeneType(d['Gene Type'])
    }));

  // 2. Apply drill-down filter if in 'pest' mode
  if (viewMode.value === 'pest' && selectedOrder.value) {
    validData = validData.filter(d => d['Pest Order'] === selectedOrder.value);
  }

  // 3. Extract Categories
  const xData = Array.from(new Set(validData.map(d => d.normalizedGeneType))).sort();
  
  // Y-axis uses 'Pest Order' by default, or 'Target Pest' if drilled down
  const yField = viewMode.value === 'order' ? 'Pest Order' : 'Target Pest';
  currentYData = Array.from(new Set(validData.map(d => d[yField]))).sort();

  // 4. Pre-compute counts using a Map
  const countMap = new Map<string, number>();
  validData.forEach(d => {
    const key = `${d.normalizedGeneType}||${d[yField]}`;
    countMap.set(key, (countMap.get(key) || 0) + 1);
  });

  // 5. Build ECharts series data
  const seriesData: [number, number, number][] = [];
  xData.forEach((x, xi) => {
    currentYData.forEach((y, yi) => {
      const count = countMap.get(`${x}||${y}`) || 0;
      if (count > 0) {
        seriesData.push([xi, yi, count]);
      } else {
        seriesData.push([xi, yi, 0]); // Fill 0s for empty cells to render light-gray background
      }
    });
  });

  // 6. Set Option
  chart.setOption({
    tooltip: {
      position: 'top',
      formatter: (p: any) => `<b>${currentYData[p.value[1]]}</b><br/>${xData[p.value[0]]}: ${p.value[2]}`
    },
    grid: { 
      top: viewMode.value === 'pest' ? 65 : 40, 
      bottom: 140, 
      left: 170, 
      right: 30 
    },
    xAxis: {
      type: 'category',
      data: xData,
      axisLabel: { rotate: 45, interval: 0, fontSize: 12 }
    },
    yAxis: {
      type: 'category',
      data: currentYData,
      axisLabel: { interval: 0, fontSize: 12 }
    },
    visualMap: {
      show: false,
      min: 0,
      max: Math.max(...seriesData.map(d => d[2]), 1),
      inRange: {
        color: ['#f5f5f5', '#c8e6c9', '#2e7d32']
      }
    },
    series: [{
      type: 'heatmap',
      data: seriesData,
      label: { show: false },
      itemStyle: {
        borderColor: '#fff',
        borderWidth: 1
      },
      emphasis: {
        itemStyle: {
          shadowBlur: 6,
          shadowColor: 'rgba(0, 0, 0, 0.15)'
        }
      }
    }]
  }, true); // use true to avoid merging with previous un-normalized options
};

const init = () => {
  if (!chartRef.value || chartRef.value.clientWidth === 0 || chartRef.value.clientHeight === 0) {
    setTimeout(init, 200);
    return;
  }
  chart = echarts.init(chartRef.value);
  
  // Attach interactive click listener
  chart.on('click', (params: any) => {
    if (viewMode.value === 'order' && params.componentType === 'series') {
      const yIndex = params.value[1]; // yAxis is at [1] in heatmap data arrays
      const clickedOrder = currentYData[yIndex];
      
      if (clickedOrder) {
        selectedOrder.value = clickedOrder;
        viewMode.value = 'pest';
        updateChart();
      }
    }
  });

  updateChart();
};

let resizeHandler: (() => void) | null = null;

onMounted(() => {
  init();
  resizeHandler = () => chart?.resize();
  window.addEventListener('resize', resizeHandler);
});

onBeforeUnmount(() => {
  if (resizeHandler) window.removeEventListener('resize', resizeHandler);
  chart?.dispose();
  chart = null;
});

watch(() => props.dataSource, updateChart, { deep: true });
</script>

<style scoped>
.heatmap-outer {
  width: 100%;
  min-height: 550px;
  border-radius: 12px;
  background: white;
  box-shadow: 0 4px 15px rgba(0,0,0,0.05);
  overflow: visible;
  display: flex;
  flex-direction: column;
}

.chart-content {
  flex: 1;
  width: 100%;
  position: relative;
  transition: all 0.3s ease;
}

.chart-wrapper {
  width: 100%;
  height: 550px;
  min-height: 550px;
}
</style>