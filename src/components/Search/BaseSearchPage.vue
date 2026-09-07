<template>
  <div class="site--main">
    
    <div class="search-page-container">
      <div>
        <q-card class="card q-mb-md">
          <!-- Title -->
          <q-card-section>
            <div class="custom-title-container">
              <div class="custom-title-pill">
                {{ pageTitle }}
              </div>
              <div class="custom-title-line"></div>
            </div>
          </q-card-section>

          
          <q-card-section class="q-px-none">
            <div class="top-controls">
              <div class="search-section-wrapper" ref="searchWrapperRef">
                  <div class="row items-center search-container">
                     <input
                       type="text"
                       :value="searchText"
                       @input="handleInput"
                       :placeholder="searchPlaceholder"
                       class="custom-square-input"
                       @keyup.enter="handleEnter"
                     />
                  </div>
                  <!-- History -->
                  <div class="history-container-compact row q-gutter-xs" style="margin-top: 15px;">
                       <div
                         v-for="(item, index) in searchHistory"
                         :key="index"
                         class="custom-history-chip"
                         :style="{
                            backgroundColor: getHistoryColor(index),
                         }"
                         @click="saveSearch(item)"
                       >
                         <span class="history-text">{{ item }}</span>
                         <div class="delete-overlay" @click.stop="removeSearchHistory(index)">
                           <q-icon name="close" size="14px" />
                         </div>
                       </div>
                  </div>
              </div>

              <!-- Column Selector -->
              <div class="column-controls">
                <el-select
                  v-model="internalSelectedColumns"
                  multiple
                  placeholder="Select columns"
                  collapse-tags
                  class="column-select"
                  :style="{ width: dynamicSelectorWidth + 'px', transition: 'width 0.3s' }"
                  @change="handleColumnChange"
                >
                  <el-option :key="'__ALL__'" :label="'All Columns'" :value="'__ALL__'" />
                  <el-option
                    v-for="column in nonEmptyColumns"
                    :key="column.key"
                    :label="column.title"
                    :value="column.key"
                  >
                    <div class="row items-center justify-between full-width">
                      <span>{{ column.title }}</span>
                      <q-btn
                        flat
                        dense
                        round
                        size="sm"
                        :icon="lockedSearchColumns.includes(column.key) ? 'lock' : 'lock_open'"
                        :color="lockedSearchColumns.includes(column.key) ? 'primary' : 'grey-5'"
                        @click.stop="toggleLock(column.key)"
                      >
                       <q-tooltip>
                         {{ lockedSearchColumns.includes(column.key) ? 'Unlock Search' : 'Lock Search to this Column' }}
                       </q-tooltip>
                      </q-btn>
                    </div>
                  </el-option>
                </el-select>
              </div>
            </div>

            <div v-if="aiContextVisible && aiContextChips.length" class="ai-context-panel">
              <div class="ai-context-header">
                <div>
                  <div class="ai-context-eyebrow">AI context</div>
                  <div class="ai-context-title">Searchable focus from the assistant answer</div>
                </div>
                <q-btn
                  flat
                  dense
                  round
                  icon="close"
                  color="grey-7"
                  @click="closeAiContext"
                />
              </div>
              <div class="ai-context-chip-wrap" :class="{ collapsed: aiContextCollapsed }">
                <button
                  v-for="chip in aiContextChips"
                  :key="`${chip.column || ''}-${chip.value}`"
                  class="ai-context-chip"
                  :class="{ 'ai-context-chip--active': isChipActive(chip) }"
                  type="button"
                  @click="applyAiContextChip(chip)"
                >
                  {{ chip.label || chip.value }}
                </button>
              </div>
              <button
                v-if="aiContextChips.length > 4"
                type="button"
                class="ai-context-toggle"
                @click="aiContextCollapsed = !aiContextCollapsed"
              >
                {{ aiContextCollapsed ? `+${aiContextChips.length - 4} more` : 'Show less' }}
              </button>
            </div>
          </q-card-section>
          
          <q-card-section class="q-pa-none">
                <div class="custom-tag-styles table-drawer-wrapper">
                <div class="table-container-inner">
                  <SearchTableAdapter
                    class="fixedTable"
                    :columns="displayedColumns"
                    :rows="transformedData"
                    :loading="loading"
                    :pagination="pagination"
                    :filters="activeFilters"
                    :sort-by="sortBy"
                    :sort-order="sortOrder"
                    @change="onTableChange"
                  >
                    <template #bottom-left>
                      <q-btn
                        v-if="downloadsEnabled"
                        flat
                        round
                        color="black"
                        icon="download"
                        class="table-bottom-download-btn"
                        @mouseover="exportMenuOpen = true"
                        @mouseleave="handleExportMouseLeave"
                      >
                         <q-menu
                          v-model="exportMenuOpen"
                          auto-close
                          transition-show="jump-down"
                          @mouseenter="handleMenuMouseEnter"
                          @mouseleave="handleMenuMouseLeave"
                          anchor="bottom middle"
                          self="top middle"
                        >
                          <q-list style="min-width: 100px">
                            <q-item clickable @click="handleExportData('xlsx')">
                              <q-item-section>XLSX</q-item-section>
                            </q-item>
                            <q-item clickable @click="handleExportData('csv')">
                              <q-item-section>CSV</q-item-section>
                            </q-item>
                          </q-list>
                        </q-menu>
                      </q-btn>
                    </template>
                    <template #body-cell="{ column, record }">
                        <template v-if="column.key === 'action'">
                          <q-btn
                            flat
                            dense
                            class="detail-btn"
                            @click.stop="openDetail(record)"
                          >
                            Detail
                          </q-btn>
                        </template>
                        <template v-else-if="column.filter && column.filter.list">
                            <q-chip
                            v-for="(tag, index) in getCellTags(record[column.dataIndex || column.key])"
                            :key="index"
                            dense
                            outline
                            :style="{ 
                              color: getTagColor(column.key, tag, columnColorMap),
                              borderColor: getTagColor(column.key, tag, columnColorMap),
                              marginRight: '4px',
                              maxWidth: '100%'
                            }"
                          >
                            <span class="ellipsis" style="display: block; width: 100%">
                              {{ tag }}
                            </span>
                            <q-tooltip 
                              anchor="bottom middle"
                              self="top left"
                              class="bg-white text-black shadow-4"
                              style="border: 1px solid #eee"
                            >
                              <span style="font-size: 13px">
                                {{ tag }}
                              </span>
                            </q-tooltip>
                          </q-chip>
                        </template>
                        <template v-else-if="column.key === 'Target Pest'">
                          <span style="font-style: italic">
                            {{ record[column.dataIndex || column.key] }}
                          </span>
                        </template>
                        <template v-else-if="column.key === 'PMID'">
                          <a 
                            :href="`https://pubmed.ncbi.nlm.nih.gov/${record[column.dataIndex || column.key]}/`" 
                            target="_blank" 
                            class="pmid-link"
                            @click.stop
                          >
                            {{ record[column.dataIndex || column.key] }}
                          </a>
                        </template>
                        <template v-else-if="column.key === 'Reference'">
                          <a
                            v-if="record.DOI"
                            :href="record.DOI.trim().startsWith('http') ? record.DOI.trim() : 'https://doi.org/' + record.DOI.trim()"
                            target="_blank"
                            rel="noopener noreferrer"
                            class="pmid-link"
                            @click.stop
                          >
                            {{ record[column.dataIndex || column.key] }}
                          </a>
                          <template v-else>
                            {{ record[column.dataIndex || column.key] }}
                          </template>
                        </template>
                        <template v-else>
                          {{ record[column.dataIndex || column.key] }}
                        </template>
                    </template>
                  </SearchTableAdapter>
               </div>
               
              <vue-easy-lightbox
                :key="lightboxKey"
                :visible="visible"
                :imgs="lightboxImgs"
                :index="0"
                @hide="hideLightbox"
              />

              <q-dialog v-model="debugReportOpen">
                <q-card class="debug-report-card">
                  <q-card-section class="row items-center q-pb-none">
                    <div class="text-h6">Debug Report</div>
                    <q-space />
                    <q-btn icon="close" flat round dense v-close-popup />
                  </q-card-section>
                  <q-card-section>
                    <pre class="debug-report-pre">{{ debugReportText }}</pre>
                  </q-card-section>
                </q-card>
              </q-dialog>
            </div>
          </q-card-section>
        </q-card>

        
        <div ref="chartTriggerRef" class="chart-trigger-sentinel"></div>

        <q-card class="card heatmap-card">
          <q-card-section>
            <div class="custom-title-container">
              <div class="custom-title-pill">
                RNA Type vs Pest Order
              </div>
              <div class="custom-title-line"></div>
            </div>
          </q-card-section>
          <q-card-section class="heatmap-container">
            <AsyncHeatmap v-if="showCharts" :data-source="heatmapData" />
            <div v-else class="chart-placeholder">
              Scroll to load chart data
            </div>
          </q-card-section>
        </q-card>

        <!-- GC Content and RNA Length vs Knockdown Efficiency Heatmap -->
        <q-card class="card heatmap-card q-mt-md">
          <q-card-section>
            <div class="custom-title-container">
              <div class="custom-title-pill">
                GC Content and RNA Length vs Knockdown Efficiency
              </div>
              <div class="custom-title-line"></div>
            </div>
          </q-card-section>
          <q-card-section class="heatmap-container" style="height: 500px; min-height: 500px;">
            <AsyncHeatmapGCLen v-if="showCharts" :data-source="heatmapData" />
            <div v-else class="chart-placeholder">
              Scroll to load chart data
            </div>
          </q-card-section>
        </q-card>
      </div>
    </div>
  </div>
