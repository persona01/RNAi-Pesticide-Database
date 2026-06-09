<template>
  <q-page class="q-pa-lg bg-grey-1">
    <div class="max-width-1200 q-mx-auto">
      <div class="row items-start justify-between q-mb-lg q-col-gutter-md">
        <div class="col">
          <h1 class="text-h4 q-my-none text-weight-bold text-primary">AI_article_search</h1>
        </div>
      </div>

      <div class="row q-col-gutter-lg">
        <div class="col-12">
          <q-card flat bordered class="upload-card">
            <q-card-section>
              <AIArticleSearchUploader
                @pdf-selected="handlePdfSelected"
                @extraction-start="handleExtractionStart"
                @task-queued="handleTaskQueued"
                @extraction-error="handleExtractionError"
              />
            </q-card-section>
          </q-card>
        </div>

        <div class="col-12">
          <q-card flat bordered class="result-card">
            <q-card-section>
              <div v-if="warningMessage" class="q-mb-md">
                <q-banner class="bg-amber-2 text-amber-10 rounded-borders">
                  <template #avatar>
                    <q-icon name="warning" color="amber-10" />
                  </template>
                  {{ warningMessage }}
                </q-banner>
              </div>

              <div v-if="isExtracting && !extractionResult" class="flex flex-center flex-col q-pa-xl">
                <q-spinner-dots color="primary" size="3em" />
                <div class="q-mt-md text-grey">
                  {{ statusMessage || activeLoadingMessage }}
                </div>
              </div>

              <div v-if="errorMsg" class="q-pa-md q-mb-md bg-red-1 text-red-8 rounded-borders">
                <q-icon name="error" size="sm" class="q-mr-sm" />
                {{ errorMsg }}
              </div>

              <AIArticleSearchResultTable
                v-if="extractionResult"
                :result-data="extractionResult"
              />

              <div v-if="selectedPdfFile" class="q-mt-lg">
                <q-btn
                  unelevated
                  color="primary"
                  :icon="showPreview ? 'visibility_off' : 'visibility'"
                  :label="showPreview ? 'Hide PDF Preview' : 'Open PDF Preview'"
                  @click="togglePreview"
                />
              </div>

              <div
                v-if="!isExtracting && !extractionResult && !errorMsg"
                class="flex flex-center q-pa-xl text-grey text-center"
              >
                <q-icon name="article" size="4em" color="grey-4" class="q-mb-sm block" />
                {{ emptyStateMessage }}
              </div>
            </q-card-section>
          </q-card>
        </div>

        <div v-if="selectedPdfFile && showPreview" class="col-12 q-mt-md">
          <q-card flat bordered class="preview-card">
            <q-card-section>
              <div class="text-h6 q-mb-md">PDF Preview</div>
              <AsyncPdfViewer :file="selectedPdfFile" />
            </q-card-section>
          </q-card>
        </div>
      </div>
    </div>
  </q-page>
</template>

<script setup>
import { onBeforeUnmount, onMounted, ref } from 'vue'
import { useQuasar } from 'quasar'
import { api } from 'src/api/api'
import { timedAsyncComponent } from 'src/utils/perfTracker.js'
import {
  AI_ARTICLE_SEARCH_SESSION_HEADER as SESSION_HEADER,
  getAIArticleSearchSessionId as getSessionId,
} from 'src/utils/aiArticleSearchSession'
import AIArticleSearchUploader from 'src/components/AIArticleSearch/AIArticleSearchUploader.vue'
import AIArticleSearchResultTable from 'src/components/AIArticleSearch/AIArticleSearchResultTable.vue'

const AsyncPdfViewer = timedAsyncComponent('PdfViewer', () => import('src/components/PdfViewer/PdfViewer.vue'), {
  route: '/AI_article_search',
  scope: 'document-extraction',
})

const $q = useQuasar()
const isExtracting = ref(false)
const extractionResult = ref(null)
const errorMsg = ref('')
const selectedPdfFile = ref(null)
const statusMessage = ref('')
const warningMessage = ref('')
const currentTaskId = ref(null)
const showPreview = ref(true)
const pollGeneration = ref(0)
const consecutiveStatusFailures = ref(0)
let statusPollTimer = null
const POLL_BASE_DELAY_MS = 2000
const POLL_MAX_DELAY_MS = 15000
let currentPollDelay = POLL_BASE_DELAY_MS
const sessionId = getSessionId()

const activeLoadingMessage = 'AI_article_search is reading and parsing the document...'
const emptyStateMessage = 'Upload a paper to see AI_article_search results here.'

const cancelTaskUrl = (taskId) => `/api/AI_article_search/tasks/${taskId}/cancel`
const taskStatusUrl = (taskId) => `/AI_article_search/tasks/${taskId}`

const cancelActiveTask = ({ useBeacon = false } = {}) => {
  const taskId = currentTaskId.value
  if (!taskId || !isExtracting.value) return

  const url = cancelTaskUrl(taskId)
  const body = JSON.stringify({
    reason: 'page_unload',
    session_id: sessionId,
  })

  if (useBeacon && navigator?.sendBeacon) {
    const payload = new Blob([body], { type: 'application/json' })
    navigator.sendBeacon(url, payload)
    return
  }

  fetch(url, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      [SESSION_HEADER]: sessionId,
    },
    body,
    keepalive: true,
  }).catch(() => {})
}

