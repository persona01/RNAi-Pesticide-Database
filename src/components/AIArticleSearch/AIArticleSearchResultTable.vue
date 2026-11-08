<template>
  <div v-if="resultData" class="q-pa-md">
    <div v-if="isIrrelevant" class="column items-center q-pa-xl bg-orange-1 rounded-borders border-orange-2">
      <q-icon name="report_problem" color="warning" size="4em" class="q-mb-md" />
      <div class="text-h6 text-weight-bold text-orange-9 q-mb-sm">Reference Relevance Check Failed</div>
      <div class="text-subtitle1 text-grey-8 text-center">
        The uploaded paper does not appear to match the AI Reader extraction scope.
      </div>
      <div class="q-mt-md text-caption text-grey-6 text-center" style="max-width: 500px">
        <strong>Decision Logic:</strong> {{ classificationReasoning }}
      </div>
    </div>

    <template v-else>
      <div class="row items-center q-mb-md">
        <div class="text-h6">Extraction Results</div>
        <q-space />
        <q-chip color="primary" text-color="white" icon="category">
          Category: {{ String(primaryCategory).toUpperCase() }}
        </q-chip>
      </div>

      <q-card flat bordered class="q-mb-md">
        <q-card-section>
          <div class="text-subtitle2 text-grey-8">Classification Reasoning</div>
          <div>{{ classificationReasoning }}</div>
        </q-card-section>
      </q-card>

      <p v-if="focusedRecordId && focusedRecordIndex < 0" class="text-warning" role="status">
        This record is not available in the current extraction result. The report may refer to an earlier extraction.
      </p>
      <q-table
        ref="resultTable"
        v-model:pagination="pagination"
        v-if="displayRecords.length > 0"
        :rows="displayRows"
        :columns="tableColumns"
        row-key="__row_key"
        flat
        bordered
        wrap-cells
      >
        <template v-slot:header="props">
          <q-tr :props="props">
            <q-th v-for="col in props.cols" :key="col.name" :props="props">
              {{ col.label }}
            </q-th>
          </q-tr>
        </template>

        <template v-slot:body="props">
          <q-tr :props="props" :class="{ 'extraction-record-highlight': isFocused(props.row) }"
            :data-focused-record="isFocused(props.row) ? 'true' : undefined">
            <q-td v-for="col in props.cols" :key="col.name" :props="props">
              <template v-if="typeof col.value === 'string' && col.value.length > 120">
                <div class="ellipsis" style="max-width: 220px" :title="col.value">
                  {{ col.value }}
                </div>
              </template>
              <template v-else>
                {{ col.value }}
              </template>
            </q-td>
          </q-tr>
        </template>
      </q-table>

      <div v-else class="text-center q-pa-lg text-grey">
        No structured records were extracted from this document.
      </div>
    </template>
  </div>
</template>

<script setup>
import { computed, nextTick, ref, watch } from 'vue'
import { extractionRecordMatches } from '../AIWorkbench/recordNavigation.js'
import { getAIReaderDisplayModel } from './aiReaderResultAdapter.js'

const props = defineProps({
  focusedRecordId: { type: String, default: '' },
  resultData: {
    type: Object,
    default: null,
  },
})

const resultTable = ref(null)
const pagination = ref({ page: 1, rowsPerPage: 10, sortBy: null, descending: false })
const isFocused = (row) => extractionRecordMatches(row, props.focusedRecordId)
const focusedRecordIndex = computed(() => displayRows.value.findIndex(isFocused))

const displayRows = computed(() => {
  if (!props.resultData) {
    return []
  }

  return displayRecords.value.map((record, index) => ({
    ...record,
    __row_key: record.projection_id || index,
  }))
})

const displayModel = computed(() => (
  props.resultData
    ? getAIReaderDisplayModel(props.resultData)
    : { columns: [], rows: [], classification: { isIrrelevant: false, primaryCategory: '', reasoning: '' } }
))
const isIrrelevant = computed(() => displayModel.value.classification.isIrrelevant)
const primaryCategory = computed(() => displayModel.value.classification.primaryCategory)
const classificationReasoning = computed(() => displayModel.value.classification.reasoning)

const displayRecords = computed(() => {
  if (!props.resultData) {
    return []
  }

  return displayModel.value.rows
})

const tableColumns = computed(() => {
  if (!displayColumns.value.length) {
    return []
  }

  return [{ name: 'display_label', label: 'Record label', field: 'display_label', align: 'left', sortable: true }, ...displayColumns.value.map((key) => ({
    name: key,
    required: true,
    label: key,
    align: 'left',
    field: (row) => (row[key] !== null && row[key] !== undefined && row[key] !== '' ? row[key] : 'N/A'),
    sortable: true,
  }))]
})

const displayColumns = computed(() => {
  if (!props.resultData) {
    return []
  }

  return displayModel.value.columns
})
watch([() => props.focusedRecordId, displayRows], async () => {
  if (!props.focusedRecordId || focusedRecordIndex.value < 0) return
  const size = pagination.value.rowsPerPage
  pagination.value = { ...pagination.value, page: size ? Math.floor(focusedRecordIndex.value / size) + 1 : 1,
    sortBy: null, descending: false }
  await nextTick()
  resultTable.value?.$el?.querySelector('[data-focused-record="true"]')?.scrollIntoView({ block: 'nearest' })
}, { immediate: true, flush: 'post' })
</script>

<style scoped>
:deep(.extraction-record-highlight > td) { background: #e0f2ed; border-top: 2px solid #268575; border-bottom: 2px solid #268575; }
</style>