</template>

<script lang="ts">
import { defineAsyncComponent, defineComponent, ref, watch, onMounted, onBeforeUnmount, computed, nextTick } from 'vue'
import { ElSelect, ElOption } from 'element-plus'
import 'element-plus/es/components/select/style/css'
import 'element-plus/es/components/option/style/css'
import '../../boot/search.css'
import { useTableData } from '../../utils/useTableData.js'
import { measureAsync } from 'src/utils/perfTracker.js'
import VueEasyLightbox from 'vue-easy-lightbox'
import { useRouter, useRoute } from 'vue-router'
import { clearCache } from '../../utils/cacheManager.js'
import { downloadsEnabled, fetchTableSchema, fetchTableFacets } from '../../api/api.js'
import { loadStaticFacetLists } from './staticFacetOptions'
import { normalizeSearchText } from './searchText'
import SearchTableAdapter from './SearchTableAdapter.vue'

// Composables
import { useSearchHistory } from './useSearchHistory'
import { useColumnManager } from './useColumnManager'
import { useTableResize } from './useTableResize'
import type { FilterOption, SearchColumn } from './searchTableTypes'

const AsyncHeatmap = defineAsyncComponent(() => import('../../components/charts/heatmap_type.vue'))
const AsyncHeatmapGCLen = defineAsyncComponent(() => import('../../components/charts/HeatmapGCLen.vue'))


type DataType = Record<string, unknown> & {
  key?: string
  row_id?: string | number
}

type AiContextChip = {
  label?: string
  value: string
  column?: string | null
  operator?: string
  source?: string
}

