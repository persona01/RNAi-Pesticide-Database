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
    // 支持鼠标滚轮缩放、拖拽平移
    roam: true,
    
    // Tooltip: 鼠标悬浮显示节点名称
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
            
            // 1. 布局定位 (radial)
            layout: 'radial',
            
            // 核心要求 1：关闭节点折叠功能
            expandAndCollapse: false,

            // 核心要求 2：内圈约15%、外圈约90% 
            // 在 ECharts radial 布局中，它取决于 top/bottom/left/right 边距来限制图表外圈极度。
            // 100% - (5%*2) = 90%
            top: '5%',
            bottom: '5%',
            left: '5%',
            right: '5%',
            
            // 样式要求 1：隐藏所有节点图标 (无小圆点)
            symbol: 'emptyCircle',
            symbolSize: 0, 

            // 连线为1px黑色实线（radial 布局使用默认曲线，不支持 polyline）
            lineStyle: {
                color: '#000000',
                width: 1,
                opacity: 0.8,
                type: 'solid'
            },

            // 样式要求 2：中间节点不显示标签，仅叶子节点显示标签
            label: {
                show: false // 中间的不显示
            },
            leaves: {
                label: {
                    show: true,              // 仅让末端点显示标签
                    position: 'right',       // 统一在末端向外(右)发散
                    verticalAlign: 'middle',
                    align: 'left',           // 靠左对齐文本
                    fontSize: 10,            // 10号字体
                    color: '#000000',        // 黑色
                    distance: 10             // 文本与连线端点的间距
                }
            }
        }
    ]
  };

  chartInstance.setOption(option, true)
}

// --- Lifecycle ---
// 防抖函数用于 Resize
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

// 暴露 API 给父组件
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
  min-height: 800px; /* Tree 最好留有充分的高度 */
  display: flex;
  position: relative;
}

.chart-wrapper {
  width: 100%;
  height: 100%;
  min-height: 800px;
}
</style>