const handlePageHide = () => {
  cancelActiveTask({ useBeacon: true })
}

const handleBeforeUnload = () => {
  cancelActiveTask({ useBeacon: true })
}

const stopPolling = () => {
  if (statusPollTimer) {
    clearTimeout(statusPollTimer)
    statusPollTimer = null
  }
  currentPollDelay = POLL_BASE_DELAY_MS
  consecutiveStatusFailures.value = 0
}

const handlePdfSelected = (file) => {
  selectedPdfFile.value = file
  showPreview.value = true
}

const togglePreview = () => {
  showPreview.value = !showPreview.value
}

const handleExtractionStart = () => {
  pollGeneration.value += 1
  isExtracting.value = true
  errorMsg.value = ''
  extractionResult.value = null
  statusMessage.value = 'Uploading paper and creating analysis task...'
  currentTaskId.value = null
  stopPolling()
  warningMessage.value = ''
}

const handleTaskQueued = (payload) => {
  const taskId = payload?.task_id
  if (!taskId) {
    handleExtractionError('Server did not return a task id.')
    return
  }

  currentTaskId.value = taskId
  statusMessage.value = `Task #${taskId} queued. Waiting for analysis to start...`
  isExtracting.value = true
  errorMsg.value = ''
  extractionResult.value = null
  warningMessage.value = ''
  consecutiveStatusFailures.value = 0
  currentPollDelay = POLL_BASE_DELAY_MS
  pollTaskStatus(pollGeneration.value)
}

const pollTaskStatus = async (generation = pollGeneration.value) => {
  if (!currentTaskId.value) return

  try {
    const response = await api.get(taskStatusUrl(currentTaskId.value), {
      headers: {
        [SESSION_HEADER]: sessionId,
      },
    })

    if (generation !== pollGeneration.value) {
      return
    }

    const task = response.data
    consecutiveStatusFailures.value = 0
    warningMessage.value = task.warning_message || ''

    if (task.status === 'done') {
      stopPolling()
      isExtracting.value = false
      currentTaskId.value = null
      extractionResult.value = task.data || null
      warningMessage.value = ''

      $q.notify({
        color: 'positive',
        icon: 'check_circle',
        message: 'AI_article_search data successfully extracted!',
      })
      return
    }

    if (task.status === 'cancelled') {
      stopPolling()
      isExtracting.value = false
      currentTaskId.value = null
      warningMessage.value = ''
      errorMsg.value = 'Analysis was cancelled because the page was refreshed or closed.'
      return
    }

    if (task.status === 'failed') {
      stopPolling()
      isExtracting.value = false
      currentTaskId.value = null
      warningMessage.value = ''
      errorMsg.value = task.error_message || 'Extraction failed'
      $q.notify({
        color: 'negative',
        icon: 'error',
        message: 'Extraction failed: ' + errorMsg.value,
      })
      return
    }

    if (task.status === 'retrying') {
      statusMessage.value = `Task #${task.task_id} hit a temporary error. Retrying automatically...`
    } else {
      const progress = typeof task.progress === 'number' ? ` (${task.progress}%)` : ''
      const stage = task.stage ? ` - ${task.stage}` : ''
      statusMessage.value = `Task #${task.task_id} is ${task.status}${stage}${progress}`
    }
  } catch {
    if (generation !== pollGeneration.value) {
      return
    }

    consecutiveStatusFailures.value += 1
    statusMessage.value = `Status check temporarily failed. Retrying automatically... (${consecutiveStatusFailures.value})`

    if (consecutiveStatusFailures.value >= 5) {
      $q.notify({
        color: 'warning',
        icon: 'cloud_off',
        message: 'Task status is temporarily unavailable. The analysis may still be running.',
      })
    }
  } finally {
    if (generation === pollGeneration.value && isExtracting.value && currentTaskId.value) {
      currentPollDelay = Math.min(
        consecutiveStatusFailures.value > 0 ? currentPollDelay * 2 : POLL_BASE_DELAY_MS,
        POLL_MAX_DELAY_MS,
      )
      statusPollTimer = setTimeout(() => pollTaskStatus(generation), currentPollDelay)
    }
  }
}

const handleExtractionError = (err) => {
  pollGeneration.value += 1
  isExtracting.value = false
  errorMsg.value = err
  statusMessage.value = ''
  warningMessage.value = ''
  stopPolling()
  $q.notify({
    color: 'negative',
    icon: 'error',
    message: 'Extraction failed: ' + err,
  })
}

onMounted(() => {
  window.addEventListener('pagehide', handlePageHide)
  window.addEventListener('beforeunload', handleBeforeUnload)
})

onBeforeUnmount(() => {
  stopPolling()
  window.removeEventListener('pagehide', handlePageHide)
  window.removeEventListener('beforeunload', handleBeforeUnload)
})
</script>

<style scoped>
.max-width-1200 {
  max-width: 1200px;
}

.upload-card,
.result-card,
.preview-card {
  border-radius: 12px;
  background-color: white;
}
</style>