export default defineComponent({
  name: 'BaseSearchPage',
  components: { ElSelect, ElOption, SearchTableAdapter, VueEasyLightbox, AsyncHeatmap, AsyncHeatmapGCLen },
  props: {
    pageTitle: { type: String, required: true },
    tableName: { type: String, required: true },
    detailRouteName: { type: String, required: true },
    exportFileName: { type: String, default: 'data.csv' },
    showDebugBall: { type: Boolean, default: true },
  },
  setup(props) {
    const visible = ref(false)
    const chartTriggerRef = ref<HTMLElement | null>(null)
    const showCharts = ref(false)
    const lightboxImgs = ref<string[]>([])
    const lightboxKey = ref(0)
    const debugReportOpen = ref(false)
    const hasCompletedInitialLoad = ref(false)
    const projectedTableFields = ref<string[]>([])
    const router = useRouter()
    const route = useRoute()
    const aiContextVisible = ref(false)
    const aiContextCollapsed = ref(true)
    const aiContextChips = ref<AiContextChip[]>([])
    const cloneFilterList = (list: FilterOption[] | unknown) => Array.isArray(list)
      ? list.map(item => ({ ...item }))
      : list
    const cloneColumn = (col: SearchColumn): SearchColumn => ({
      ...col,
      filter: col?.filter
        ? {
            ...col.filter,
            list: cloneFilterList(col.filter.list),
          }
        : col.filter,
    })
    const cloneColumns = (columns: SearchColumn[] | undefined) => (columns || []).map(cloneColumn)

    const buildFallbackSearchColumns = (schemaColumns: string[]) => schemaColumns.map((key) => ({
      key,
      title: key,
      dataIndex: key,
      width: key === 'Reference' ? 250 : (key.length > 24 ? 150 : 120),
      ellipsis: key !== 'RNA Length',
      resizable: true,
    }))

    const effectiveColumns = ref<SearchColumn[]>([])
    const effectiveDefaultSelectedColumns = ref<string[]>([])

    const syncColumnsFromSchema = async () => {
      try {
        const schema = await measureAsync('schema sync', () => fetchTableSchema(props.tableName), {
          metric: 'dataRequest',
          route: props.tableName,
          scope: 'search-init',
          label: 'schema sync',
          detail: 'table schema loaded',
        })
        const schemaColumns = Array.isArray(schema?.columns) ? schema.columns : []
        const searchColumns = Array.isArray(schema?.search_columns) && schema.search_columns.length
          ? schema.search_columns
          : buildFallbackSearchColumns(schemaColumns)
        const defaultSelectedColumns = Array.isArray(schema?.default_selected_columns) && schema.default_selected_columns.length
          ? schema.default_selected_columns
          : searchColumns.map((col: SearchColumn) => col.key)

        effectiveColumns.value = cloneColumns(searchColumns as SearchColumn[])
        effectiveDefaultSelectedColumns.value = defaultSelectedColumns.filter((key: string) =>
          searchColumns.some((col: SearchColumn) => col.key === key)
        )
      } catch (error) {
        console.warn(`[BaseSearchPage] Failed to load schema for ${props.tableName}:`, error)
        effectiveColumns.value = []
        effectiveDefaultSelectedColumns.value = []
      }
    }

    const syncFacetListsFromBackend = async () => {
      const staticFacetMap = await loadStaticFacetLists(props.tableName)
      const staticFacetColumns = new Set(Object.keys(staticFacetMap))

      const facetColumns = effectiveColumns.value
        .filter((col) => col?.filter && ['single', 'multiple'].includes(col.filter.type || 'multiple'))
        .map(col => col.key)

      const dynamicFacetColumns = facetColumns.filter((key) => !staticFacetColumns.has(key))
      let facetMap = {}

      if (dynamicFacetColumns.length) {
        try {
          const response = await measureAsync('facet sync', () => fetchTableFacets(props.tableName, dynamicFacetColumns), {
            metric: 'dataRequest',
            route: props.tableName,
            scope: 'search-init',
            label: 'facet sync',
            detail: 'facet metadata loaded',
          })
          facetMap = response?.data || {}
        } catch (error) {
          console.warn(`[BaseSearchPage] Failed to load dynamic facets for ${props.tableName}:`, error)
        }
      }

      effectiveColumns.value = effectiveColumns.value.map((col) => {
        if (!col?.filter || !['single', 'multiple'].includes(col.filter.type || 'multiple')) {
          return cloneColumn(col)
        }

        const staticList = staticFacetMap[col.key] || []
        const dynamicList = (facetMap[col.key] || [])
          .map((item) => ({
            text: String(item.value),
            value: String(item.value),
          }))

        return {
          ...cloneColumn(col),
          filter: {
            ...col.filter,
            list: staticList.length ? staticList : dynamicList,
          },
        }
      })
    }

    // 1. Load basic table data
    const lockedSearchColumnsRef = ref<string[]>([])

    const {
      searchText,
      searchColumn,
      activeFilters,
      pagination,
      lastPerPage,
      sortBy,
      sortOrder,
      normalizeFilters,
      filteredDataSource: originalFilteredDataSource,
      heatmapData,
      loadTableData,
      loadHeatmapData,
      isLoading: loading,
      isChartLoading,
    } = useTableData(props.tableName, projectedTableFields, lockedSearchColumnsRef)

    let searchTimer = null
    let chartObserver: IntersectionObserver | null = null

    const loadVisibleCharts = async () => {
      if (showCharts.value) {
        return
      }
      showCharts.value = true
      await measureAsync('visible chart load', () => loadHeatmapData(), {
        metric: 'dataRequest',
        route: props.tableName,
        scope: 'search-chart',
        label: 'visible chart load',
        detail: 'heatmap became visible',
      })
    }

    const refreshResults = async () => {
      await measureAsync('refresh table load', () => loadTableData(), {
        metric: 'dataRequest',
        route: props.tableName,
        scope: 'search-table',
        label: 'refresh table load',
        detail: 'search table refreshed',
      })
      if (showCharts.value) {
        await measureAsync('refresh heatmap load', () => loadHeatmapData(), {
          metric: 'dataRequest',
          route: props.tableName,
          scope: 'search-chart',
          label: 'refresh heatmap load',
          detail: 'search chart refreshed',
        })
      }
    }

    const normalizeAiContextChips = (items: unknown): AiContextChip[] => {
      if (!Array.isArray(items)) {
        return []
      }
      return items
        .filter((item): item is AiContextChip => {
          if (!item || typeof item !== 'object') return false
          const value = (item as AiContextChip).value
          return typeof value === 'string' && value.trim().length > 0
        })
        .map((item) => ({
          label: item.label || (item.column ? `${item.column} · ${item.value}` : item.value),
          value: item.value,
          column: item.column || null,
          operator: item.operator || '=',
          source: item.source || 'validated_plan_filter',
        }))
    }

    const loadAiContextFromRoute = () => {
      if (route.query.aiNav !== '1') {
        return
      }
      const contextKey = route.query.aiContext ? String(route.query.aiContext) : ''
      if (!contextKey) {
        return
      }
      try {
        const raw = window.sessionStorage.getItem(contextKey)
        if (!raw) {
          return
        }
        const payload = JSON.parse(raw)
        const chips = normalizeAiContextChips(payload?.searchable_focus)
        if (!chips.length) {
          return
        }
        aiContextChips.value = chips
        aiContextVisible.value = true
        aiContextCollapsed.value = true

        // Convert chips to activeFilters for multi-column AND filtering
        const filters = {}
        for (const chip of chips) {
          if (chip.column && chip.value) {
            if (!filters[chip.column]) {
              filters[chip.column] = []
            }
            if (!filters[chip.column].includes(chip.value)) {
              filters[chip.column].push(chip.value)
            }
          }
        }
        if (Object.keys(filters).length > 0) {
          activeFilters.value = filters
          pagination.value.page = 1
          refreshResults()
        }
      } catch (error) {
        console.warn('[BaseSearchPage] Failed to load AI context:', error)
      }
    }

    const applyAiContextChip = async (chip: AiContextChip) => {
      if (!chip.column || !chip.value) return

      // Toggle: if this chip's filter already exists, remove it; otherwise add it
      const currentFilters = { ...activeFilters.value }
      const currentValues = currentFilters[chip.column] || []

      if (currentValues.includes(chip.value)) {
        // Remove this value
        const nextValues = currentValues.filter(v => v !== chip.value)
        if (nextValues.length === 0) {
          delete currentFilters[chip.column]
        } else {
          currentFilters[chip.column] = nextValues
        }
      } else {
        // Add this value
        currentFilters[chip.column] = [...currentValues, chip.value]
      }

      activeFilters.value = currentFilters
      pagination.value.page = 1
      await refreshResults()
    }

    const isChipActive = (chip: AiContextChip) => {
      if (!chip.column) return false
      const values = activeFilters.value[chip.column]
      return Array.isArray(values) && values.includes(chip.value)
    }

    const closeAiContext = () => {
      const contextKey = route.query.aiContext ? String(route.query.aiContext) : ''
      if (contextKey) {
        window.sessionStorage.removeItem(contextKey)
      }
      aiContextVisible.value = false
      aiContextChips.value = []
      router.replace({
        query: {
          ...route.query,
          aiNav: undefined,
          aiContext: undefined,
        },
      }).catch(err => {
        if (err.name !== 'NavigationDuplicated') console.warn(err)
      })
    }

    const handleInput = (e) => {
      searchText.value = e.target.value
      if (searchTimer) clearTimeout(searchTimer)
      searchTimer = setTimeout(() => {
        searchText.value = normalizeSearchText(searchText.value)
        pagination.value.page = 1
        refreshResults()
      }, 500)
    }

    const handleEnter = () => {
      searchText.value = normalizeSearchText(searchText.value)
      saveSearch(null)
      if (searchTimer) clearTimeout(searchTimer)
      pagination.value.page = 1
      refreshResults()
    }

    // 2. Search History Logic
    const {
      searchHistory,
      searchWrapperRef,
      saveSearch: saveSearchHistory,
      removeSearchHistory,
      getHistoryColor
    } = useSearchHistory(searchText)

    const saveSearch = (text?: string | null) => {
      if (typeof text === 'string') {
        return saveSearchHistory(normalizeSearchText(text))
      }
      return saveSearchHistory(text)
    }

    // 3. Column Management Logic
    const {
      internalSelectedColumns,
      lockedSearchColumns,
      nonEmptyColumns,
      searchPlaceholder,
      dynamicSelectorWidth,
      toggleLock,
      handleColumnChange
    } = useColumnManager(
      {
        columns: effectiveColumns,
        defaultSelectedColumns: effectiveDefaultSelectedColumns,
      },
      originalFilteredDataSource
    )

    const buildRequestedTableFields = (selectedKeys: string[], columns: SearchColumn[]) => {
      const selectedKeySet = new Set((selectedKeys.length ? selectedKeys : columns.map(col => col.key))
        .filter(key => key !== '__ALL__'))
      const columnMap = new Map(columns.map(col => [col.key, col]))
      const requested = new Set<string>(['row_id'])

      selectedKeySet.forEach((key) => {
        const column = columnMap.get(key)
        if (!column) {
          return
        }

        const dataKey = column.dataIndex || column.key
        if (dataKey && dataKey !== 'row_id') {
          requested.add(dataKey)
        }

        if (column.key === 'Reference') {
          requested.add('DOI')
        }
      })

      return Array.from(requested)
    }

    watch(
      [internalSelectedColumns, effectiveColumns],
      () => {
        projectedTableFields.value = buildRequestedTableFields(
          internalSelectedColumns.value,
          effectiveColumns.value
        )
      },
      { immediate: true, deep: true }
    )

    // Sync lockedSearchColumns to the ref watched by useTableData
    watch(lockedSearchColumns, (val) => {
      lockedSearchColumnsRef.value = val ?? []
    }, { immediate: true })

    // 4. Tags, Colors, Sorting (inline — no local search filtering)
    const getCellTags = (value: unknown): string[] => {
      if (value === null || value === undefined || value === '') return []
      return String(value).split(',').map(t => t.trim()).filter(t => t)
    }
    const getTagColor = (colKey: string, tag: string, map: Record<string, Record<string, string>>) => {
      if (tag === 'N/A') return '#9e9e9e'
      const cmap = map[colKey]
      return (cmap && cmap[tag]) ? cmap[tag] : '#757575'
    }
    const colorPalette = ['#EF5350','#EC407A','#AB47BC','#7E57C2','#5C6BC0','#42A5F5',
      '#039BE5','#00ACC1','#00897B','#43A047','#7CB342','#C0CA33','#FDD835','#FFB300',
      '#FB8C00','#6D4C41','#546E7A','#757575']
    const generateColumnColorMap = (cols: SearchColumn[]) => {
      const map: Record<string, Record<string, string>> = {}
      cols.forEach(col => {
        if (col.filter?.list && Array.isArray(col.filter.list)) {
          const vmap: Record<string, string> = {}
          col.filter.list.forEach((item, i) => { vmap[item.value] = colorPalette[i % colorPalette.length] })
          map[col.key] = vmap
        }
      })
      return map
    }
    const transformedData = computed(() => originalFilteredDataSource.value as DataType[])

    watch(projectedTableFields, () => {
      if (!hasCompletedInitialLoad.value) {
        return
      }
      loadTableData()
    }, { deep: true })

    const columnColorMap = computed(() => generateColumnColorMap(effectiveColumns.value))
    const debugRowNodeCount = ref<number | null>(null)
    const debugDomSnapshot = ref<Record<string, unknown> | null>(null)
    const debugLayoutMetrics = ref<Record<string, unknown> | null>(null)
    const debugReportPayload = computed(() => ({
      dataLength: transformedData.value.length,
      per_page: lastPerPage.value,
      rowsPerPage: pagination.value.rowsPerPage,
      rowsNumber: pagination.value.rowsNumber,
      rowNodeCount: debugRowNodeCount.value,
      domSnapshot: debugDomSnapshot.value,
      layoutMetrics: debugLayoutMetrics.value,
    }))
    const debugReportText = computed(() => JSON.stringify(debugReportPayload.value, null, 2))

    // 5. Table Resize & Dynamic Column Widths
    const { displayedColumns } = useTableResize(nonEmptyColumns, internalSelectedColumns)

    // Event Handlers
    const onTableChange = (pag, filters, sorter) => {
      const nextFilters = normalizeFilters(filters || {})
      const currentFilters = normalizeFilters(activeFilters.value)
      const filtersChanged = JSON.stringify(nextFilters) !== JSON.stringify(currentFilters)

      if (pag) {
        pagination.value.page = pag.page
        pagination.value.rowsPerPage = pag.rowsPerPage
        pagination.value.rowsNumber = pag.rowsNumber ?? pagination.value.rowsNumber
      }

      activeFilters.value = nextFilters

      const nextSortBy = sorter && sorter.columnKey ? sorter.columnKey : ''
      const nextSortOrder = sorter && sorter.columnKey
        ? (sorter.order || '')
        : ''
      const sortChanged = nextSortBy !== sortBy.value || nextSortOrder !== sortOrder.value

      sortBy.value = nextSortBy
      sortOrder.value = nextSortOrder

      if (filtersChanged || sortChanged) {
        pagination.value.page = 1
      }

      if (filtersChanged) {
        refreshResults()
      } else {
        loadTableData()
      }

    }

    const openDetail = (record: DataType) => {
      const routeData = router.resolve({
        name: props.detailRouteName,
        params: { key: record.key },
      })
      window.open(routeData.href, '_blank')
    }

    const showLightbox = (pictureid: string) => {
      const imgUrl = `/picture/${pictureid}.png`
      lightboxImgs.value = [imgUrl]
      lightboxKey.value += 1
      visible.value = true
    }
    const hideLightbox = () => visible.value = false
    const openDebugReport = async () => {
      debugReportOpen.value = true
      await nextTick()
      await new Promise((resolve) => setTimeout(resolve, 300))

      const tableRoot = document.querySelector('.fixedTable')
      const bodyContainer = tableRoot?.querySelector('.q-table__container') ?? null
      const body = tableRoot?.querySelector('.q-table__middle') ?? null
      const fallbackBody = tableRoot?.querySelector('[class*="body"]') ?? null

      const countRows = (root: Element | null, selector: string) =>
        root ? root.querySelectorAll(selector).length : 0

      const snapshot = {
        tableRootClass: tableRoot instanceof HTMLElement ? tableRoot.className : null,
        bodyContainerClass: bodyContainer instanceof HTMLElement ? bodyContainer.className : null,
        bodyClass: body instanceof HTMLElement ? body.className : null,
        fallbackBodyClass: fallbackBody instanceof HTMLElement ? fallbackBody.className : null,
        rowCounts: {
          rootRoleRow: countRows(tableRoot, '[role="row"]'),
          rootRowClass: countRows(tableRoot, 'tbody tr'),
          bodyRoleRow: countRows(body, '[role="row"]'),
          bodyRowClass: countRows(body, 'tbody tr'),
          bodyContainerRoleRow: countRows(bodyContainer, '[role="row"]'),
          bodyContainerRowClass: countRows(bodyContainer, 'tbody tr'),
          fallbackRoleRow: countRows(fallbackBody, '[role="row"]'),
          fallbackRowClass: countRows(fallbackBody, 'tbody tr'),
        }
      }

      const bodyElement = body instanceof HTMLElement ? body : null
      const rowElements = bodyElement
        ? Array.from(bodyElement.querySelectorAll('tbody tr'))
        : []
      const row11 = rowElements.length >= 11 ? rowElements[10] as HTMLElement : null
      const bodyRect = bodyElement?.getBoundingClientRect() ?? null
      const row11Rect = row11?.getBoundingClientRect() ?? null

      const layoutMetrics = {
        bodyClientHeight: bodyElement?.clientHeight ?? null,
        bodyScrollHeight: bodyElement?.scrollHeight ?? null,
        bodyScrollTop: bodyElement?.scrollTop ?? null,
        row11Top: bodyRect && row11Rect ? row11Rect.top - bodyRect.top : null,
      }

      debugDomSnapshot.value = snapshot
      debugLayoutMetrics.value = layoutMetrics
      debugRowNodeCount.value = Math.max(
        snapshot.rowCounts.rootRoleRow,
        snapshot.rowCounts.rootRowClass,
        snapshot.rowCounts.bodyRoleRow,
        snapshot.rowCounts.bodyRowClass,
        snapshot.rowCounts.bodyContainerRoleRow,
        snapshot.rowCounts.bodyContainerRowClass,
        snapshot.rowCounts.fallbackRoleRow,
        snapshot.rowCounts.fallbackRowClass,
      )
    }

    // Layout Sync Logic


    // Lifecycle
    onMounted(async () => {
      await syncColumnsFromSchema()
      loadAiContextFromRoute()

      if (route.query.search) {
        searchText.value = normalizeSearchText(String(route.query.search))
        pagination.value.page = 1
      }
      if (route.query.column) {
        const column = String(route.query.column)
        searchColumn.value = column
        if (!internalSelectedColumns.value.includes(column)) {
          internalSelectedColumns.value = [column, ...internalSelectedColumns.value]
        }
        if (!lockedSearchColumns.value.includes(column)) {
          lockedSearchColumns.value = [column]
        }
      }

      await nextTick()

      await measureAsync('initial table load', () => loadTableData(), {
        metric: 'dataRequest',
        route: props.tableName,
        scope: 'search-init',
        label: 'initial table load',
        detail: 'initial search results loaded',
      })
      window.setTimeout(() => {
        void syncFacetListsFromBackend()
      }, 0)
      hasCompletedInitialLoad.value = true

      chartObserver = new IntersectionObserver((entries) => {
        const isVisible = entries.some(entry => entry.isIntersecting)
        if (isVisible) {
          loadVisibleCharts()
          chartObserver?.disconnect()
          chartObserver = null
        }
      }, { rootMargin: '120px 0px' })

      if (chartTriggerRef.value) {
        chartObserver.observe(chartTriggerRef.value)
      }

      // Sync search state to URL
      watch([searchText, searchColumn], ([newVal, newColumnVal]) => {
        const currentQuerySearch = route.query.search ? String(route.query.search) : ''
        const newSearch = newVal ? normalizeSearchText(String(newVal)) : ''
        const currentQueryColumn = route.query.column ? String(route.query.column) : ''
        const newColumn = newColumnVal ? String(newColumnVal) : ''

        if (currentQuerySearch !== newSearch || currentQueryColumn !== newColumn) {
          router.replace({
            query: { ...route.query, search: newSearch || undefined, column: newColumn || undefined }
          }).catch(err => {
            if (err.name !== 'NavigationDuplicated') console.warn(err)
          })
        }
      })
    })

    onBeforeUnmount(() => {
      clearCache()
      chartObserver?.disconnect()

    })

    // Export Menu Logic
    const exportMenuOpen = ref(false)
    const isMouseOverMenu = ref(false)
    const isMouseOverButton = ref(false)
    const menuCloseTimer = ref<ReturnType<typeof setTimeout> | null>(null)

    const handleExportMouseLeave = () => {
      isMouseOverButton.value = false
      if (menuCloseTimer.value) clearTimeout(menuCloseTimer.value)
      menuCloseTimer.value = setTimeout(() => {
        if (!isMouseOverMenu.value) {
          exportMenuOpen.value = false
        }
      }, 300)
    }

    const handleMenuMouseEnter = () => {
      isMouseOverMenu.value = true
      if (menuCloseTimer.value) clearTimeout(menuCloseTimer.value)
    }

    const handleMenuMouseLeave = () => {
      isMouseOverMenu.value = false
      if (menuCloseTimer.value) clearTimeout(menuCloseTimer.value)
      menuCloseTimer.value = setTimeout(() => {
        exportMenuOpen.value = false
      }, 300)
    }

    const handleExportData = async (format: 'csv' | 'xlsx' = 'csv') => {
        if (!downloadsEnabled) return
        const { downloadTableData } = await import('../../api/api.js')
        
        downloadTableData(props.tableName, format, {
          q: normalizeSearchText(searchText.value),
          column: searchColumn.value === '__ALL__' ? '' : searchColumn.value,
          sortBy: sortBy.value,
          sortOrder: sortOrder.value,
          filters: activeFilters.value,
        })
    }

    return {
      // Data
      searchText,
      searchColumn,
      activeFilters,
      sortBy,
      sortOrder,
      loading,
      pagination,
      columnColorMap,
      
      // Data
      transformedData,
      heatmapData,
      isChartLoading,
      chartTriggerRef,
      showCharts,
      
      // Columns
      nonEmptyColumns,
      displayedColumns,
      internalSelectedColumns,
      
      // Search History
      searchHistory,
      searchWrapperRef,
      saveSearch,
      removeSearchHistory,
      getHistoryColor,
      
      // Column & Lock
      lockedSearchColumns,
      searchPlaceholder,
      dynamicSelectorWidth,
      toggleLock,
      handleColumnChange,
      
      // Events
      onTableChange,
      getCellTags,
      getTagColor,
      openDetail,
      
      // Lightbox
      visible,
      lightboxImgs,
      lightboxKey,
      showLightbox,
      hideLightbox,
      openDebugReport,
      debugReportOpen,
      debugReportText,

      // Search Events
      handleInput,
      handleEnter,

      // Export
      downloadsEnabled,
      handleExportData,
      exportMenuOpen,
      handleExportMouseLeave,
      handleMenuMouseEnter,
      handleMenuMouseLeave,

      // AI context
      aiContextVisible,
      aiContextCollapsed,
      aiContextChips,
      applyAiContextChip,
      isChipActive,
      closeAiContext
    }
  },
})
</script>

