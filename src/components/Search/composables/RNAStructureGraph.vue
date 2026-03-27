<template>
  <div class="rna-graph-container" ref="graphContainer">
    <!-- Fornac will render the SVG here -->
  </div>
</template>

<script lang="ts">
import { defineComponent, ref, onMounted, onBeforeUnmount, watch } from 'vue'

export default defineComponent({
  name: 'RNAStructureGraph',
  props: {
    sequence: {
      type: String,
      required: true
    },
    structure: {
      type: String,
      required: true
    },
    title: {
      type: String,
      default: 'RNA Structure' // 'MFE' or 'Centroid'
    },
    matchIndices: {
      type: Object as () => { start: number, end: number } | null,
      default: null
    }
  },
  setup(props) {
    const graphContainer = ref<HTMLElement | null>(null)
    let fornaContainer: any = null

    // 性能阈值常量
    const LONG_SEQ_THRESHOLD = 500   // 超过此长度关闭动画
    const VERY_LONG_SEQ_THRESHOLD = 2000 // 超过此长度进一步简化

    const updateColors = () => {
      if (!fornaContainer || !props.sequence) return

      const seqLen = props.sequence.length
      const colorValues: Record<number, string> = {}
      const startIdx = props.matchIndices?.start ?? -1
      const endIdx = props.matchIndices?.end ?? -1

      for (let i = 1; i <= seqLen; i++) {
        if (startIdx !== -1 && i >= startIdx && i <= endIdx) {
          colorValues[i] = '#ff0000' // Red for match
        } else {
          colorValues[i] = '#90ee90' // LightGreen for non-match
        }
      }

      const customColorsObject = {
        colorValues: {
          [props.title]: colorValues
        }
      }

      fornaContainer.addCustomColors(customColorsObject)
      fornaContainer.changeColorScheme('custom')
    }

    const renderGraph = () => {
      if (!graphContainer.value || !props.sequence || !props.structure) return

      const scrollPos = window.scrollY

      // Use the globally injected FornaContainer
      const FornaCtor = (window as any).fornac?.FornaContainer || (window as any).FornaContainer
      
      if (!FornaCtor) {
        console.error("FornaContainer not loaded globally")
        return
      }

      const seqLen = props.sequence.length
      const isLong = seqLen > LONG_SEQ_THRESHOLD
      const isVeryLong = seqLen > VERY_LONG_SEQ_THRESHOLD
      const labelInterval = isVeryLong ? 100 : isLong ? 50 : 10
      const useAnimation = !isLong

      // If container doesn't exist yet, create it
      if (!fornaContainer) {
        fornaContainer = new FornaCtor(graphContainer.value, {
          animation: useAnimation,
          allowPanningAndZooming: true,
          labelInterval: labelInterval,
          initialSize: [graphContainer.value.clientWidth || 400, graphContainer.value.clientHeight || 400],
          applyForce: useAnimation,
          transitionDuration: isLong ? 0 : 500
        })
      } else {
        // Reuse instance: clear previous RNA and update dimensions/animation
        fornaContainer.clearRNA()
        fornaContainer.setOptions({
          animation: useAnimation,
          labelInterval: labelInterval,
          applyForce: useAnimation
        })
      }

      const options = {
        sequence: props.sequence,
        structure: props.structure,
        name: props.title
      }

      fornaContainer.addRNA(props.structure, options)
      
      // Update colors after adding RNA
      updateColors()

      if (isLong && fornaContainer.force) {
        fornaContainer.force.stop()
      }

      window.scrollTo(0, scrollPos)
    }

    onMounted(() => {
      setTimeout(renderGraph, 50)
    })
    
    // Split watch: Sequence/Structure change triggers full render; matchIndices only updates colors
    watch([() => props.sequence, () => props.structure], () => {
      renderGraph()
    })

    watch(() => props.matchIndices, () => {
      if (fornaContainer) {
        updateColors()
      } else {
        renderGraph()
      }
    }, { deep: true })

    // Handle Resize (debounced for performance)
    let resizeTimer: ReturnType<typeof setTimeout> | null = null
    const handleResize = () => {
      if (resizeTimer) clearTimeout(resizeTimer)
      resizeTimer = setTimeout(() => {
        if (fornaContainer && graphContainer.value) {
          fornaContainer.setSize([graphContainer.value.clientWidth, graphContainer.value.clientHeight])
        }
      }, 200)
    }

    onMounted(() => {
      window.addEventListener('resize', handleResize)
    })

    onBeforeUnmount(() => {
      window.removeEventListener('resize', handleResize)
      if (resizeTimer) clearTimeout(resizeTimer)
      if (fornaContainer) {
        // 停止力模拟以释放 CPU
        if (fornaContainer.force) fornaContainer.force.stop()
        if (graphContainer.value) {
          graphContainer.value.innerHTML = ''
        }
      }
    })

    return {
      graphContainer
    }
  }
})
</script>

<style scoped>
.rna-graph-container {
  width: 100%;
  height: 400px;
  background-color: #fafafa;
  border: 1px solid #eee;
  border-radius: 8px;
  overflow: hidden;
  position: relative;
  outline: none; /* 防止聚焦时的外框 */
  /* fornac creates svg children, setting display to block is helpful */
  display: flex;
  justify-content: center;
  align-items: center;
}

/* 强制修改 Forna 生成的 SVG 元素颜色 */
.rna-graph-container :deep(.basepair),
.rna-graph-container :deep(.link.basepair) {
  stroke: #90ee90 !important;
  stroke-opacity: 0.8;
}

.rna-graph-container :deep(.backbone),
.rna-graph-container :deep(.link.backbone) {
  stroke: #90ee90 !important;
  stroke-opacity: 0.5;
}

.rna-graph-container :deep(.node),
.rna-graph-container :deep(.outline_node) {
  stroke: #90ee90 !important;
}
</style>
