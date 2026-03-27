<template>
  <div class="pest-chart-container">
    <div ref="chartRef" class="chart-wrapper"></div>
  </div>
</template>

<script setup>
import { ref, onMounted, onUnmounted, watch, nextTick } from 'vue'
import * as echarts from 'echarts'
import { fetchPestStats } from '../../api/api.js'

// 响应式数据：害虫统计数据
const pestData = ref([])

// 图表实例
const chartRef = ref(null)
let chartInstance = null

// 从后端 API 加载统计数据
const loadDataFiles = async () => {
  try {
    const result = await fetchPestStats()
    pestData.value = result.data || []
  } catch (error) {
    console.error('Error loading pest stats:', error)
  }
}

// 防抖函数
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

// 监听窗口大小变化，重绘图表（使用防抖）
const handleResize = debounce(() => {
  if (chartInstance) {
    chartInstance.resize()
  }
}, 300)

// 初始化图表
const initChart = () => {
  if (!chartRef.value) return;
  if (chartRef.value.clientWidth === 0 || chartRef.value.clientHeight === 0) return;
  
  if (chartInstance) echarts.dispose(chartInstance);
  chartInstance = echarts.init(chartRef.value);

  // 对数据进行排序，确保颜色梯度与占比对应（从低到高）
  const sortedData = [...pestData.value].sort((a, b) => a.value - b.value);
  if (sortedData.length === 0) return;

  // 动态生成色彩：从紫（占比低）到红（占比高）
  const colorCount = sortedData.length;
  const colorPalette = sortedData.map((item, index) => {
    const ratio = index / (colorCount - 1 || 1);
    const hue = 280 - (ratio * 280);
    return `hsl(${hue}, 70%, 65%)`;
  });

  // 设置等差数列高度
  // 基准值和步长，确保视觉上错落有致
  const baseHeight = 20;
  const step = 4;
  const maxValue = baseHeight + colorCount * step + 5;
  
  // 动态生成透明图层
  const pieSeriesList = sortedData.map((d, i) => {
    const currentVal = baseHeight + i * step; // 当前这根柱子的高度值
    // 精确计算该柱子在极坐标画布上达到外圈的百分比
    const radiusPct = 15 + (currentVal / maxValue) * (80 - 15);
    
    return {
      type: 'pie',
      silent: true,
      radius: ['15%', `${radiusPct}%`], // 外圈半径正好卡在当前这根柱子的顶部
      clockwise: false,
      startAngle: 90,
      data: sortedData.map((item, index) => ({
        value: 1, // 确保角度均分对齐
        name: item.name,
        realValue: item.value,
        itemStyle: { color: 'transparent' },
        labelLine: {
          show: index === i, // 只有索引对上的那条数据才显示连线，确保只引出一条线
          lineStyle: { color: colorPalette[index] },
          smooth: 0.2,
          length: 15,
          length2: 10
        },
        label: {
          show: index === i, // 只有索引对上的那条数据才显示文字
          position: 'outside',
          color: '#333',
          formatter: `{b|${item.name}}`,
          rich: {
            b: { fontSize: 12, color: '#333', fontWeight: 'bold' },
          }
        }
      }))
    };
  });
  
  const option = {
    // 极坐标系设置
    angleAxis: {
      type: 'category',
      data: sortedData.map(d => d.name),
      startAngle: 90,
      clockwise: false, // 逆时针排列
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
        // 核心视觉层：使用极坐标柱状图实现等宽等差扇形
        type: 'bar',
        name: 'Pest Order Diversity',
        coordinateSystem: 'polar',
        data: sortedData.map((d, i) => ({
          value: baseHeight + i * step, // 高度为等差数列
          name: d.name,
          itemStyle: {
            color: colorPalette[i],
            borderRadius: 8,
            borderColor: '#fff',
            borderWidth: 2
          }
        })),
        barCategoryGap: '0%', // 固定宽度（扇形）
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
}

// 监听数据变化，动态更新图表
watch(pestData, () => {
  initChart();
}, { deep: true });

// 组件挂载时初始化图表
onMounted(async () => {
  setTimeout(async () => {
    await nextTick()
    initChart()
    loadDataFiles()
    
    window.addEventListener('resize', handleResize)
  }, 100)
})

// 组件卸载时清理事件监听器
onUnmounted(() => {
  window.removeEventListener('resize', handleResize)
  if (chartInstance) {
    echarts.dispose(chartInstance)
  }
})

// 暴露数据更新接口
defineExpose({
  updatePestData: (newData) => {
    pestData.value = newData
  },
  loadDataFiles,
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