<style>
.site--main {
  padding: 30px;
}

.top-controls {
  display: flex;
  justify-content: flex-start;
  align-items: flex-start;
  gap: 100px;
}

.search-section-wrapper {
  flex: 1;
  display: flex;
  flex-direction: column;
  min-width: 0;
}

.ai-context-panel {
  margin: 18px 24px 0;
  padding: 14px 16px;
  border: 1px solid rgba(27, 94, 32, 0.16);
  border-radius: 18px;
  background:
    linear-gradient(135deg, rgba(248, 252, 246, 0.98), rgba(255, 255, 255, 0.98)),
    radial-gradient(circle at top left, rgba(162, 209, 73, 0.16), transparent 40%);
}

.ai-context-header {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 16px;
  margin-bottom: 10px;
}

.ai-context-eyebrow {
  font-size: 0.76rem;
  letter-spacing: 0.12em;
  text-transform: uppercase;
  color: #2e7d32;
  font-weight: 700;
}

.ai-context-title {
  color: #4b5563;
  font-size: 0.9rem;
  margin-top: 2px;
}

.ai-context-chip-wrap {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  overflow: hidden;
  transition: max-height 0.2s ease;
}

.ai-context-chip-wrap.collapsed {
  max-height: 74px;
}

.ai-context-chip {
  border: 1px solid rgba(27, 94, 32, 0.22);
  border-radius: 999px;
  background: #ffffff;
  color: #1b5e20;
  cursor: pointer;
  font-size: 0.86rem;
  font-weight: 600;
  line-height: 1.3;
  max-width: min(100%, 360px);
  overflow: hidden;
  padding: 7px 12px;
  text-overflow: ellipsis;
  transition: background 0.18s ease, border-color 0.18s ease, transform 0.18s ease;
  white-space: nowrap;
}

