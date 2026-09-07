import { ref, shallowRef, computed, unref } from 'vue'
import { fetchTableData, fetchHeatmapLight } from '../api/api.js'


export function useTableData(tableName, requestedFieldsSource = null, lockedSearchColumnsSource = null) {
  const tableData = shallowRef([])
  const heatmapData = shallowRef({})

  const searchText = ref('')
  const searchColumn = ref('')
  const activeFilters = ref({})

  const sortBy = ref('ID')
  const sortOrder = ref('ascend')

  const pagination = ref({
    page: 1,
    rowsPerPage: 20,
    rowsNumber: 0
  })
  const lastPerPage = ref(null)

  const isLoading = ref(false)
  const isChartLoading = ref(false)
  const error = ref(null)

  const normalizeFilters = (filters) => {
    const normalized = {}
    Object.entries(filters || {}).forEach(([key, value]) => {
      if (Array.isArray(value)) {
        const cleaned = value
          .filter(item => item !== null && item !== undefined && item !== '')
          .map(item => String(item))
        if (cleaned.length) {
          normalized[key] = cleaned
        }
      }
    })
    return normalized
  }

  const getRequestedFields = () => {
    const rawFields = unref(requestedFieldsSource)
    if (!Array.isArray(rawFields)) {
      return []
    }
    return [...new Set(rawFields.map(field => String(field).trim()).filter(Boolean))]
  }

  const toApiSortOrder = (value) => {
    if (value === 'ascend') return 'asc'
    if (value === 'descend') return 'desc'
    return ''
  }

  const loadTableData = async () => {
    isLoading.value = true
    error.value = null
    try {
      const q = searchText.value
      const col = searchColumn.value === '__ALL__' ? '' : searchColumn.value
      const lsc = unref(lockedSearchColumnsSource)
      const searchCols = Array.isArray(lsc) ? lsc : []

      const result = await fetchTableData(tableName, {
        page: pagination.value.page,
        perPage: pagination.value.rowsPerPage,
        q: q,
        column: col,
        searchColumns: searchCols,
        sortBy: sortBy.value,
        sortOrder: toApiSortOrder(sortOrder.value),
        filters: normalizeFilters(activeFilters.value),
        fields: getRequestedFields(),
      })

      tableData.value = result.data.map((item) => ({
        key: String(item.row_id),
        ...item,
      }))

      pagination.value.rowsNumber = result.total || 0
      pagination.value.page = result.page || 1
      pagination.value.rowsPerPage = result.per_page ?? pagination.value.rowsPerPage
      lastPerPage.value = result.per_page ?? pagination.value.rowsPerPage
    } catch (err) {
      error.value = err
      console.error(`[useTableData] Error loading ${tableName}:`, err)
    } finally {
      isLoading.value = false
    }
  }

  const loadHeatmapData = async () => {
    isChartLoading.value = true
    try {
      const q = searchText.value
      const col = searchColumn.value === '__ALL__' ? '' : searchColumn.value
      const lsc = unref(lockedSearchColumnsSource)
      const searchCols = Array.isArray(lsc) ? lsc : []

      const result = await fetchHeatmapLight(tableName, {
        q: q,
        column: col,
        searchColumns: searchCols,
        filters: normalizeFilters(activeFilters.value),
      })
      heatmapData.value = result || {}
    } catch (err) {
      console.error(`[useTableData] Error loading heatmap ${tableName}:`, err)
    } finally {
      isChartLoading.value = false
    }
  }

  const loadData = async () => {
    await Promise.all([loadTableData(), loadHeatmapData()])
  }

  const filteredDataSource = computed(() => tableData.value)

  return {
    searchText,
    searchColumn,
    activeFilters,
    pagination,
    lastPerPage,
    sortBy,
    sortOrder,
    filteredDataSource, // Only the current page data is exposed
    heatmapData, // Data set used for charts
    loadData,
    loadTableData,
    loadHeatmapData,
    isLoading,
    isChartLoading,
    error,
    normalizeFilters,
  }
}
