<template>
  <div v-if="resultData" class="q-pa-md">
    <div class="row items-center q-mb-md">
      <div class="text-h6">Extraction Results</div>
      <q-space />
      <q-chip color="primary" text-color="white" icon="category">
        Category: {{ resultData.category.toUpperCase() }}
      </q-chip>
      <q-btn
        color="secondary"
        icon="cloud_upload"
        label="Submit to Database"
        class="q-ml-sm"
        :loading="isSaving"
        @click="submitToDatabase"
      >
        <q-tooltip>Submit these records to the RNAi.db {{ resultData.category }} table</q-tooltip>
      </q-btn>
    </div>

    <q-card flat bordered class="q-mb-md">
      <q-card-section>
        <div class="text-subtitle2 text-grey-8">Classification Reasoning</div>
        <div>{{ resultData.classification_reasoning }}</div>
      </q-card-section>
    </q-card>

    <q-table
      v-if="resultData.records && resultData.records.length > 0"
      :rows="resultData.records"
      :columns="columns"
      row-key="id"
      flat
      bordered
      wrap-cells
      :pagination="{ rowsPerPage: 10 }"
    >
      <template v-slot:body-cell-confidence="props">
        <q-td :props="props">
          <q-badge :color="getConfidenceColor(props.value)">
            {{ (props.value * 100).toFixed(0) }}%
          </q-badge>
        </q-td>
      </template>

      <!-- RNA Sequence truncation -->
      <template v-slot:body-cell-rna_sequence="props">
        <q-td :props="props">
          <div class="ellipsis" style="max-width: 150px" :title="props.value">
            {{ props.value }}
          </div>
        </q-td>
      </template>
    </q-table>

    <div v-else class="text-center q-pa-lg text-grey">
      No specific experimental records were extracted from this document based on the schema.
    </div>
  </div>
</template>

<script setup>
import { computed, ref } from 'vue'
import { api } from 'src/api/api'
import { useQuasar } from 'quasar'

const props = defineProps({
  resultData: {
    type: Object,
    default: null
  }
})

const $q = useQuasar()
const isSaving = ref(false)

const submitToDatabase = async () => {
  if (!props.resultData || !props.resultData.records || props.resultData.records.length === 0) return
  
  isSaving.value = true
  try {
    const response = await api.post('/document/save', {
      category: props.resultData.category,
      records: props.resultData.records,
      source_file: props.resultData.source_file,
      file_path: props.resultData.file_path,
      mime_type: props.resultData.mime_type,
      sha256: props.resultData.sha256
    })
    
    $q.notify({
      color: 'positive',
      icon: 'check_circle',
      message: response.data.message || 'Records submitted successfully!'
    })
  } catch (error) {
    console.error('Submit error:', error)
    $q.notify({
      color: 'negative',
      icon: 'error',
      message: error.response?.data?.error || 'Failed to submit records to database.'
    })
  } finally {
    isSaving.value = false
  }
}

// Dynamically generate columns based on the first record's keys (to handle different schemas)
const columns = computed(() => {
  if (!props.resultData || !props.resultData.records || props.resultData.records.length === 0) {
    return []
  }

  const firstRecord = props.resultData.records[0]
  
  // Base fields that we always want to show first if they exist
  const priorityKeys = ['target_pest', 'target_gene', 'rna_sequence', 'knockdown_efficiency']
  
  const cols = []
  
  // Add priority keys first
  priorityKeys.forEach(key => {
    if (key in firstRecord) {
      cols.push(makeColumn(key))
    }
  })

  // Add remaining keys
  Object.keys(firstRecord).forEach(key => {
    if (!priorityKeys.includes(key)) {
      cols.push(makeColumn(key))
    }
  })

  return cols
})

const makeColumn = (key) => {
  // Format the key to a readable label (e.g., target_gene -> Target Gene)
  const label = key.split('_').map(word => word.charAt(0).toUpperCase() + word.slice(1)).join(' ')
  
  return {
    name: key,
    required: true,
    label: label,
    align: 'left',
    field: row => row[key] !== null ? row[key] : 'N/A',
    sortable: true
  }
}

const getConfidenceColor = (val) => {
  if (val >= 0.8) return 'green'
  if (val >= 0.5) return 'orange'
  return 'red'
}
</script>