.ai-context-chip:hover {
  background: #edf7ea;
  border-color: rgba(27, 94, 32, 0.42);
  transform: translateY(-1px);
}

.ai-context-chip--active {
  background: #1b5e20;
  color: #ffffff;
  border-color: #1b5e20;
}

.ai-context-chip--active:hover {
  background: #2e7d32;
  border-color: #2e7d32;
  color: #ffffff;
}

.ai-context-toggle {
  margin-top: 8px;
  border: none;
  background: transparent;
  color: #2e7d32;
  cursor: pointer;
  font-size: 0.84rem;
  font-weight: 700;
  padding: 0;
}

/* History Styles */
.history-container-compact {
  width: 100%;
  overflow: hidden;
  display: flex;
  flex-wrap: wrap;
}

.custom-history-chip {
  position: relative;
  display: inline-flex;
  align-items: center;
  border-radius: 16px;
  padding: 4px 12px;
  cursor: pointer;
  margin: 0 4px 4px 0;
  transition: all 0.2s;
  color: #333;
  font-size: 15px;
  font-weight: 500;
  overflow: hidden;
}

.custom-history-chip:hover {
  opacity: 0.95;
}

.history-text {
  white-space: nowrap;
}

.delete-overlay {
  position: absolute;
  right: 0;
  top: 0;
  bottom: 0;
  width: 24px;
  background: rgba(220, 220, 220, 0.9);
  display: flex;
  align-items: center;
  justify-content: center;
  color: #555;
  opacity: 0;
  transition: opacity 0.2s;
  border-top-right-radius: 16px;
  border-bottom-right-radius: 16px;
}

