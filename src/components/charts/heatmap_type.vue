<template>
  <div class="heatmap-container relative-position">
    <!-- Back Button for Drilldown -->
    <transition name="q-transition--fade">
      <div v-if="viewMode === 'pest'" class="absolute-top-left q-pa-sm z-top" style="top: 10px; left: 10px;">
        <q-btn
          flat
          dense
          icon="arrow_back"
          text-color="green-10"
          :label="`Back to Orders (Viewing: ${selectedOrder})`"
          class="text-weight-bold bg-white shadow-1"
          style="border-radius: 8px"
          @click="resetView"
        />
      </div>
    </transition>
    
    <BaseHeatmap
      :x-axis-data="xData"
      :y-axis-data="yData"
      :series-data="seriesData"
      :tooltip-formatter="tooltipFormatter"
      :grid-config="gridConfig"
      height="550px"
      @click-cell="handleCellClick"
    />
  </div>
</template>

<script setup lang="ts">
import { ref, computed, PropType } from 'vue';
import BaseHeatmap from './BaseHeatmap.vue';

const props = defineProps({
  dataSource: {
    type: Object as PropType<Record<string, any> | null>,
    required: true,
    default: () => ({})
  }
});

// -- Drilldown State --
const viewMode = ref<'order' | 'pest'>('order');
const selectedOrder = ref<string | null>(null);

const resetView = () => {
  viewMode.value = 'order';
  selectedOrder.value = null;
};

// -- Computed Data for BaseHeatmap --
const summaryData = computed(() => {
  if (props.dataSource && typeof props.dataSource === 'object') {
    return props.dataSource?.typeHeatmap || { orderView: { xData: [], yData: [], seriesData: [] }, pestViews: {} };
  }
  return { orderView: { xData: [], yData: [], seriesData: [] }, pestViews: {} };
});

const processedData = computed(() => {
  const orderView = summaryData.value?.orderView || { xData: [], yData: [], seriesData: [] };
  const pestViews = summaryData.value?.pestViews || {};
  if (viewMode.value === 'pest' && selectedOrder.value && pestViews[selectedOrder.value]) {
    return pestViews[selectedOrder.value];
  }
  return orderView;
});

const xData = computed(() => processedData.value.xData);
const yData = computed(() => processedData.value.yData);
const seriesData = computed(() => processedData.value.seriesData);

const gridConfig = computed(() => ({
  top: viewMode.value === 'pest' ? 85 : 60,
  bottom: 140,
  left: 170,
  right: 30
}));

const tooltipFormatter = (params: any) => {
  const yValue = yData.value[params.value[1]];
  const xValue = xData.value[params.value[0]];
  return `<b>${yValue}</b><br/>${xValue}: ${params.value[2]}`;
};

const handleCellClick = (params: any) => {
  if (viewMode.value === 'order' && params.componentType === 'series') {
    const clickedOrder = yData.value[params.value[1]];
    if (clickedOrder) {
      selectedOrder.value = clickedOrder;
      viewMode.value = 'pest';
    }
  }
};
</script>

<style scoped>
.heatmap-container {
  width: 100%;
}
</style>
