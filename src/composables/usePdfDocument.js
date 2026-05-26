import { ref, shallowRef, markRaw } from 'vue'

let pdfjsLibPromise = null
let workerInitPromise = null

const getPdfJsLib = async () => {
  if (!pdfjsLibPromise) {
    pdfjsLibPromise = import('pdfjs-dist')
  }
  return pdfjsLibPromise
}

const ensurePdfWorker = async () => {
  if (workerInitPromise) {
    await workerInitPromise
    return
  }

  workerInitPromise = (async () => {
    const [pdfjsLib, workerModule] = await Promise.all([
      getPdfJsLib(),
      import('pdfjs-dist/build/pdf.worker.min.mjs?url'),
    ])
    if (!pdfjsLib.GlobalWorkerOptions.workerSrc) {
      pdfjsLib.GlobalWorkerOptions.workerSrc = workerModule.default
    }
  })()

  await workerInitPromise
}

export function usePdfDocument() {
  const pdfDoc = shallowRef(null)
  const loading = ref(false)
  const error = ref(null)

  const loadDocument = async (source) => {
    console.log('[usePdfDocument] Starting loadDocument with source:', source instanceof File ? `File: ${source.name}` : source)
    loading.value = true
    error.value = null

    try {
      await ensurePdfWorker()
      const pdfjsLib = await getPdfJsLib()

      let loadingTask

      if (source instanceof File || source instanceof Blob) {
        console.log('[usePdfDocument] Source is File/Blob, converting to ArrayBuffer')
        const arrayBuffer = await source.arrayBuffer()
        loadingTask = pdfjsLib.getDocument({ data: new Uint8Array(arrayBuffer) })
      } else if (typeof source === 'string') {
        console.log('[usePdfDocument] Source is URL string')
        loadingTask = pdfjsLib.getDocument(source)
      } else {
        throw new Error('Unsupported PDF source type.')
      }

      const doc = await loadingTask.promise
      pdfDoc.value = markRaw(doc)
      console.log('[usePdfDocument] Document loaded successfully, total pages:', pdfDoc.value.numPages)
    } catch (err) {
      console.error('[usePdfDocument] Error loading PDF:', err)
      error.value = err
      pdfDoc.value = null
    } finally {
      loading.value = false
    }
  }

  const resetDocument = () => {
    if (pdfDoc.value) {
      pdfDoc.value.destroy?.()
    }
    pdfDoc.value = null
    loading.value = false
    error.value = null
  }

  return {
    pdfDoc,
    loading,
    error,
    loadDocument,
    resetDocument
  }
}