.custom-history-chip:hover .delete-overlay {
  opacity: 1;
}

.search-container {
  width: 100%;
}

.search-phase-input {
  transform: translateY(-3px); 
}

.search-phase-input .q-field__control {
  border-radius: 25px !important;
  height: 45px !important; 
}

.search-phase-input .q-field__native,
.search-phase-input .q-field__input {
  color: #aeacac !important;
  font-weight: bold !important;
  font-size: 16px !important;
}

.search-phase-input .q-field__append {
  height: 100%;
  display: flex;
  align-items: center;
  padding-left: 0;
}

.column-controls {
  display: flex;
  align-items: center;
}

.column-select {
  margin-left: 10px;
}

.column-select :deep(.el-select__wrapper) {
  min-height: 50px !important;
  height: 50px !important;
  padding-top: 0 !important;
  padding-bottom: 0 !important;
  box-sizing: border-box !important;
}

.column-select :deep(.el-input__inner) {
  font-size: 14px !important; 
  height: 40px !important;
  line-height: 40px !important;
  color: #606266;
}

.column-select :deep(.el-select__tags-text) {
  font-size: 14px !important;
}

.column-select :deep(.el-tag) {
  height: 28px;
  line-height: 26px;
  font-size: 12px;
}

.column-select :deep(.el-select__placeholder) {
  font-size: 14px !important;
  top: 50%;
  transform: translateY(-50%);
}

