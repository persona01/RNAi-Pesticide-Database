<template>
  <div>
    <input
      type="file"
      ref="nativeFileInput"
      @change="onNativeFileChange"
      accept=".pdf"
      style="display: none"
    />

    <q-uploader
      ref="uploader"
      url="/api/AI_article_search/extract"
      :headers="uploadHeaders"
      label="Upload Scientific Paper (PDF)"
      accept=".pdf"
      field-name="file"
      :auto-upload="!selectOnly"
      @added="onFilesAdded"
      @uploaded="onUploaded"
      @failed="onFailed"
      @uploading="onUploading"
      class="full-width no-shadow custom-uploader"
    >
      <template v-slot:header="scope">
        <div class="upload-action-grid" :class="{ 'upload-action-grid-single': !showExample }">
          <div v-if="showExample" class="upload-action-box example-action-box">
            <q-btn
              unelevated
              outline
              color="primary"
              class="full-width q-py-lg example-button"
              :loading="isExampleLoading"
              :disable="scope.isUploading || isExampleLoading"
              @click="launchExampleArticle"
            >
              <div class="column items-center no-wrap">
                <q-icon v-if="!isExampleLoading" name="auto_stories" size="28px" class="q-mb-sm" />
                <div class="text-subtitle2 text-weight-bold">
                  {{ isExampleLoading ? 'Loading Example...' : 'Example Article' }}
                </div>
              </div>

              <template v-slot:loading>
                <div class="column items-center no-wrap">
                  <q-spinner-oval size="16px" class="q-mb-sm" />
                  <div class="text-subtitle2 text-weight-bold">Loading Example...</div>
                </div>
              </template>
            </q-btn>
          </div>


          <div class="upload-action-box upload-action-box-main">
            <q-btn
              unelevated
              color="primary"
              class="full-width q-py-lg upload-button"
              @click="triggerFilePick()"
              :loading="scope.isUploading"
              :disable="scope.isUploading || disabled"
            >
              <div class="column items-center no-wrap">
                <q-icon v-if="!scope.isUploading" name="add" size="32px" class="q-mb-sm" />
                <div class="text-subtitle1 text-weight-bold">
                  {{ scope.isUploading ? 'Extracting Data...' : 'Upload research paper (PDF)' }}
                </div>
              </div>

              <template v-slot:loading>
                <div class="column items-center no-wrap">
                  <q-spinner-oval size="16px" class="q-mb-sm" />
                  <div class="text-subtitle1 text-weight-bold">Processing AI Reader...</div>
                </div>
              </template>
            </q-btn>
          </div>
        </div>
      </template>
      <template v-slot:list="scope">
      </template>
    </q-uploader>
  </div>
</template>

<style scoped>
.custom-uploader {
  border: none;
  background: transparent;
}

:deep(.q-uploader__header) {
  background: transparent;
  color: inherit;
}

.upload-action-grid {
  display: grid;
  grid-template-columns: minmax(220px, 0.38fr) minmax(320px, 0.62fr);
  gap: 20px;
  align-items: stretch;
}
.upload-action-grid-single {
  grid-template-columns: 1fr;
}

.upload-action-box {
  display: flex;
  align-items: stretch;
  min-width: 0;
}


.example-button,
.upload-button {
  min-height: 96px;
  border-radius: 12px;
}

.example-button {
  background: #ffffff;
  border: 1px solid rgba(46, 125, 50, 0.45);
  color: #2e7d32;
}

.upload-button {
  background: #2e7d32;
  color: #ffffff;
}

:deep(.q-uploader__list) {
  display: none;
}

@media (max-width: 599px) {
  .upload-action-grid {
    grid-template-columns: 1fr;
    gap: 14px;
  }
}
</style>

<script setup>
import { computed, onMounted, ref } from 'vue'
import { useQuasar } from 'quasar'
import {
  AI_ARTICLE_SEARCH_SESSION_HEADER,
  getAIArticleSearchSessionId,
} from 'src/utils/aiArticleSearchSession'

