<template>
  <div class="polar-chart-container">
    <div ref="chartRef" class="chart-wrapper"></div>
  </div>
</template>

<script setup lang="ts">
import { ref, onMounted, onBeforeUnmount, watch, nextTick, PropType } from 'vue';
import * as echarts from 'echarts';
import type { ECharts, EChartsOption } from 'echarts';

// Define props for reusability
const props = defineProps({
  dataSource: {
    type: Array as PropType<any[]>,
    required: true,
    default: () => []
  },
  angleAxisData: {
    type: Array as PropType<string[]>,
    default: () => ['12a', '1a', '2a', '3a', '4a', '5a', '6a', '7a', '8a', '9a', '10a', '11a', '12p', '1p', '2p', '3p', '4p', '5p', '6p', '7p', '8p', '9p', '10p', '11p']
  },
  radiusAxisData: {
    type: Array as PropType<string[]>,
    default: () => ['Saturday', 'Friday', 'Thursday', 'Wednesday', 'Tuesday', 'Monday', 'Sunday']
  },
  title: {
    type: String,
    default: 'Punch Card'
  }
});

// Chart container ref
const chartRef = ref<HTMLDivElement | null>(null);
// Chart instance
let chartInstance: ECharts | null = null;

// Initialize chart
const initChart = async () => {
  if (!chartRef.value) return;

  // Ensure container has size
  if (chartRef.value.clientWidth === 0 || chartRef.value.clientHeight === 0) {
    setTimeout(initChart, 100);
    return;
  }

  if (chartInstance) {
    chartInstance.dispose();
  }

  chartInstance = echarts.init(chartRef.value);
  updateChartOption();
};

const updateChartOption = () => {
  if (!chartInstance) return;

  const data = props.dataSource;
  const maxValue = data.reduce((max, item) => Math.max(max, item[2]), -Infinity);

  const option: EChartsOption = {
    legend: {
      data: [props.title]
    },
    polar: {},
    tooltip: {
      trigger: 'item',
      formatter: (params: any) => {
        return `${props.radiusAxisData[params.value[1]]} ${props.angleAxisData[params.value[0]]}<br/>Value: ${params.value[2]}`;
      }
    },
    visualMap: {
      type: 'continuous',
      min: 0,
      max: maxValue,
      top: 'middle',
      dimension: 2,
      calculable: true,
      inRange: {
        color: ['#50a3ba', '#eac736', '#d94e5d']
      }
    },
    angleAxis: {
      type: 'category',
      data: props.angleAxisData,
      boundaryGap: false,
      splitLine: {
        show: true,
        lineStyle: {
          color: '#ddd',
          type: 'dashed'
        }
      },
      axisLine: {
        show: false
      }
    },
    radiusAxis: {
      type: 'category',
      data: props.radiusAxisData,
      z: 100
    },
    series: [
      {
        name: props.title,
        type: 'custom',
        coordinateSystem: 'polar',
        renderItem: function (params: any, api: any) {
          const values = [api.value(0), api.value(1)];
          const coord = api.coord(values);
          const size = api.size([1, 1], values);
          return {
            type: 'sector',
            shape: {
              cx: params.coordSys.cx,
              cy: params.coordSys.cy,
              r0: coord[2] - size[0] / 2,
              r: coord[2] + size[0] / 2,
              startAngle: -(coord[3] + size[1] / 2),
              endAngle: -(coord[3] - size[1] / 2)
            },
            style: api.style({
              fill: api.visual('color')
            })
          };
        },
        data: data
      }
    ]
  };

  chartInstance.setOption(option);
};

// Handle resize
const handleResize = () => {
  if (chartInstance) {
    chartInstance.resize();
  }
};

// Lifecycle hooks
onMounted(() => {
  nextTick(() => {
    initChart();
  });
  window.addEventListener('resize', handleResize);
});

onBeforeUnmount(() => {
  window.removeEventListener('resize', handleResize);
  if (chartInstance) {
    chartInstance.dispose();
    chartInstance = null;
  }
});

// Watch for data changes
watch(() => props.dataSource, () => {
  if (chartInstance) {
    updateChartOption();
  } else {
    initChart();
  }
}, { deep: true });

// Expose methods to parent
defineExpose({
  resize: handleResize,
  reinitChart: initChart
});
</script>

<style scoped>
.polar-chart-container {
  width: 100%;
  height: 100%;
  min-height: 500px;
}

.chart-wrapper {
  width: 100%;
  height: 100%;
}
</style>
