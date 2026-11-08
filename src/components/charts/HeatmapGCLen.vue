<template>
  <div class="dual-heatmap">
    <div class="heatmap-row">
      <div class="heatmap-panel">
        <div class="panel-title">GC Content vs Knockdown Efficiency</div>
        <BaseHeatmap
          :x-axis-data="gcXData"
          :y-axis-data="efficiencyData"
          :series-data="gcSeriesData"
          :tooltip-formatter="gcTooltipFormatter"
          x-axis-name="GC Content"
          y-axis-name="Knockdown Efficiency"
          height="420px"
          :data-zoom-config="highOnlyDataZoomConfig"
          :grid-config="{ top: 60, bottom: 85, left: 95, right: 30 }"
        />
      </div>

      <div class="heatmap-panel">
        <div class="panel-title">RNA Length vs Knockdown Efficiency</div>
        <BaseHeatmap
          :x-axis-data="lenXData"
          :y-axis-data="efficiencyData"
          :series-data="lenSeriesData"
          :tooltip-formatter="lenTooltipFormatter"
          x-axis-name="RNA Length"
          y-axis-name="Knockdown Efficiency"
          height="420px"
          :data-zoom-config="highOnlyDataZoomConfig"
          :grid-config="{ top: 60, bottom: 85, left: 95, right: 30 }"
        />
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, PropType } from 'vue';
import BaseHeatmap from './BaseHeatmap.vue';

const props = defineProps({
  dataSource: {
    type: Object as PropType<Record<string, any> | null>,
    required: true,
    default: () => ({})
  }
});
const summaryData = computed(() => {
  if (props.dataSource && typeof props.dataSource === 'object') {
    return props.dataSource?.gcLenHeatmap || {
      efficiencyData: ['Low', 'Medium', 'High'],
      gcHeatmap: { xData: [], yData: [], seriesData: [] },
      lenHeatmap: { xData: [], yData: [], seriesData: [] },
    };
  }
  return {
    efficiencyData: ['Low', 'Medium', 'High'],
    gcHeatmap: { xData: [], yData: [], seriesData: [] },
    lenHeatmap: { xData: [], yData: [], seriesData: [] },
  };
});

const gcXData = computed(() => summaryData.value?.gcHeatmap?.xData || []);
const lenXData = computed(() => summaryData.value?.lenHeatmap?.xData || []);
const efficiencyData = computed(() => summaryData.value?.efficiencyData || ['Low', 'Medium', 'High']);
const gcSeriesData = computed(() => summaryData.value?.gcHeatmap?.seriesData || []);
const lenSeriesData = computed(() => summaryData.value?.lenHeatmap?.seriesData || []);

const highOnlyDataZoomConfig = [
  {
    type: 'inside',
    yAxisIndex: 0,
    startValue: 0,
    endValue: 2,
    filterMode: 'filter'
  },
  {
    type: 'slider',
    yAxisIndex: 0,
    orient: 'vertical',
    right: 0,
    top: 70,
    bottom: 110,
    startValue: 0,
    endValue: 2,
    filterMode: 'filter',
    showDetail: false,
    backgroundColor: '#f7faf6',
    fillerColor: 'rgba(123, 201, 111, 0.28)',
    borderColor: 'rgba(46, 125, 50, 0.18)',
    dataBackground: {
      lineStyle: {
        color: '#cfe3d0'
      },
      areaStyle: {
        color: '#f1f7f1'
      }
    },
    selectedDataBackground: {
      lineStyle: {
        color: '#4caf50'
      },
      areaStyle: {
        color: 'rgba(123, 201, 111, 0.12)'
      }
    },
    handleStyle: {
      color: '#4caf50',
      borderColor: '#2e7d32',
      borderWidth: 1
    },
    moveHandleStyle: {
      color: '#4caf50'
    },
    emphasis: {
      handleStyle: {
        color: '#43a047',
        borderColor: '#2e7d32'
      }
    }
  }
];

const gcTooltipFormatter = (params: any) => {
  const gcLabel = gcXData.value[params.value[0]];
  const efficiencyLabel = efficiencyData.value[params.value[1]];
  return `<b>Knockdown: ${efficiencyLabel}</b><br/>GC Content: ${gcLabel}<br/>Count: ${params.value[2]}`;
};

const lenTooltipFormatter = (params: any) => {
  const lenLabel = lenXData.value[params.value[0]];
  const efficiencyLabel = efficiencyData.value[params.value[1]];
  return `<b>Knockdown: ${efficiencyLabel}</b><br/>RNA Length: ${lenLabel}<br/>Count: ${params.value[2]}`;
};
</script>

<style scoped>
.dual-heatmap {
  width: 100%;
}

.heatmap-row {
  display: flex;
  gap: 16px;
  width: 100%;
}

.heatmap-panel {
  flex: 1 1 0;
  min-width: 0;
}

.panel-title {
  font-size: 1.05rem;
  font-weight: 600;
  color: #2e7d32;
  margin: 0 0 8px;
  text-align: center;
}

@media (max-width: 1024px) {
  .heatmap-row {
    flex-direction: column;
  }
}
</style>
