<template>
  <div class="pdf-viewer q-card q-card--bordered no-shadow">
    <PdfToolbar
      :current-page="currentPage"
      :total-pages="totalPages"
      :can-prev="canPrev"
      :can-next="canNext"
      :loading="pageLoading || docLoading"
      @prev-page="prevPage"
      @next-page="nextPage"
      @jump-page="handleJumpPage"
    />

    <div v-if="error" class="q-pa-xl text-center text-red">
      <q-icon name="error_outline" size="4em" class="q-mb-sm" />
      <div class="text-h6">Failed to load PDF</div>
      <div class="text-subtitle2">{{ error.message || 'Unknown error' }}</div>
    </div>
    
    <div v-else-if="!file && !src" class="q-pa-xl flex flex-center text-grey-5 bg-grey-1" style="min-height: 400px">
      <div class="text-center">
        <q-icon name="picture_as_pdf" size="4em" class="q-mb-md" />
        <div class="text-h6">Preview will appear here after upload</div>
      </div>
    </div>
    
    <PdfPageCanvas
      v-else-if="currentPageObj"
      :pdf-page="currentPageObj"
      :scale="1.3"
    />
  </div>
</template>

<script setup>
import { ref, shallowRef, watch, onUnmounted, markRaw } from 'vue'
import { usePdfDocument } from '../../composables/usePdfDocument'
import { usePdfPagination } from '../../composables/usePdfPagination'
import PdfToolbar from './PdfToolbar.vue'
import PdfPageCanvas from './PdfPageCanvas.vue'

const props = defineProps({
  file: {
    type: [File, Blob],
    default: null
  },
  src: {
    type: String,
    default: null
  }
})

const emit = defineEmits(['document-loaded', 'document-error', 'page-change'])

// Composables setup
const {
  pdfDoc,
  loading: docLoading,
  error,
  loadDocument,
  resetDocument
} = usePdfDocument()

const {
  currentPage,
  totalPages,
  canPrev,
  canNext,
  applyTotalPages,
  setPage,
  nextPage,
  prevPage,
  resetPage
} = usePdfPagination()

// Local state for the rendered page proxy
const currentPageObj = shallowRef(null)
const pageLoading = ref(false)

// 1. Watch for file/src changes to initiate document loading
watch(() => [props.file, props.src], async ([newFile, newSrc]) => {
  console.log('[PdfViewer] props.file or props.src changed:', { newFile: newFile?.name, newSrc })
  resetDocument()
  resetPage()
  currentPageObj.value = null
  
  if (newFile) {
    console.log('[PdfViewer] Loading from file:', newFile.name)
    await loadDocument(newFile)
  } else if (newSrc) {
    console.log('[PdfViewer] Loading from src:', newSrc)
    await loadDocument(newSrc)
  }
}, { immediate: true })

// 2. Watch document loading completion to set pages
watch(pdfDoc, async (newDoc) => {
  if (newDoc) {
    console.log('[PdfViewer] pdfDoc updated, numPages:', newDoc.numPages)
    const total = newDoc.numPages
    applyTotalPages(total)
    emit('document-loaded', { totalPages: total })
    
    // Auto-load first page
    if (total > 0) {
      console.log('[PdfViewer] Auto-fetching first page')
      await fetchPage(currentPage.value)
    }
  }
})

// 3. Watch page navigation changes
watch(currentPage, async (newPage) => {
  console.log('[PdfViewer] currentPage changed to:', newPage)
  if (pdfDoc.value && newPage > 0 && newPage <= totalPages.value) {
    emit('page-change', newPage)
    await fetchPage(newPage)
  }
})

// 4. Watch errors
watch(error, (newErr) => {
  if (newErr) {
    emit('document-error', newErr)
  }
})

// Core fetcher for a single page request
const fetchPage = async (pageNum) => {
  if (!pdfDoc.value) return
  
  console.log('[PdfViewer] Fetching page from document:', pageNum)
  pageLoading.value = true
  try {
    const page = await pdfDoc.value.getPage(pageNum)
    console.log('[PdfViewer] Page proxy received:', page.pageNumber)
    // Cleanup previous page proxy reference to allow GC
    if (currentPageObj.value) {
        // Safe check because Vue proxy might wrap it, better call on the raw object
        try {
          currentPageObj.value.cleanup()
        } catch (cleanupErr) {
          console.warn('[PdfViewer] Cleanup error ignored:', cleanupErr)
        }
    }
    // Prevent Vue from deep-proxying the pdfjs object
    currentPageObj.value = markRaw(page)
  } catch (err) {
    console.error(`[PdfViewer] Error fetching page ${pageNum}:`, err)
  } finally {
    pageLoading.value = false
  }
}

// Handlers
const handleJumpPage = (pageNum) => {
  if (pageNum !== currentPage.value) {
    setPage(pageNum)
  }
}

onUnmounted(() => {
  resetDocument()
})
</script>

<style scoped>
.pdf-viewer {
  display: flex;
  flex-direction: column;
  overflow: hidden;
  border-radius: 8px;
}
</style>
