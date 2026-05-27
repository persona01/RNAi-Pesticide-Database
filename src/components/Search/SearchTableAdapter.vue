<template>
  <q-table
    class="search-table-adapter"
    flat
    bordered
    wrap-cells
    :rows="rows"
    :columns="qColumns"
    row-key="key"
    :loading="loading"
    v-model:pagination="qPagination"
    :rows-per-page-options="[10, 20, 50]"
  >
    <template #bottom="slotProps">
      <div class="row items-center no-wrap full-width search-table-bottom">
        <div class="search-table-bottom__left row items-center no-wrap">
          <slot name="bottom-left" :pagination="slotProps.pagination" />
        </div>
        <q-space />
        <div class="search-table-bottom__right row items-center no-wrap">
          <div class="q-table__control">
            <span class="q-table__bottom-item">Records per page:</span>
            <q-select
              dense
              borderless
              emit-value
              map-options
              options-dense
              :model-value="slotProps.pagination.rowsPerPage"
              :options="rowsPerPageOptionObjects"
              @update:model-value="updateRowsPerPage"
            />
          </div>
          <span class="q-table__bottom-item">
            {{ getPaginationLabel(slotProps.pagination.page, slotProps.pagination.rowsPerPage, slotProps.pagination.rowsNumber || 0) }}
          </span>
          <q-btn
            flat
            round
            dense
            icon="chevron_left"
            :disable="slotProps.isFirstPage"
            @click="goToPage(slotProps.pagination.page - 1)"
          />
          <q-btn
            flat
            round
            dense
            icon="chevron_right"
            :disable="slotProps.isLastPage"
            @click="goToPage(slotProps.pagination.page + 1)"
          />
        </div>
      </div>
    </template>

    <template #header="slotProps">
      <q-tr :props="slotProps">
        <q-th
          v-for="col in slotProps.cols"
          :key="col.name"
          :props="slotProps"
          class="search-table-th"
          :style="getColumnStyle(String(col.name))"
        >
          <div class="header-cell row items-center no-wrap">
            <span class="ellipsis header-label">{{ col.label }}</span>
            <q-btn
              v-if="isSortable(String(col.name))"
              flat
              dense
              round
              size="sm"
              class="header-tool-btn"
              :icon="getSortIcon(String(col.name))"
              @click.stop="cycleSort(String(col.name))"
            />
            <q-btn
              v-if="hasFilterOptions(String(col.name))"
              flat
              dense
              round
              size="sm"
              class="header-tool-btn"
              icon="filter_list"
              @click.stop
            >
              <q-badge
                v-if="getSelectedFilterValues(String(col.name)).length"
                floating
                color="primary"
                rounded
              >
                {{ getSelectedFilterValues(String(col.name)).length }}
              </q-badge>
              <q-menu anchor="bottom right" self="top right">
                <div class="filter-menu">
                  <div class="filter-title">{{ col.label }}</div>
                  <q-list dense>
                    <q-item
                      v-for="option in getFilterOptions(String(col.name))"
                      :key="option.value"
                      clickable
                      @click="toggleFilterValue(String(col.name), option.value)"
                    >
                      <q-item-section avatar>
                        <q-checkbox
                          :model-value="getSelectedFilterValues(String(col.name)).includes(option.value)"
                          @update:model-value="toggleFilterValue(String(col.name), option.value)"
                        />
                      </q-item-section>
                      <q-item-section>{{ option.text }}</q-item-section>
                    </q-item>
                  </q-list>
                  <div class="filter-actions row justify-between">
                    <q-btn
                      flat
                      dense
                      color="grey-7"
                      label="Clear"
                      @click="clearFilter(String(col.name))"
                    />
                    <q-btn
                      flat
                      dense
                      color="primary"
                      label="Close"
                      v-close-popup
                    />
                  </div>
                </div>
              </q-menu>
            </q-btn>
          </div>
          <div
            v-if="isResizable(String(col.name))"
            class="column-resize-handle"
            :class="{ 'column-resize-handle--active': resizingColumnKey === String(col.name) }"
            @mousedown.prevent="startColumnResize($event, String(col.name))"
          />
        </q-th>
      </q-tr>
    </template>

    <template #body="slotProps">
      <q-tr :props="slotProps">
        <q-td
          v-for="col in slotProps.cols"
          :key="col.name"
          :props="slotProps"
          class="search-table-td"
          :style="getColumnStyle(String(col.name))"
        >
          <div
            class="cell-content"
            :class="{ 'cell-content--ellipsis': shouldEllipsis(String(col.name)) }"
          >
            <slot
              name="body-cell"
              :column="getOriginalColumn(String(col.name))"
              :record="slotProps.row"
              :value="getCellValue(slotProps.row, String(col.name))"
            >
              {{ getCellValue(slotProps.row, String(col.name)) }}
            </slot>
          </div>
        </q-td>
      </q-tr>
    </template>
  </q-table>
