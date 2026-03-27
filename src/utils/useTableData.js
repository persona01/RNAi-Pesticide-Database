import { ref, computed, watch } from 'vue'
import { fetchTableData, fuzzySearch } from '../api/api.js'

/**
 * 通用表格数据 composable - API 版本
 * 从后端 API 获取数据，支持搜索和模糊搜索 (RapidFuzz)
 *
 * @param {string} tableName - 表名 (如 'sigs', 'higs', 'migs', 'vigs', 'others')
 */
export function useTableData(tableName) {
  const allData = ref([])
  const searchText = ref('')
  const searchColumn = ref('')
  const isLoading = ref(false)
  const error = ref(null)
  const fuzzyMatchedIds = ref(null) // null = 不使用模糊过滤; Set = 使用模糊过滤

  // 防抖定时器
  let fuzzyTimer = null

  const loadData = async () => {
    isLoading.value = true
    error.value = null
    try {
      // 从 API 获取全部数据 (per_page=0 表示不分页)
      const result = await fetchTableData(tableName, {
        page: 1,
        perPage: 0,
        q: '',
        column: '',
      })

      // 添加唯一 key (使用 row_id) 保持与旧版兼容
      allData.value = result.data.map((item) => ({
        key: String(item.row_id),
        ...item,
      }))
    } catch (err) {
      error.value = err
      console.error(`[useTableData] Error loading ${tableName}:`, err)
    } finally {
      isLoading.value = false
    }
  }

  // 当 searchText 变化时，先尝试本地 includes 过滤
  // 如果本地过滤结果为 0，则调用后端 fuzzy-search 获取 matched_ids
  watch(searchText, (val) => {
    if (fuzzyTimer) clearTimeout(fuzzyTimer)

    if (!val) {
      fuzzyMatchedIds.value = null
      return
    }

    // 先检查本地 includes 是否有结果
    const needle = val.toLowerCase()
    const localResults = allData.value.filter((item) => {
      if (searchColumn.value && item[searchColumn.value] != null) {
        return item[searchColumn.value].toString().toLowerCase().includes(needle)
      }
      return Object.keys(item).some(
        (key) =>
          item[key] != null &&
          item[key].toString().toLowerCase().includes(needle),
      )
    })

    if (localResults.length > 0) {
      // 本地有结果，不需要 fuzzy
      fuzzyMatchedIds.value = null
      return
    }

    // 本地无结果，启用 fuzzy 搜索 (防抖 400ms)
    fuzzyTimer = setTimeout(async () => {
      try {
        const result = await fuzzySearch(val, {
          table: tableName,
          column: searchColumn.value || '',
          threshold: 60,
        })
        if (result.matched_ids && result.matched_ids[tableName]) {
          fuzzyMatchedIds.value = new Set(
            result.matched_ids[tableName].map(String)
          )
        } else {
          fuzzyMatchedIds.value = new Set() // 空结果
        }
      } catch (err) {
        console.error('[useTableData] Fuzzy search error:', err)
        fuzzyMatchedIds.value = null
      }
    }, 400)
  })

  const filteredDataSource = computed(() => {
    if (!searchText.value) return allData.value

    const needle = searchText.value.toLowerCase()

    // 先尝试本地 includes 过滤
    const localResults = allData.value.filter((item) => {
      if (searchColumn.value && item[searchColumn.value] != null) {
        return item[searchColumn.value]
          .toString()
          .toLowerCase()
          .includes(needle)
      }
      return Object.keys(item).some(
        (key) =>
          item[key] != null &&
          item[key].toString().toLowerCase().includes(needle),
      )
    })

    // 如果本地有结果，直接返回
    if (localResults.length > 0) {
      return localResults
    }

    // 如果有 fuzzy matched IDs，使用它们过滤
    if (fuzzyMatchedIds.value && fuzzyMatchedIds.value.size > 0) {
      return allData.value.filter((item) =>
        fuzzyMatchedIds.value.has(String(item.row_id))
      )
    }

    // 什么都没有
    return []
  })

  return {
    searchText,
    searchColumn,
    filteredDataSource,
    loadData,
    isLoading,
    error,
  }
}