.card {
  border-radius: 16px;
  width: 100%;
  overflow: hidden;
  box-shadow: 0 8px 25px rgba(0, 0, 0, 0.05);
  background: white;
  transition: all 0.4s cubic-bezier(0.175, 0.885, 0.32, 1.275);
}

.debug-ball {
  box-shadow: 0 8px 20px rgba(0, 0, 0, 0.18);
}

.debug-report-card {
  width: min(900px, calc(100vw - 48px));
  max-width: 900px;
}

.debug-report-pre {
  margin: 0;
  white-space: pre-wrap;
  word-break: break-word;
  max-height: 70vh;
  overflow: auto;
  font-size: 12px;
  line-height: 1.5;
  background: #0f172a;
  color: #e2e8f0;
  padding: 16px;
  border-radius: 12px;
}

.search-page-container {
  max-width: 100%;
  width: 100%;
  margin: 0 auto;
}

.table-container-inner {
  min-width: 0;
}

.fixedTable {
  width: 100%;
  display: flex;
  flex-direction: column;
  flex: 1 1 auto;
  min-height: 0;
}

.fixedTable :deep(.q-table__container) {
  width: 100%;
  flex: 1;
  height: 100%;
  display: flex;
  flex-direction: column;
}

.fixedTable :deep(.q-table__middle) {
  flex: 1;
  overflow: auto;
  min-width: 100%;
  width: 100%;
}

