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
      url="/api/downstream_reference/extract"
      :headers="uploadHeaders"
      label="Upload Scientific Paper (PDF)"
      accept=".pdf"
      field-name="file"
      auto-upload
      @added="onFilesAdded"
      @uploaded="onUploaded"
      @failed="onFailed"
      @uploading="onUploading"
      color="primary"
      text-color="white"
      class="full-width no-shadow custom-uploader"
    >
      <template v-slot:header="scope">
        <q-btn
          unelevated
          color="primary"
          class="full-width q-py-lg"
          @click="triggerFilePick()"
          :loading="scope.isUploading"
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
              <div class="text-subtitle1 text-weight-bold">Processing reference extraction...</div>
            </div>
          </template>
        </q-btn>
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

:deep(.q-uploader__list) {
  display: none;
}
</style>

<script setup>
import { computed, ref } from 'vue'
import { useQuasar } from 'quasar'
import {
  DOWNSTREAM_REFERENCE_SESSION_HEADER,
  getDownstreamReferenceSessionId,
} from 'src/utils/downstreamReferenceSession'

const $q = useQuasar()
const uploader = ref(null)

const nativeFileInput = ref(null)
const uploadHeaders = computed(() => [
  {
    name: DOWNSTREAM_REFERENCE_SESSION_HEADER,
    value: getDownstreamReferenceSessionId(),
  },
])

const triggerFilePick = () => {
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

const emit = defineEmits(['extraction-start', 'task-queued', 'extraction-error', 'pdf-selected'])

const onFilesAdded = (files) => {
  if (files && files.length > 0) {
    emit('pdf-selected', files[0])
  }
}

const onNativeFileChange = (event) => {
  const files = event.target.files
  if (files && files.length > 0) {
    emit('pdf-selected', files[0])
    if (uploader.value) {
      uploader.value.addFiles(files)
    }
  }
  event.target.value = ''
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
    console.warn('Failed to parse downstream reference upload error response', error)
  }

  emit('extraction-error', errorMessage)
}
</script>
