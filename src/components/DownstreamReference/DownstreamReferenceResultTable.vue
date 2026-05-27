<template>
  <div v-if="resultData" class="q-pa-md">
    <div v-if="resultData.is_irrelevant" class="column items-center q-pa-xl bg-orange-1 rounded-borders border-orange-2">
      <q-icon name="report_problem" color="warning" size="4em" class="q-mb-md" />
      <div class="text-h6 text-weight-bold text-orange-9 q-mb-sm">Reference Relevance Check Failed</div>
      <div class="text-subtitle1 text-grey-8 text-center">
        The uploaded paper does not appear to match the downstream reference extraction scope.
      </div>
      <div class="q-mt-md text-caption text-grey-6 text-center" style="max-width: 500px">
        <strong>Decision Logic:</strong> {{ resultData.classification_reasoning }}
      </div>
    </div>

    <template v-else>
      <div class="row items-center q-mb-md">
        <div class="text-h6">Extraction Results</div>
        <q-space />
        <q-chip color="primary" text-color="white" icon="category">
          Category: {{ String(resultData.category || '').toUpperCase() }}
        </q-chip>
      </div>

      <q-card flat bordered class="q-mb-md">
        <q-card-section>
          <div class="text-subtitle2 text-grey-8">Classification Reasoning</div>
          <div>{{ resultData.classification_reasoning }}</div>
        </q-card-section>
      </q-card>

      <q-table
        v-if="displayRecords.length > 0"
        :rows="displayRows"
        :columns="tableColumns"
        row-key="__row_key"
        flat
        bordered
        wrap-cells
        :pagination="{ rowsPerPage: 10 }"
      >
        <template v-slot:header="props">
          <q-tr :props="props">
            <q-th v-for="col in props.cols" :key="col.name" :props="props">
              {{ col.label }}
            </q-th>
          </q-tr>
        </template>

        <template v-slot:body="props">
          <q-tr :props="props">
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
import { computed } from 'vue'

const props = defineProps({
  resultData: {
    type: Object,
    default: null,
  },
})

const displayRows = computed(() => {
  if (!props.resultData) {
    return []
  }

  return displayRecords.value.map((record, index) => ({
    ...record,
    __row_key: record.id ?? record.record_id ?? index,
  }))
})

const displayRecords = computed(() => {
  if (!props.resultData) {
    return []
  }

  return props.resultData.display_records
    || props.resultData.normalized_records
    || props.resultData.records
    || []
})

const tableColumns = computed(() => {
  if (!displayColumns.value.length) {
    return []
  }

  return displayColumns.value.map((key) => ({
    name: key,
    required: true,
    label: key,
    align: 'left',
    field: (row) => (row[key] !== null && row[key] !== undefined && row[key] !== '' ? row[key] : 'N/A'),
    sortable: true,
  }))
})

const displayColumns = computed(() => {
  if (!props.resultData) {
    return []
  }

  if (Array.isArray(props.resultData.display_columns) && props.resultData.display_columns.length > 0) {
    return props.resultData.display_columns
  }

  const firstRecord = displayRecords.value[0]
  return firstRecord ? Object.keys(firstRecord) : []
})
</script>