const $q = useQuasar()
const { showExample, selectOnly, disabled } = defineProps({
  showExample: { type: Boolean, default: true },
  selectOnly: { type: Boolean, default: false },
  disabled: { type: Boolean, default: false },
})
const uploader = ref(null)

const nativeFileInput = ref(null)
const exampleFile = ref(null)
const isExampleLoading = ref(false)
const exampleLoadError = ref('')
const uploadHeaders = computed(() => [
  {
    name: AI_ARTICLE_SEARCH_SESSION_HEADER,
    value: getAIArticleSearchSessionId(),
  },
])

const emit = defineEmits(['extraction-start', 'task-queued', 'extraction-error', 'pdf-selected'])

const triggerFilePick = () => {
  if (disabled) return
  if (nativeFileInput.value) {
    nativeFileInput.value.click()
  } else {
    $q.notify({
      color: 'negative',
      message: 'File picking system is not ready.',
      position: 'top',
    })
  }
}

const preloadExampleArticle = async () => {
  if (exampleFile.value || isExampleLoading.value) {
    return
  }

  isExampleLoading.value = true
  exampleLoadError.value = ''

  try {
    const response = await fetch('/example/example.pdf', {
      cache: 'force-cache',
    })

    if (!response.ok) {
      throw new Error(`Example PDF request failed: ${response.status}`)
    }

    const blob = await response.blob()
    exampleFile.value = new File([blob], 'example.pdf', {
      type: 'application/pdf',
    })
  } catch (error) {
    console.warn('Failed to preload AI Reader example article', error)
    exampleLoadError.value = 'Example article is unavailable.'
    $q.notify({
      color: 'warning',
      icon: 'info',
      message: exampleLoadError.value,
    })
  } finally {
    isExampleLoading.value = false
  }
}

const launchExampleArticle = async () => {
  if (isExampleLoading.value) {
    $q.notify({
      color: 'info',
      icon: 'hourglass_empty',
      message: 'Example article is still loading.',
    })
    return
  }

  if (!exampleFile.value) {
    await preloadExampleArticle()
  }

  if (!exampleFile.value) {
    $q.notify({
      color: 'negative',
      icon: 'error',
      message: exampleLoadError.value || 'Example article is unavailable.',
    })
    return
  }

  if (uploader.value) {
    uploader.value.addFiles([exampleFile.value])
  }
}

const onFilesAdded = (files) => {
  if (files && files.length > 0) {
    emit('pdf-selected', files[0])
  }
}

const onNativeFileChange = (event) => {
  const file = event.target.files?.[0]
  event.target.value = ''
  if (!file || disabled) return
  if (!/\.pdf$/i.test(file.name)) {
    emit('extraction-error', 'Choose a PDF file.')
    return
  }
  // Workbench drafts stay entirely local until its shared Submit is clicked.
  if (selectOnly) emit('pdf-selected', file)
  else uploader.value?.addFiles([file])
}

const onUploading = () => {
  emit('extraction-start')
}

const onUploaded = (info) => {
  try {
    const rawResponse = info?.xhr?.response || '{}'
    const response = typeof rawResponse === 'string' ? JSON.parse(rawResponse) : rawResponse
    if (response?.task_id) {
      emit('task-queued', response)
    } else {
      emit('extraction-error', response?.details || response?.error || 'Server did not return a task id.')
    }
  } catch {
    emit('extraction-error', info?.xhr?.responseText || 'Failed to parse server response.')
  }
}

const onFailed = (info) => {
  const xhr = info?.xhr
  let errorMessage = xhr?.responseText || xhr?.statusText || 'Upload/Extraction failed'

  try {
    const parsed = xhr?.responseText ? JSON.parse(xhr.responseText) : null
    errorMessage = parsed?.details || parsed?.error || parsed?.message || errorMessage
  } catch (error) {
    console.warn('Failed to parse AI Reader upload error response', error)
  }

  emit('extraction-error', errorMessage)
}

onMounted(() => {
  if (showExample) void preloadExampleArticle()
})
</script>
