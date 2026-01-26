<template>
  <div class="heatmap-container">
    <div ref="chartRef" class="chart-wrapper"></div>
  </div>
</template>

<script setup lang="ts">
import { ref, onMounted, onBeforeUnmount, watch, nextTick, PropType } from 'vue';
import * as echarts from 'echarts';
import type { ECharts, EChartsOption } from 'echarts';

// Define props
const props = defineProps({
  dataSource: {
    type: Array as PropType<any[]>,
    required: true,
    default: () => []
  }
});

// Chart container ref
const chartRef = ref<HTMLDivElement | null>(null);
// Chart instance
let chartInstance: ECharts | null = null;
// Retry counter
let retryCount = 0;
const maxRetries = 10;

// Initialize chart
const initChart = async () => {
  if (!chartRef.value) {
    retryCount++;
    if (retryCount < maxRetries) {
      setTimeout(initChart, 100);
    }
    return;
  }

  // Check container size
  if (chartRef.value.clientWidth === 0 || chartRef.value.clientHeight === 0) {
    retryCount++;
    if (retryCount < maxRetries) {
      setTimeout(initChart, 200);
    }
    return;
  }

  // Reset retry count
  retryCount = 0;

  // Dispose existing instance
  if (chartInstance) {
    chartInstance.dispose();
  }

  // Create new instance
  chartInstance = echarts.init(chartRef.value);
  updateChartOption();
};

const updateChartOption = () => {
  if (!chartInstance) return;

  let heatmapData: any[] = [];
  let xAxisData: string[] = [];
  let yAxisData: string[] = [];
  
  const data = props.dataSource;

  if (data && data.length > 0) {
    // Extract Target Pest as X-axis data
    const pests = Array.from(new Set(data.map(item => item['Target Pest'] || 'Unknown')));
    xAxisData = pests.slice(0, 20); // Limit quantity

    // Y-axis uses Developmental Stage
    const stages = Array.from(new Set(data.map(item => item['Pest Developmental Stage'] || 'Unknown')));
    yAxisData = stages.slice(0, 10);

    // Create heatmap data [xIndex, yIndex, value]
    heatmapData = [];
    xAxisData.forEach((pest, xIndex) => {
      yAxisData.forEach((stage, yIndex) => {
        // Calculate count for this pest and stage combination
        const count = data.filter(item => 
          (item['Target Pest'] || 'Unknown') === pest && 
          (item['Pest Developmental Stage'] || 'Unknown') === stage
        ).length;
        
        if (count > 0) {
          heatmapData.push([xIndex, yIndex, count]);
        }
      });
    });
  } else {
    // Example data if empty
    xAxisData = ['Aphid', 'Beetle', 'Caterpillar', 'Fly', 'Mite'];
    yAxisData = ['Egg', 'Larva', 'Nymph', 'Pupa', 'Adult'];
    heatmapData = [
      [0, 0, 5], [0, 1, 7], [0, 2, 6], [0, 3, 2], [0, 4, 1],
      [1, 0, 2], [1, 1, 6], [1, 2, 3], [1, 3, 4], [1, 4, 8],
      [2, 0, 1], [2, 1, 4], [2, 2, 7], [2, 3, 5], [2, 4, 3],
      [3, 0, 3], [3, 1, 2], [3, 2, 8], [3, 3, 6], [3, 4, 4],
      [4, 0, 4], [4, 1, 1], [4, 2, 5], [4, 3, 7], [4, 4, 2]
    ];
  }

  // Chart configuration
  const option: EChartsOption = {
    tooltip: {
      position: 'top',
      formatter: function (params: any) {
        return `${xAxisData[params.value[0]]}<br/>${yAxisData[params.value[1]]}<br/>Count: ${params.value[2]}`;
      }
    },
    grid: {
      height: '50%',
      top: '10%',
      left: '15%',
      right: '10%'
    },
    xAxis: {
      type: 'category',
      data: xAxisData,
      splitArea: {
        show: true
      },
      axisLabel: {
        rotate: 45,
        fontSize: 10
      }
    },
    yAxis: {
      type: 'category',
      data: yAxisData,
      splitArea: {
        show: true
      }
    },
    visualMap: {
      min: 0,
      max: Math.max(...heatmapData.map(item => item[2]), 1),
      calculable: true,
      orient: 'horizontal',
      left: 'center',
      bottom: '15%'
    },
    series: [
      {
        name: 'Pest-Stage Distribution',
        type: 'heatmap',
        data: heatmapData,
        label: {
          show: true,
          formatter: '{c}'
        },
        emphasis: {
          itemStyle: {
            shadowBlur: 10,
            shadowColor: 'rgba(0, 0, 0, 0.5)'
          }
        }
      }
    ]
  };

  chartInstance.setOption(option);
};

// Handle resize
const handleResize = () => {
  if (chartInstance && chartRef.value) {
    if (chartRef.value.clientWidth > 0 && chartRef.value.clientHeight > 0) {
      chartInstance.resize();
    }
  }
};

// Mounted
onMounted(() => {
  nextTick(() => {
    initChart();
  });
  window.addEventListener('resize', handleResize);
});

// Unmount
onBeforeUnmount(() => {
  window.removeEventListener('resize', handleResize);
  if (chartInstance) {
    chartInstance.dispose();
    chartInstance = null;
  }
  retryCount = 0;
});

// Watch data source change
watch(() => props.dataSource, () => {
  if (chartInstance) {
    updateChartOption();
  } else {
    initChart();
  }
}, { deep: true });
</script>


<style scoped>
.heatmap-container {
  width: 100%;
  height: 100%;
  min-height: 500px;
}

.chart-wrapper {
  width: 100%;
  height: 100%;
}
</style>