.fixedTable :deep(table) {
  min-width: 100%;
}

.fixedTable :deep(th),
.fixedTable :deep(td) {
  word-wrap: break-word;
}

.heatmap-card .heatmap-container {
  height: 550px;
  min-height: 550px;
}

.chart-trigger-sentinel {
  width: 100%;
  height: 1px;
}

.chart-placeholder {
  display: flex;
  align-items: center;
  justify-content: center;
  height: 100%;
  min-height: 220px;
  border: 1px dashed #c7d2c7;
  border-radius: 18px;
  background: linear-gradient(180deg, #f8fbf8 0%, #f3f7f2 100%);
  color: #5f6b63;
  font-size: 0.95rem;
}

.detail-btn {
  font-weight: 600;
  font-size: 14px;
  transition: all 0.3s ease;
  color: #1b5e20;
}

.detail-btn :deep(.q-btn__content::before) {
  content: '[';
  opacity: 0;
  margin-right: 2px;
  transition: all 0.3s ease;
  transform: translateX(5px);
}

.detail-btn :deep(.q-btn__content::after) {
  content: ']';
  opacity: 0;
  margin-left: 2px;
  transition: all 0.3s ease;
  transform: translateX(-5px);
}


.detail-btn:hover :deep(.q-btn__content::before),
.detail-btn:hover :deep(.q-btn__content::after) {
  opacity: 1;
  transform: translateX(0);
}

.pmid-link {
  color: #3680ee;
  text-decoration: none;
  font-weight: 500;
  position: relative;
  transition: all 0.3s ease;
  display: inline-block;
}

.pmid-link:hover {
  text-decoration: underline;
  text-underline-offset: 4px;
}

.pmid-link::before {
  content: '[';
  opacity: 0;
  margin-right: 2px;
  transition: all 0.3s ease;
  display: inline-block;
  transform: translateX(5px);
  color: #3680ee;
}

.pmid-link::after {
  content: ']';
  opacity: 0;
  margin-left: 2px;
  transition: all 0.3s ease;
  display: inline-block;
  transform: translateX(-5px);
  color: #3680ee;
}

.pmid-link:hover::before,
.pmid-link:hover::after {
  opacity: 1;
  transform: translateX(0);
}





/* Custom Scrollbar Styles for Table */
.fixedTable :deep(.q-table__middle::-webkit-scrollbar) {
  width: 10px;
  height: 10px;
}

.fixedTable :deep(.q-table__middle::-webkit-scrollbar-track) {
  background: transparent;
}

.fixedTable :deep(.q-table__middle::-webkit-scrollbar-thumb) {
  background-color: #c1c1c1;
  border-radius: 6px;
  background-clip: content-box;
  border: 4px solid transparent;
}

.fixedTable :deep(.q-table__middle::-webkit-scrollbar-thumb:hover) {
  background-color: #a8a8a8;
  border: 0;
}

/* Custom Pill Title Styles */
.custom-title-container {
  display: flex;
  align-items: center;
  margin: 10px 0 20px 0;
  width: 100%;
}

.custom-title-pill {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: auto;
  min-width: 200px;
  padding: 8px 50px; /* Text width + 100px (50px each side) */  border-radius: 50px;
  border: 2px solid #e8f5e9; 
  color: #4caf50;          
  background-color: #ffffff;
  font-weight: bold;
  font-size: 1.5rem;
  box-shadow: 0 4px 10px rgba(76, 175, 80, 0.1); /* Green shadow */
  z-index: 2;
  white-space: nowrap;
}

.custom-title-line {
  flex-grow: 1;
  height: 2px;
  background-color: #e8f5e9; /* Light Green line */
  z-index: 1;
  margin-left: -2px; 
}

/* Custom Square Search Input */
.custom-square-input {
  width: 100%;
  height: 40px;
  padding: 0 16px;
  border: 1px solid #d9d9d9;
  border-radius: 4px; /* Minimal border radius for clean rectangle */
  outline: none;
  font-size: 14px;
  color: #333;
  transition: all 0.2s ease;
  background-color: white;
}

.custom-square-input::placeholder {
  color: #bfbfbf;
}

.custom-square-input:focus {
  border-color: #1b5e20;
  box-shadow: 0 0 0 2px rgba(27, 94, 32, 0.1);
}

</style>


