<template>
  <div class="heatmap-container">
    <div ref="chartRef" class="chart-wrapper"></div>
  </div>
</template>

<script setup lang="ts">
import { ref, onMounted, onBeforeUnmount, watchEffect, nextTick } from 'vue';
import { useRoute } from 'vue-router';
import * as echarts from 'echarts';
import type { ECharts, EChartsOption } from 'echarts';
import { useTableData } from 'src/utils/useTableData';

// 定义图表容器的ref
const chartRef = ref<HTMLDivElement | null>(null);
// 图表实例
let chartInstance: ECharts | null = null;
// 路由实例
const route = useRoute();
// 重试计数器
let retryCount = 0;
const maxRetries = 10;

// 根据当前路由确定要加载的CSV文件
const getCurrentCsvUrl = () => {
  switch (route.name) {
    case 'sigs':
      return '/data/SIGS.csv';
    case 'higs':
      return '/data/HIGS.csv';
    case 'migs':
      return '/data/MIGS.csv';
    case 'vigs':
      return '/data/VIGS.csv';
    case 'potential-target-genes':
      return '/data/OTHERS.csv';
    default:
      return '/data/SIGS.csv'; // 默认加载SIGS.csv
  }
};

// 使用useTableData加载当前页面对应的数据
const { filteredDataSource: currentData, loadData } = useTableData(getCurrentCsvUrl());

// 初始化图表
const initChart = async () => {
  if (!chartRef.value) {
    retryCount++;
    if (retryCount < maxRetries) {
      console.warn(`[ECharts] chartRef not available, retrying... (${retryCount}/${maxRetries})`);
      setTimeout(initChart, 100);
    } else {
      console.error('[ECharts] Failed to get chartRef after maximum retries');
    }
    return;
  }

  // 检查容器尺寸
  if (chartRef.value.clientWidth === 0 || chartRef.value.clientHeight === 0) {
    retryCount++;
    if (retryCount < maxRetries) {
      console.warn(`[ECharts] Container has zero width or height, delaying initialization... (${retryCount}/${maxRetries})`);
      // 延迟一段时间再尝试初始化
      setTimeout(initChart, 200);
    } else {
      console.error('[ECharts] Container has zero width or height after maximum retries');
    }
    return;
  }

  // 重置重试计数
  retryCount = 0;

  // 销毁已存在的实例
  if (chartInstance) {
    chartInstance.dispose();
  }

  // 创建新实例
  chartInstance = echarts.init(chartRef.value);

  // 处理数据
  let heatmapData: any[] = [];
  let xAxisData: string[] = [];
  let yAxisData: string[] = [];

  if (currentData.value && currentData.value.length > 0) {
    // 为示例创建一些基于实际数据的热力图数据
    // 提取Target Pest作为X轴数据
    const pests = Array.from(new Set(currentData.value.map(item => item['Target Pest'] || 'Unknown')));
    xAxisData = pests.slice(0, 20); // 限制数量以便显示

    // Y轴使用Developmental Stage
    const stages = Array.from(new Set(currentData.value.map(item => item['Pest Developmental Stage'] || 'Unknown')));
    yAxisData = stages.slice(0, 10);

    // 创建热力图数据 [xIndex, yIndex, value]
    heatmapData = [];
    xAxisData.forEach((pest, xIndex) => {
      yAxisData.forEach((stage, yIndex) => {
        // 计算这个害虫和发育阶段组合的数量
        const count = currentData.value.filter(item => 
          (item['Target Pest'] || 'Unknown') === pest && 
          (item['Pest Developmental Stage'] || 'Unknown') === stage
        ).length;
        
        if (count > 0) {
          heatmapData.push([xIndex, yIndex, count]);
        }
      });
    });
  } else {
    // 如果没有数据，使用示例数据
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

  // 图表配置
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

  // 设置图表配置
  chartInstance.setOption(option);
};

// 响应窗口大小变化
const handleResize = () => {
  if (chartInstance && chartRef.value) {
    // 检查容器是否仍然有有效尺寸
    if (chartRef.value.clientWidth > 0 && chartRef.value.clientHeight > 0) {
      chartInstance.resize();
    }
  }
};

// 组件挂载时初始化图表
onMounted(() => {
  // 使用nextTick确保DOM渲染完成后再初始化图表
  nextTick(() => {
    initChart();
  });
  
  window.addEventListener('resize', handleResize);
  
  // 加载初始数据
  loadData();
});

// 组件卸载时销毁图表
onBeforeUnmount(() => {
  window.removeEventListener('resize', handleResize);
  if (chartInstance) {
    chartInstance.dispose();
    chartInstance = null;
  }
  // 重置重试计数
  retryCount = 0;
});

// 监听路由变化，加载对应的数据
watchEffect(() => {
  // 当路由变化时，重新获取数据
  loadData();
  
  // 数据变化时重新初始化图表
  if (chartInstance) {
    nextTick(() => {
      initChart();
    });
  }
});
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