<template>
  <div>
    <!-- Native hidden file input for foolproof file picking -->
    <input 
      type="file" 
      ref="nativeFileInput" 
      @change="onNativeFileChange" 
      accept=".pdf" 
      style="display: none" 
    />

    <q-uploader
      ref="uploader"
      url="/api/document/extract"
      label="Upload Scientific Paper (PDF)"
      accept=".pdf"
      field-name="file"
      auto-upload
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
          :color="uploadCount >= MAX_UPLOADS ? 'grey-5' : 'primary'" 
          class="full-width q-py-lg" 
          @click="uploadCount >= MAX_UPLOADS ? notifyLimit() : triggerFilePick()"
          :loading="scope.isUploading"
        >
          <div class="column items-center no-wrap">
            <q-icon v-if="!scope.isUploading" name="add" size="32px" class="q-mb-sm" />
            <div class="text-subtitle1 text-weight-bold">
              {{ uploadCount >= MAX_UPLOADS ? 'Daily limit reached' : (scope.isUploading ? 'Extracting Data...' : 'Upload research paper (PDF)') }}
            </div>
          </div>
          
          <template v-slot:loading>
            <div class="column items-center no-wrap">
              <q-spinner-oval size="16px" class="q-mb-sm" />
              <div class="text-subtitle1 text-weight-bold">AI is extracting data...</div>
            </div>
          </template>
        </q-btn>
      </template>
      <template v-slot:list="scope">
        <!-- Empty list to hide the white box area -->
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
import { ref } from 'vue'
import { useQuasar } from 'quasar'

const $q = useQuasar()
const uploader = ref(null)
const uploadCount = ref(0)
const MAX_UPLOADS = 5

const nativeFileInput = ref(null)

const triggerFilePick = () => {
  if (nativeFileInput.value) {
    nativeFileInput.value.click()
  } else {
    $q.notify({
      color: 'negative',
      message: 'File picking system is not ready.',
      position: 'top'
    })
  }
}

const onNativeFileChange = (event) => {
  const files = event.target.files
  if (files && files.length > 0 && uploader.value) {
    uploader.value.addFiles(files)
  }
  // Reset to allow picking the same file again if needed
  event.target.value = ''
}

const emit = defineEmits(['extraction-start', 'extraction-success', 'extraction-error'])

const notifyLimit = () => {
  $q.notify({
    color: 'warning',
    textColor: 'black',
    icon: 'warning',
    message: 'Daily upload limit reached (5/5)',
    position: 'top',
    timeout: 3000
  })
}

const onUploading = (info) => {
  if (uploadCount.value >= MAX_UPLOADS) {
    notifyLimit()
    return
  }
  emit('extraction-start')
}

const onUploaded = (info) => {
  uploadCount.value++
  try {
    const response = JSON.parse(info.xhr.response)
    emit('extraction-success', response.data)
  } catch (e) {
    emit('extraction-error', 'Failed to parse server response.')
  }
}

const onFailed = (info) => {
  // If we wanted to be strict we could decrement uploadCount if it failed before reaching server
  emit('extraction-error', info.xhr.statusText || 'Upload/Extraction failed')
}
</script>
