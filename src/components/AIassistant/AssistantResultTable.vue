<template>
  <div ref="shellRef" class="assistant-result-table-shell" :style="shellStyle">
    <q-table
      class="assistant-result-table"
      flat
      bordered
      dense
      :rows="tableRows"
      :columns="qColumns"
      row-key="__assistantRowKey"
      v-model:pagination="pagination"
      :rows-per-page-options="[5, 10, 20]"
      :table-style="{ tableLayout: 'fixed', width: '100%' }"
    >
      <template #header="slotProps">
        <q-tr :props="slotProps">
          <q-th
            v-for="(col, index) in slotProps.cols"
            :key="col.name"
            :props="slotProps"
            class="assistant-result-table__th"
            :style="getColumnStyle(String(col.name))"
          >
            <div class="assistant-result-table__header-cell">
              <span class="assistant-result-table__header-label">{{ col.label }}</span>
              <span
                v-if="index < slotProps.cols.length - 1"
                class="assistant-result-table__resize-handle"
                :class="{ 'assistant-result-table__resize-handle--active': resizingPair?.leftKey === String(col.name) }"
                @mousedown.prevent="startColumnResize($event, String(col.name), String(slotProps.cols[index + 1].name))"
              />
            </div>
          </q-th>
        </q-tr>
      </template>

      <template #body="slotProps">
        <q-tr :props="slotProps">
          <q-td
            v-for="col in slotProps.cols"
            :key="col.name"
            :props="slotProps"
            class="assistant-result-table__td"
            :style="getColumnStyle(String(col.name))"
          >
            <div class="assistant-result-table__cell">
              {{ formatCellValue(slotProps.row[String(col.name)]) }}
            </div>
          </q-td>
        </q-tr>
      </template>
    </q-table>
  </div>
</template>

<script setup lang="ts">
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { buildInitialColumnWidths, normalizeAssistantTableRows, resizeColumnPair } from './assistantResultTable.js'

const props = defineProps<{
  columns: string[]
  rows: Array<Record<string, unknown>>
  maxHeight?: string
}>()

const shellRef = ref<HTMLElement | null>(null)
const columnWidths = ref<Record<string, number>>({})
const resizingPair = ref<{
  leftKey: string
  rightKey: string
  startX: number
  tableWidth: number
} | null>(null)

const pagination = ref({ page: 1, rowsPerPage: 5, sortBy: '', descending: false })

const tableRows = computed(() => normalizeAssistantTableRows(props.rows))

const qColumns = computed(() =>
  (props.columns || [])
    .map((column) => String(column || '').trim())
    .filter(Boolean)
    .map((column) => ({
      name: column,
      label: column,
      field: column,
      align: 'left' as const,
      sortable: false,
    })),
)

const shellStyle = computed(() => ({
  maxHeight: props.maxHeight || '280px',
}))

watch(
  () => props.columns,
  (columns) => {
    columnWidths.value = buildInitialColumnWidths(columns, columnWidths.value)
  },
  { immediate: true, deep: true },
)

const getColumnStyle = (columnKey: string) => {
  const width = columnWidths.value[columnKey]
  if (!Number.isFinite(width)) {
    return undefined
  }

  return {
    width: `${width}%`,
    minWidth: `${width}%`,
    maxWidth: `${width}%`,
  }
}

const formatCellValue = (value: unknown) => {
  if (value == null) return ''
  if (typeof value === 'string') return value
  if (typeof value === 'number' || typeof value === 'boolean') return String(value)
  try {
    return JSON.stringify(value)
  } catch {
    return String(value)
  }
}

const stopColumnResize = () => {
  resizingPair.value = null
  window.removeEventListener('mousemove', handleColumnResize)
  window.removeEventListener('mouseup', stopColumnResize)
  document.body.classList.remove('assistant-table-resizing')
}

const handleColumnResize = (event: MouseEvent) => {
  if (!resizingPair.value) return
  const deltaPercent = ((event.clientX - resizingPair.value.startX) / Math.max(1, resizingPair.value.tableWidth)) * 100
  columnWidths.value = resizeColumnPair(
    columnWidths.value,
    resizingPair.value.leftKey,
    resizingPair.value.rightKey,
    deltaPercent,
  )
}

const startColumnResize = (event: MouseEvent, leftKey: string, rightKey: string) => {
  const tableWidth = shellRef.value?.getBoundingClientRect().width || 1
  resizingPair.value = {
    leftKey,
    rightKey,
    startX: event.clientX,
    tableWidth,
  }
  document.body.classList.add('assistant-table-resizing')
  window.addEventListener('mousemove', handleColumnResize)
  window.addEventListener('mouseup', stopColumnResize)
}

onBeforeUnmount(() => {
  stopColumnResize()
})
</script>

<style scoped>
:global(body.assistant-table-resizing) {
  cursor: col-resize;
}

.assistant-result-table-shell {
  overflow: hidden;
  max-width: 100%;
  border: 1px solid #e4e9e3;
  border-radius: 12px;
  background: #fff;
}

.assistant-result-table {
  width: 100%;
}

.assistant-result-table :deep(table) {
  width: 100%;
  table-layout: fixed;
}

.assistant-result-table :deep(.q-table__top),
.assistant-result-table :deep(.q-table__bottom) {
  border-color: #e4e9e3;
}

.assistant-result-table__th,
.assistant-result-table__td {
  overflow: hidden;
}

.assistant-result-table__header-cell {
  position: relative;
  display: flex;
  align-items: center;
  min-width: 0;
  gap: 6px;
}

.assistant-result-table__header-label {
  min-width: 0;
  overflow-wrap: anywhere;
  word-break: break-word;
}

.assistant-result-table__cell {
  display: block;
  width: 100%;
  min-width: 0;
  overflow: hidden;
  white-space: nowrap;
  text-overflow: ellipsis;
}

.assistant-result-table__resize-handle {
  position: absolute;
  top: -6px;
  right: -6px;
  width: 12px;
  height: calc(100% + 12px);
  cursor: col-resize;
  user-select: none;
}

.assistant-result-table__resize-handle::after {
  content: '';
  position: absolute;
  top: 18%;
  bottom: 18%;
  left: 50%;
  width: 1px;
  transform: translateX(-50%);
  background: rgba(17, 24, 39, 0.16);
}

.assistant-result-table__resize-handle:hover::after,
.assistant-result-table__resize-handle--active::after {
  width: 2px;
  background: rgba(20, 124, 130, 0.7);
}
</style>
