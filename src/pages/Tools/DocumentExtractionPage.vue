<template>
  <q-page class="q-pa-lg bg-grey-1">
    <div class="max-width-1200 q-mx-auto">
      <div class="row items-center q-mb-lg">
        <div>
          <h1 class="text-h4 q-my-none text-weight-bold text-primary">Paper Data Extraction</h1>
          <div class="text-subtitle1 text-grey-7 q-mt-sm">
            AI-powered structured data extraction from RNAi research papers
          </div>
        </div>
      </div>

      <div class="row q-col-gutter-lg">
        <div class="col-12 col-md-4">
          <q-card flat bordered class="upload-card">
            <q-card-section>
              <div class="text-h6 q-mb-md">1. Upload PDF</div>
              <DocumentUploader
                @extraction-start="handleExtractionStart"
                @extraction-success="handleExtractionSuccess"
                @extraction-error="handleExtractionError"
              />
            </q-card-section>
          </q-card>
        </div>

        <div class="col-12 col-md-8">
          <q-card flat bordered class="result-card full-height">
            <q-card-section>
              <div class="text-h6 q-mb-md">2. Extraction Results</div>

              <div v-if="isExtracting && !extractionResult" class="flex flex-center flex-col q-pa-xl">
                <q-spinner-dots color="primary" size="3em" />
                <div class="q-mt-md text-grey">AI is reading and parsing the document...</div>
              </div>

              <div v-if="errorMsg" class="q-pa-md q-mb-md bg-red-1 text-red-8 rounded-borders">
                <q-icon name="error" size="sm" class="q-mr-sm" />
                {{ errorMsg }}
              </div>

              <ExtractionResultTable
                v-if="extractionResult"
                :result-data="extractionResult"
              />

              <div
                v-if="!isExtracting && !extractionResult && !errorMsg"
                class="flex flex-center q-pa-xl text-grey text-center"
              >
                <q-icon name="article" size="4em" color="grey-4" class="q-mb-sm block" />
                Upload a paper to see extracted structured data here.
              </div>
            </q-card-section>
          </q-card>
        </div>
      </div>
    </div>
  </q-page>
</template>

<script setup>
import { ref } from 'vue'
import { useQuasar } from 'quasar'
import DocumentUploader from 'src/components/AIassistant/DocumentUploader.vue'
import ExtractionResultTable from 'src/components/AIassistant/ExtractionResultTable.vue'

const $q = useQuasar()
const isExtracting = ref(false)
const extractionResult = ref(null)
const errorMsg = ref('')

const handleExtractionStart = () => {
  isExtracting.value = true
  errorMsg.value = ''
  extractionResult.value = null
}

const handleExtractionSuccess = (data) => {
  isExtracting.value = false
  extractionResult.value = data
  $q.notify({
    color: 'positive',
    icon: 'check_circle',
    message: 'Data successfully extracted!'
  })
}

const handleExtractionError = (err) => {
  isExtracting.value = false
  errorMsg.value = err
  $q.notify({
    color: 'negative',
    icon: 'error',
    message: 'Extraction failed: ' + err
  })
}
</script>

<style scoped>
.max-width-1200 {
  max-width: 1200px;
}

.upload-card,
.result-card {
  border-radius: 12px;
  background-color: white;
}
</style>