</template>

<script lang="ts">
import { computed, defineComponent, onBeforeUnmount, PropType, ref, watch } from 'vue'
import type { QTableColumn } from 'quasar'
import type {
  SearchColumn,
  SearchPagination,
  SearchSorter,
} from './searchTableTypes'

type RowRecord = Record<string, unknown> & {
  key?: string | number
}

type FilterMap = Record<string, unknown>

export default defineComponent({
  name: 'SearchTableAdapter',
  props: {
    columns: {
      type: Array as PropType<SearchColumn[]>,
      required: true,
    },
    rows: {
      type: Array as PropType<RowRecord[]>,
      required: true,
    },
    pagination: {
      type: Object as PropType<SearchPagination>,
      required: true,
    },
    loading: {
      type: Boolean,
      default: false,
    },
    filters: {
      type: Object as PropType<FilterMap>,
      default: () => ({}),
    },
    sortBy: {
      type: String,
      default: '',
    },
    sortOrder: {
      type: String as PropType<SearchSorter['order'] | ''>,
      default: '',
    },
  },
  emits: ['change'],
  setup(props, { emit }) {
    const rowsPerPageOptions = [10, 20, 50]
    const resizedWidths = ref<Record<string, number>>({})
    const resizingColumnKey = ref('')
    const resizeState = ref<{
      columnKey: string
      startX: number
      startWidth: number
    } | null>(null)

    const originalColumnsByKey = computed(() =>
      new Map(props.columns.map((column) => [column.key, column])),
    )

    const rowsPerPageOptionObjects = rowsPerPageOptions.map((value) => ({
      label: String(value),
      value,
    }))

    const qColumns = computed<QTableColumn[]>(() =>
      props.columns.map((column) => ({
        name: column.key,
        label: column.title,
        field: (row: RowRecord) => row[column.dataIndex || column.key],
        align: (column.align as 'left' | 'center' | 'right') || 'left',
        sortable: false,
      })),
    )

    watch(
      () => props.columns,
      (columns) => {
        const nextWidths: Record<string, number> = {}
        for (const column of columns) {
          if (resizedWidths.value[column.key] != null) {
            nextWidths[column.key] = resizedWidths.value[column.key]
          }
        }
        resizedWidths.value = nextWidths
      },
      { immediate: true, deep: true },
    )

    const getOriginalColumn = (columnKey: string) =>
      originalColumnsByKey.value.get(columnKey) || {
        key: columnKey,
        title: columnKey,
      }

    const getCellValue = (row: RowRecord, columnKey: string) =>
      row[getOriginalColumn(columnKey).dataIndex || columnKey]

    const getColumnWidthValue = (columnKey: string) =>
      resizedWidths.value[columnKey] ?? getOriginalColumn(columnKey).width

    const getColumnStyle = (columnKey: string) => {
      const width = getColumnWidthValue(columnKey)
      if (!width) {
        return undefined
      }

      return {
        width: `${width}px`,
        minWidth: `${width}px`,
        maxWidth: `${width}px`,
      }
    }

    const shouldEllipsis = (columnKey: string) =>
      getOriginalColumn(columnKey).ellipsis !== false

    const isResizable = (columnKey: string) =>
      getOriginalColumn(columnKey).resizable !== false && columnKey !== 'action'

    const getSelectedFilterValues = (columnKey: string) => {
      const values = props.filters?.[columnKey]
      return Array.isArray(values) ? values.map(String) : []
    }

    const getFilterOptions = (columnKey: string) =>
      getOriginalColumn(columnKey).filter?.list || []

    const hasFilterOptions = (columnKey: string) =>
      getFilterOptions(columnKey).length > 0

    const isSortable = (columnKey: string) => columnKey !== 'action'

    const emitChange = (
      nextPagination: Partial<SearchPagination> = {},
      nextFilters: FilterMap = props.filters,
      nextSorter: SearchSorter = {
        columnKey: props.sortBy,
        order: (props.sortOrder as SearchSorter['order']) || '',
      },
    ) => {
      emit(
        'change',
        {
          page: nextPagination.page ?? props.pagination.page,
          rowsPerPage: nextPagination.rowsPerPage ?? props.pagination.rowsPerPage,
          rowsNumber: nextPagination.rowsNumber ?? props.pagination.rowsNumber,
        },
        nextFilters,
        nextSorter,
      )
    }

    const qPagination = computed({
      get: () => props.pagination,
      set: (nextPagination: SearchPagination) => {
        emitChange({
          page: nextPagination.page,
          rowsPerPage: nextPagination.rowsPerPage,
          rowsNumber: nextPagination.rowsNumber,
        })
      },
    })

    const goToPage = (page: number) => {
      const maxPage = props.pagination.rowsPerPage > 0
        ? Math.max(1, Math.ceil(props.pagination.rowsNumber / props.pagination.rowsPerPage))
        : 1
      const nextPage = Math.min(Math.max(1, page), maxPage)

      if (nextPage === props.pagination.page) {
        return
      }

      emitChange({
        page: nextPage,
        rowsPerPage: props.pagination.rowsPerPage,
        rowsNumber: props.pagination.rowsNumber,
      })
    }

    const updateRowsPerPage = (rowsPerPage: number | string | null) => {
      const nextRowsPerPage = Number(rowsPerPage)
      if (Number.isNaN(nextRowsPerPage) || nextRowsPerPage <= 0) {
        return
      }

      emitChange(
        {
          page: 1,
          rowsPerPage: nextRowsPerPage,
          rowsNumber: props.pagination.rowsNumber,
        },
        props.filters,
        {
          columnKey: props.sortBy,
          order: (props.sortOrder as SearchSorter['order']) || '',
        },
      )
    }

    const getPaginationLabel = (page: number, rowsPerPage: number, total: number) => {
      if (total === 0) {
        return '0-0 of 0'
      }

      const start = (page - 1) * rowsPerPage + 1
      const end = Math.min(page * rowsPerPage, total)
      return `${start}-${end} of ${total}`
    }

    const stopColumnResize = () => {
      resizingColumnKey.value = ''
      resizeState.value = null
      window.removeEventListener('mousemove', handleColumnResize)
      window.removeEventListener('mouseup', stopColumnResize)
      document.body.classList.remove('table-column-resizing')
    }

    const handleColumnResize = (event: MouseEvent) => {
      if (!resizeState.value) {
        return
      }

      const delta = event.clientX - resizeState.value.startX
      resizedWidths.value = {
        ...resizedWidths.value,
        [resizeState.value.columnKey]: Math.max(80, resizeState.value.startWidth + delta),
      }
    }

    const startColumnResize = (event: MouseEvent, columnKey: string) => {
      const startWidth = getColumnWidthValue(columnKey) || 120
      resizingColumnKey.value = columnKey
      resizeState.value = {
        columnKey,
        startX: event.clientX,
        startWidth,
      }
      document.body.classList.add('table-column-resizing')
      window.addEventListener('mousemove', handleColumnResize)
      window.addEventListener('mouseup', stopColumnResize)
    }

    onBeforeUnmount(() => {
      stopColumnResize()
    })

    const getSortIcon = (columnKey: string) => {
      if (props.sortBy !== columnKey || !props.sortOrder) {
        return 'unfold_more'
      }

      return props.sortOrder === 'descend' ? 'south' : 'north'
    }

    const cycleSort = (columnKey: string) => {
      let order: SearchSorter['order'] = 'ascend'

      if (props.sortBy === columnKey) {
        if (props.sortOrder === 'ascend') {
          order = 'descend'
        } else if (props.sortOrder === 'descend') {
          order = ''
        }
      }

      emitChange(
        { page: props.pagination.page, rowsPerPage: props.pagination.rowsPerPage },
        props.filters,
        {
          columnKey: order ? columnKey : '',
          order,
        },
      )
    }

    const toggleFilterValue = (columnKey: string, optionValue: string) => {
      const currentValues = getSelectedFilterValues(columnKey)
      const nextValues = currentValues.includes(optionValue)
        ? currentValues.filter((value) => value !== optionValue)
        : [...currentValues, optionValue]

      emitChange(
        { page: 1, rowsPerPage: props.pagination.rowsPerPage },
        {
          ...props.filters,
          [columnKey]: nextValues,
        },
      )
    }

    const clearFilter = (columnKey: string) => {
      const nextFilters = { ...props.filters }
      delete nextFilters[columnKey]
      emitChange({ page: 1, rowsPerPage: props.pagination.rowsPerPage }, nextFilters)
    }

    return {
      qColumns,
      qPagination,
      getOriginalColumn,
      getCellValue,
      getColumnStyle,
      shouldEllipsis,
      isResizable,
      resizingColumnKey,
      startColumnResize,
      getSelectedFilterValues,
      getFilterOptions,
      hasFilterOptions,
      isSortable,
      goToPage,
      updateRowsPerPage,
      getPaginationLabel,
      getSortIcon,
      cycleSort,
      toggleFilterValue,
      clearFilter,
      rowsPerPageOptionObjects,
    }
  },
})
</script>

