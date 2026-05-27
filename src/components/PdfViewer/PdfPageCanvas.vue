<template>
  <div class="pdf-canvas-container flex flex-center q-pa-md bg-grey-3" style="min-height: 500px">
    <!-- Show spinner when rendering a page -->
    <div v-if="rendering" class="absolute-center z-top">
      <q-spinner-dots color="primary" size="3em" />
    </div>
    
    <canvas 
      ref="pdfCanvas" 
      class="pdf-canvas shadow-4" 
      :style="{ opacity: rendering ? 0.3 : 1, transition: 'opacity 0.2s' }"
    ></canvas>
  </div>
</template>

<script setup>
import { ref, watch, onUnmounted, nextTick } from 'vue'

const props = defineProps({
  pdfPage: {
    type: Object, // The actual pdfjs PageProxy object
    default: null
  },
  scale: {
    type: Number,
    default: 1.5 // Default reasonable view scale
  }
})

const pdfCanvas = ref(null)
const rendering = ref(false)
let currentRenderTask = null

const renderPage = async (page) => {
  console.log('[PdfPageCanvas] Starting render for page:', page?.pageNumber)
  if (!page) {
    console.warn('[PdfPageCanvas] No page provided to render')
    return
  }
  
  await nextTick() // Ensure canvas is in DOM
  
  if (!pdfCanvas.value) {
    console.warn('[PdfPageCanvas] Canvas element not found in DOM yet')
    return
  }

  // Cancel any ongoing render task before starting a new one
  if (currentRenderTask) {
    try {
      await currentRenderTask.cancel()
    } catch (e) {
      // Ignored cancellation exception
    }
  }

  rendering.value = true
  
  try {
    const viewport = page.getViewport({ scale: props.scale })
    const canvas = pdfCanvas.value
    const context = canvas.getContext('2d', { alpha: false }) // Optimize for opaque PDF
    
    // Scale canvas to match device pixel ratio for sharper text
    const outputScale = window.devicePixelRatio || 1
    canvas.width = Math.floor(viewport.width * outputScale)
    canvas.height = Math.floor(viewport.height * outputScale)
    canvas.style.width = Math.floor(viewport.width) + "px"
    canvas.style.height =  Math.floor(viewport.height) + "px"

    const transform = outputScale !== 1 
      ? [outputScale, 0, 0, outputScale, 0, 0] 
      : null

    const renderContext = {
      canvasContext: context,
      transform,
      viewport
    }

    currentRenderTask = page.render(renderContext)
    await currentRenderTask.promise
    console.log('[PdfPageCanvas] Render task finished successfully')
    currentRenderTask = null
  } catch (error) {
    if (error.name !== 'RenderingCancelledException') {
      console.error('[PdfPageCanvas] Error rendering page:', error)
      // We could emit a specific error up if needed
    } else {
      console.log('[PdfPageCanvas] Render task cancelled')
    }
  } finally {
    rendering.value = false
  }
}

watch(() => props.pdfPage, (newPage) => {
  console.log('[PdfPageCanvas] pdfPage prop changed:', newPage?.pageNumber)
  renderPage(newPage)
}, { immediate: true })

onUnmounted(() => {
  if (currentRenderTask) {
    currentRenderTask.cancel().catch(() => {})
  }
})
</script>

<style scoped>
.pdf-canvas-container {
  width: 100%;
  height: 100%;
  overflow: auto;
  position: relative;
  border-bottom-left-radius: 8px;
  border-bottom-right-radius: 8px;
}
.pdf-canvas {
  background-color: white;
  margin: 0 auto;
  display: block;
}
</style>
