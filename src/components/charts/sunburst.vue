<template>
  <div class="pest-chart-container">
    <div ref="chartRef" class="chart-wrapper"></div>
  </div>
</template>

<script setup>
import { ref, onMounted, onUnmounted, watch, nextTick } from 'vue'
import * as echarts from 'echarts'
import { useTableData } from '../../utils/useTableData.js'
import { processCSVData } from '../../utils/processCSVData.js'

// 存储五个数据文件内容的响应式数组
const dataFiles = ref([])
// 响应式数据：害虫统计数据（格式：[{name: '害虫A', value: 数量}, ...]）
const pestData = ref([])

// 图表实例
const chartRef = ref(null)
let chartInstance = null

// 加载所有数据文件
const loadDataFiles = async () => {
  const files = ['SIGS', 'MIGS', 'HIGS', 'VIGS', 'OTHERS']
  const loadedData = []
  
  for (const fileName of files) {
    try {
      const { loadData, filteredDataSource } = useTableData(`data/${fileName}.csv`, (data) => 
        processCSVData(data, ['Target Pest'])
      )
      
      await loadData()
      
      loadedData.push({
        fileName,
        data: filteredDataSource.value
      })
    } catch (error) {
      console.error(`Error loading ${fileName}.csv:`, error)
    }
  }
  
  dataFiles.value = loadedData
  
  // 处理所有数据，提取害虫信息并统计
  processPestData(loadedData)
}

// 处理害虫数据
const processPestData = (filesData) => {
  // 合并所有 Target Pest 字段内容
  const allPests = filesData.flatMap(file => {
    if (file.data && Array.isArray(file.data)) {
      return file.data.flatMap(row => {
        const pest = row['Target Pest']
        // 处理可能的数组或字符串形式
        if (Array.isArray(pest)) {
          return pest.filter(p => p)
        } else if (typeof pest === 'string') {
          // 如果是逗号分隔的字符串，分割它
          return pest.split(',').map(p => p.trim()).filter(p => p)
        }
        return pest ? [pest] : []
      })
    }
    return []
  })
  
  // 计算每种害虫出现次数
  const counts = allPests.reduce((acc, pest) => {
    if (pest) {
      acc[pest] = (acc[pest] || 0) + 1
    }
    return acc
  }, {})
  
  // 转换为图表所需格式，按数量排序，并只取前20个
  pestData.value = Object.entries(counts)
    .map(([name, value]) => ({ 
      name, 
      value 
    }))
    .sort((a, b) => b.value - a.value) // 按数量降序排序
    .slice(0, 20) // 只取前20个最常见的害虫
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
  // 确保 DOM 已经渲染
  if (!chartRef.value) {
    console.warn('[ECharts] Chart container not found')
    return
  }
  
  // 确保容器有宽度和高度
  if (chartRef.value.clientWidth === 0 || chartRef.value.clientHeight === 0) {
    console.warn('[ECharts] Chart container has zero width or height')
    return
  }
  
  if (chartInstance) echarts.dispose(chartInstance)
  chartInstance = echarts.init(chartRef.value)

  // 定义颜色调色板
  const colorPalette = [
    '#5470c6', '#91cc75', '#fac858', '#ee6666', '#73c0de',
    '#3ba272', '#fc8452', '#9a60b4', '#ea7ccc', '#516b91',
    '#57935a', '#a5545a', '#8a5a99', '#c77a4d', '#7e9aa9'
  ];

  // 图表配置
  const option = {
    color: colorPalette,
    tooltip: {
      trigger: 'item',
      formatter: '{a} <br/>{b}: {c} ({d}%)'
    },
    series: [
      {
        name: 'Target Pest Distribution',
        type: 'pie',
        radius: ['20%', '70%'],
        roseType: 'radius',
        avoidLabelOverlap: false,
        itemStyle: {
          borderRadius: 2,
          borderColor: '#fff',
          borderWidth: 1
        },
        label: {
          show: true,
          position: 'outside',
          formatter: '{b|{b}: }{c|{c}} {per|{d}%}',
          rich: {
            b: {
              fontSize: 12,
              color: '#333',
              fontWeight: 'bold'
            },
            c: {
              fontSize: 12,
              color: '#666'
            },
            per: {
              fontSize: 10,
              color: '#999'
            }
          }
        },
        labelLine: {
          show: true,
          smooth: 0.2,
          length: 10,
          length2: 15
        },
        data: pestData.value
      }
    ]
  }

  chartInstance.setOption(option)
}

// 监听数据变化，动态更新图表
watch(pestData, (newData) => {
  if (chartInstance) {
    chartInstance.setOption({
      series: [{ data: newData }]
    })
  }
}, { deep: true })

// 组件挂载时初始化图表
onMounted(async () => {
  // 延迟一段时间确保 DOM 已经渲染
  setTimeout(async () => {
    await nextTick()
    initChart()
    loadDataFiles() // 加载数据文件
    
    // 窗口大小变化时重绘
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

// 暴露数据更新接口，供父组件传入统计结果
defineExpose({
  updatePestData: (newData) => {
    pestData.value = newData
  },
  loadDataFiles, // 暴露数据加载方法
  resize: handleResize, // 暴露重绘方法
  // 添加一个方法用于在组件显示时重新初始化图表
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