<style scoped>
:global(body.table-column-resizing) {
  cursor: col-resize;
}

.search-table-adapter {
  height: 100%;
}

.search-table-adapter :deep(table) {
  table-layout: fixed;
}

.search-table-adapter :deep(.q-table__bottom) {
  border-top: 0;
}

.search-table-bottom {
  min-height: 56px;
}

.search-table-bottom__left,
.search-table-bottom__right {
  min-width: 0;
}

.header-cell {
  gap: 4px;
  position: relative;
  min-width: 0;
}

.header-label {
  flex: 1;
}

.search-table-th,
.search-table-td {
  overflow: hidden;
}

.search-table-th {
  position: relative;
}

.cell-content {
  display: block;
  width: 100%;
  min-width: 0;
}

.cell-content--ellipsis {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.column-resize-handle {
  position: absolute;
  top: 0;
  right: -4px;
  width: 8px;
  height: 100%;
  cursor: col-resize;
  user-select: none;
  z-index: 2;
  transition: background-color 0.2s ease;
}

.column-resize-handle::after {
  content: '';
  position: absolute;
  top: 20%;
  bottom: 20%;
  left: 50%;
  width: 1px;
  transform: translateX(-50%);
  background: rgba(0, 0, 0, 0.12);
  transition: background-color 0.2s ease, width 0.2s ease;
}

.column-resize-handle:hover {
  background: rgba(25, 118, 210, 0.08);
}

.column-resize-handle:hover::after,
.column-resize-handle--active::after {
  width: 2px;
  background: rgba(25, 118, 210, 0.55);
}

.header-tool-btn {
  flex: 0 0 auto;
}

.filter-menu {
  min-width: 260px;
  max-width: 320px;
  padding: 8px 0;
}

.filter-title {
  padding: 8px 16px;
  font-weight: 600;
}

.filter-actions {
  padding: 8px 12px 0;
}
</style>
