<template>
  <div class="rna-graph-container" ref="graphContainer">
    <!-- Fornac will render the SVG here -->
  </div>
</template>

<script lang="ts">
import { defineComponent, ref, onMounted, onBeforeUnmount, watch } from 'vue'
import { onBeforeRouteLeave } from 'vue-router'

let fornacScriptPromise: Promise<void> | null = null

const loadFornacScript = async () => {
  if (typeof window === 'undefined') {
    return
  }

  if ((window as any).fornac?.FornaContainer || (window as any).FornaContainer) {
    return
  }

  if (!fornacScriptPromise) {
    fornacScriptPromise = new Promise((resolve, reject) => {
      const existingScript = document.querySelector('script[data-fornac-loader="true"]') as HTMLScriptElement | null
      if (existingScript) {
        if ((window as any).fornac?.FornaContainer || (window as any).FornaContainer) {
          resolve()
          return
        }

        existingScript.addEventListener('load', () => resolve(), { once: true })
        existingScript.addEventListener('error', () => reject(new Error('Failed to load fornac script')), { once: true })
        return
      }

      const script = document.createElement('script')
      script.src = '/js/fornac.js'
      script.async = true
      script.dataset.fornacLoader = 'true'
      script.onload = () => resolve()
      script.onerror = () => reject(new Error('Failed to load fornac script'))
      document.head.appendChild(script)
    })
  }

  await fornacScriptPromise
}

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
    let renderTimer: ReturnType<typeof setTimeout> | null = null
    let resizeTimer: ReturnType<typeof setTimeout> | null = null
    let isDisposed = false

    const LONG_SEQ_THRESHOLD = 500 // Disable animation above this length
    const VERY_LONG_SEQ_THRESHOLD = 2000 // Simplify further above this length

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

    const cleanupGraph = () => {
      if (renderTimer) {
        clearTimeout(renderTimer)
        renderTimer = null
      }

      if (resizeTimer) {
        clearTimeout(resizeTimer)
        resizeTimer = null
      }

      if (!fornaContainer) {
        if (graphContainer.value) {
          graphContainer.value.innerHTML = ''
        }
        return
      }

      try {
        window.removeEventListener('resize', fornaContainer.setSize)
      } catch (err) {
        console.warn('[RNAStructureGraph] Failed to remove fornac resize listener:', err)
      }

      try {
        if (fornaContainer.force) {
          fornaContainer.force.stop()
        }
        if (typeof fornaContainer.stopAnimation === 'function') {
          fornaContainer.stopAnimation()
        }
        if (typeof fornaContainer.clearNodes === 'function') {
          fornaContainer.clearNodes()
        } else if (typeof fornaContainer.clearRNA === 'function') {
          fornaContainer.clearRNA()
        }
      } catch (err) {
        console.warn('[RNAStructureGraph] Failed to stop fornac instance:', err)
      }

      if (graphContainer.value) {
        graphContainer.value.innerHTML = ''
      }

      fornaContainer = null
    }

    const renderGraph = () => {
      if (isDisposed || !graphContainer.value || !props.sequence || !props.structure) return

      const scrollPos = window.scrollY

      // Load Forna lazily so the shell does not pay for it globally.
      if (!(window as any).fornac?.FornaContainer && !(window as any).FornaContainer) {
        void loadFornacScript()
          .then(() => scheduleRender(0))
          .catch((error) => {
            console.error('[RNAStructureGraph] Failed to load fornac script:', error)
          })
        return
      }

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

    const scheduleRender = (delay = 0) => {
      if (isDisposed) return

      if (renderTimer) {
        clearTimeout(renderTimer)
      }

      renderTimer = setTimeout(() => {
        renderTimer = null
        renderGraph()
      }, delay)
    }

    onMounted(() => {
      isDisposed = false
      scheduleRender(50)
    })
    
    // Split watch: Sequence/Structure change triggers full render; matchIndices only updates colors
    watch([() => props.sequence, () => props.structure], () => {
      scheduleRender()
    })

    watch(() => props.matchIndices, () => {
      if (isDisposed) return

      if (fornaContainer) {
        updateColors()
      } else {
        scheduleRender()
      }
    }, { deep: true })

    // Handle Resize (debounced for performance)
    const handleResize = () => {
      if (isDisposed) return

      if (resizeTimer) clearTimeout(resizeTimer)
      resizeTimer = setTimeout(() => {
        if (!isDisposed && fornaContainer && graphContainer.value) {
          fornaContainer.setSize([graphContainer.value.clientWidth, graphContainer.value.clientHeight])
        }
      }, 200)
    }

    onMounted(() => {
      window.addEventListener('resize', handleResize)
    })

    const disposeGraph = () => {
      isDisposed = true
      window.removeEventListener('resize', handleResize)
      cleanupGraph()
    }

    onBeforeRouteLeave(() => {
      disposeGraph()
    })

    onBeforeUnmount(() => {
      disposeGraph()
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
  outline: none; 
  /* fornac creates svg children, setting display to block is helpful */
  display: flex;
  justify-content: center;
  align-items: center;
}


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
