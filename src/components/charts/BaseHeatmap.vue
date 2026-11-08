<template>
  <div class="heatmap-outer relative-position">
    <div class="chart-content">
      <div ref="chartRef" class="chart-wrapper" :style="{ height: height, minHeight: height }"></div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, onMounted, onBeforeUnmount, watch, PropType } from 'vue';
import { chartColors, chartText } from './chartTheme.js'
import * as echarts from 'echarts';

const props = defineProps({
  xAxisData: {
    type: Array as PropType<string[]>,
    required: true
  },
  yAxisData: {
    type: Array as PropType<string[]>,
    required: true
  },
  seriesData: {
    type: Array as PropType<Array<[number, number, number] | number[]>>,
    required: true
  },
  xAxisName: {
    type: String,
    default: ''
  },
  yAxisName: {
    type: String,
    default: ''
  },
  tooltipFormatter: {
    type: Function as PropType<Function>,
    default: null
  },
  height: {
    type: String,
    default: '500px'
  },
  colorRange: {
    type: Array as PropType<string[]>,
    default: () => ['#f5f5f5', '#c8e6c9', '#2e7d32']
  },
  gridConfig: {
    type: Object as PropType<any>,
    default: () => ({ top: 40, bottom: 100, left: 150, right: 40 })
  },
  visualMapConfig: {
    type: [Object, Array] as PropType<Record<string, unknown> | Record<string, unknown>[] | null>,
    default: null
  },
  extraSeries: {
    type: Array as PropType<Record<string, unknown>[]>,
    default: null
  },
  dataZoomConfig: {
    type: [Object, Array] as PropType<Record<string, unknown> | Record<string, unknown>[] | null>,
    default: null
  }
});

const emit = defineEmits(['click-cell']);

const chartRef = ref<HTMLDivElement | null>(null);
let chart: echarts.ECharts | null = null;

const renderChart = () => {
  if (!chart) return;

  const counts = props.seriesData
    .map(d => d[2])
    .filter((value): value is number => Number.isFinite(value));
  const minCount = counts.length > 0 ? Math.min(...counts) : 0;
  const maxCount = counts.length > 0 ? Math.max(...counts) : 0;

  const defaultVisualMap: echarts.EChartsOption['visualMap'] = {
    type: 'continuous',
    min: 0,
    max: Math.max(maxCount, 1),
    calculable: true,
    orient: 'horizontal',
    right: '0%',
    top: '0%',
    text: [String(maxCount), String(minCount)],
    itemWidth: 15,
    itemHeight: 120,
    inRange: {
      color: props.colorRange
    },
    textStyle: {
      fontSize: 10,
      color: chartColors.label
    }
  };

  const option: echarts.EChartsOption = {
    tooltip: {
      position: 'top',
      formatter: props.tooltipFormatter || undefined
    },
    grid: props.gridConfig,
    xAxis: {
      type: 'category',
      data: props.xAxisData,
      name: props.xAxisName,
      nameLocation: 'middle',
      nameGap: 50,
      axisLabel: { rotate: 45, interval: 0, fontSize: chartText.axis, color: chartColors.label }
    },
    yAxis: {
      type: 'category',
      data: props.yAxisData,
      name: props.yAxisName,
      nameLocation: 'middle',
      nameGap: 70,
      axisLabel: { interval: 0, fontSize: chartText.axis, color: chartColors.label }
    },
    visualMap: Array.isArray(props.visualMapConfig)
      ? props.visualMapConfig
      : props.visualMapConfig
        ? { ...defaultVisualMap, ...props.visualMapConfig }
        : defaultVisualMap,
    dataZoom: props.dataZoomConfig || undefined,
    series: [
      {
        type: 'heatmap',
        data: props.seriesData,
        label: { show: false },
        itemStyle: {
          borderColor: '#fff',
          borderWidth: 1
        },
        emphasis: {
          label: { show: true },
          itemStyle: {
            shadowBlur: 6,
            shadowColor: 'rgba(0, 0, 0, 0.15)'
          }
        }
      },
      ...((props.extraSeries || []) as echarts.SeriesOption[])
    ]
  };

  chart.setOption(option, true);
};

const init = () => {
  if (!chartRef.value || chartRef.value.clientWidth === 0) {
    setTimeout(init, 200);
    return;
  }
  chart = echarts.init(chartRef.value);
  
  chart.on('click', (event: any) => {
    emit('click-cell', event);
  });

  renderChart();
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

watch([() => props.xAxisData, () => props.yAxisData, () => props.seriesData, () => props.visualMapConfig, () => props.extraSeries, () => props.dataZoomConfig], renderChart, { deep: true });
</script>

<style scoped>
.heatmap-outer {
  width: 100%;
  background: white;
  overflow: visible;
  display: flex;
  flex-direction: column;
}

.chart-content {
  flex: 1;
  width: 100%;
  position: relative;
}

.chart-wrapper {
  width: 100%;
}
</style>
