<template>
  <div class="site--main">
    <!-- 表格和搜索部分 -->
    <div class="container">
      <div class="q-pa-md row items-start q-gutter-md">
        <q-card class="card" flat>
          <!-- 标题 -->
          <q-card-section>
            <div class="text-h4 text-blue q-ma-sm">{{ pageTitle }}</div>
          </q-card-section>

          <q-separator style="margin-bottom: 40px;" />

          <!-- 顶部工具栏 -->
          <q-card-section>
            <div class="top-controls">
              <!-- Search Section Wrapper -->
              <div class="search-section-wrapper" ref="searchWrapperRef">
                  <div class="row items-center search-container">
                     <q-input
                       v-model="searchText"
                       :placeholder="searchPlaceholder"
                       rounded
                       outlined
                       dense
                       class="full-width search-phase-input"
                       bg-color="white"
                       @keyup.enter="saveSearch(null)"
                     >
                       <template v-slot:append>
                         <q-icon
                           name="search"
                           class="cursor-pointer"
                           @click="saveSearch(null)"
                         />
                       </template>
                     </q-input>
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
          </q-card-section>
          <!-- 表格正文 -->
          <q-card-section>
            <div class="custom-tag-styles table-drawer-wrapper">
               <div class="table-container-inner" :class="{ 'drawer-visible': isDrawerOpen }">
                  <s-table-provider :hover="true" :locale="locale">
                    <s-table
                      :columns="displayedColumns"
                      :data-source="transformedData"
                      :row-key="(record) => record.key"
                      :stripe="true"
                      :show-sorter-tooltip="true"
                      :size="tableSize"
                      :loading="loading"
                      :pagination="pagination"
                      class="fixedTable"
                      :custom-row="customRow"
                      @change="onTableChange"
                    >
                      <template #bodyCell="{ column, record }">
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
                        <template v-else>
                          {{ record[column.dataIndex || column.key] }}
                        </template>
                      </template>
                    </s-table>
                  </s-table-provider>
                  
                  <!-- Download Trigger Button -->
                   <div class="download-trigger-container">
                      <q-btn flat round color="black" icon="download" @click="toggleDrawer">
                         <q-tooltip>Download Data</q-tooltip>
                      </q-btn>
                   </div>
               </div>
               
               <!-- Download Drawer -->
               <div 
                 class="download-drawer" 
                 :class="{ 'open': isDrawerOpen }"
                 :style="{ height: drawerTotalHeight ? drawerTotalHeight + 'px' : 'auto' }"
               >
                  <!-- Section 1: Header -->
                  <div class="drawer-header">
                     <span class="drawer-title">Download List</span>
                     <q-checkbox 
                       :model-value="downloadList.length > 0 && downloadList.length >= transformedData.length"
                       @update:model-value="(val) => toggleSelectAll(transformedData, val)"
                       dense
                       label="All"
                       class="drawer-checkbox"
                     />
                  </div>

                  <!-- Section 2: Body -->
                  <div class="drawer-body">
                     <div v-if="downloadList.length === 0" class="text-grey text-center q-pa-md">
                        No items selected
                     </div>
                     <div v-for="item in downloadList" :key="item.key" class="drawer-item">
                        <span>{{ item.ID }}</span>
                        <q-btn flat round icon="close" size="sm" color="grey" @click="removeFromDownload(item)" />
                     </div>
                  </div>

                  <!-- Section 3: Footer -->
                  <div class="drawer-footer" :style="{ height: drawerFooterHeight + 'px', minHeight: drawerFooterHeight + 'px' }">
                     <q-btn flat class="reset-btn" label="Reset" @click="resetList" />
                     <q-btn unelevated class="download-btn" label="Download" @click="() => handleDownload()" />
                  </div>
               </div>
               
              <vue-easy-lightbox
                :key="lightboxKey"
                :visible="visible"
                :imgs="lightboxImgs"
                :index="0"
                @hide="hideLightbox"
              />
            </div>
          </q-card-section>
        </q-card>

        <!-- 热力图组件 -->
        <q-card class="card heatmap-card" flat>
          <q-card-section>
            <div class="text-h4 text-blue q-ma-sm">Heatmap Visualization</div>
          </q-card-section>
          <q-card-section class="heatmap-container">
            <Heatmap :data-source="filteredDataSource" />
          </q-card-section>
        </q-card>
      </div>
    </div>
  </div>
</template>

<script lang="ts">
import { defineComponent, ref, onMounted, onBeforeUnmount, PropType } from 'vue'
import { ElSelect, ElOption } from 'element-plus'
import { useTableData } from '../../utils/useTableData.js'
import VueEasyLightbox from 'vue-easy-lightbox'
import { processCSVData } from '../../utils/processCSVData.js'
import { pagination } from '../../utils/table'
import { useRouter, useRoute } from 'vue-router'
import { clearCache } from '../../utils/cacheManager.js'
import Heatmap from '../../components/charts/heatmap.vue'
import en from '@shene/table/dist/locale/en'

// Composables
import { useSearchHistory } from './composables/useSearchHistory'
import { useColumnManager } from './composables/useColumnManager'
import { useTableResize } from './composables/useTableResize' // fixed
import { useAdvancedFiltering } from './composables/useAdvancedFiltering'
import { useDataDownload } from './composables/useDataDownload'

type DataType = { [key: string]: any }

export default defineComponent({
  name: 'BaseSearchPage',
  components: { ElSelect, ElOption, VueEasyLightbox, Heatmap },
  props: {
    pageTitle: { type: String, required: true },
    dataSourcePath: { type: String, required: true },
    columns: { type: Array as PropType<any[]>, required: true },
    defaultSelectedColumns: { type: Array as PropType<string[]>, default: () => [] },
    detailRouteName: { type: String, required: true },
    exportFileName: { type: String, default: 'data.csv' },
    csvProcessKeys: { type: Array as PropType<string[]>, default: () => [] },
  },
  setup(props) {
    const locale = ref(en)
    const tableSize = ref('default')
    const sortedDataSource = ref<DataType[]>([])
    const visible = ref(false)
    const lightboxImgs = ref<string[]>([])
    const lightboxKey = ref(0)
    const router = useRouter()
    const route = useRoute()

    // 1. Load basic table data
    const {
      searchText,
      filteredDataSource: originalFilteredDataSource,
      searchColumn,
      loadData,
      isLoading: loading,
    } = useTableData<DataType>(props.dataSourcePath, (data) =>
      processCSVData(data, props.csvProcessKeys)
    )

    // 2. Search History Logic
    const {
      searchHistory,
      searchWrapperRef,
      saveSearch,
      removeSearchHistory,
      getHistoryColor
    } = useSearchHistory(searchText)

    // 3. Column Management Logic
    const {
      internalSelectedColumns,
      lockedSearchColumns,
      nonEmptyColumns,
      searchPlaceholder,
      dynamicSelectorWidth,
      toggleLock,
      handleColumnChange
    } = useColumnManager(props, originalFilteredDataSource)

    // 4. Advanced Filtering & Sorting Logic
    const {
      filteredDataSource,
      transformedData,
      handleSort,
      getCellTags,
      getTagColor,
      generateColumnColorMap
    } = useAdvancedFiltering(sortedDataSource, searchText, searchColumn, lockedSearchColumns, loading)

    const columnColorMap = generateColumnColorMap(props.columns)

    // 5. Table Resize & Dynamic Column Widths
    const { displayedColumns } = useTableResize(nonEmptyColumns, internalSelectedColumns)

    // 6. Data Download Logic
    const {
      isDrawerOpen,
      downloadList,
      toggleDrawer,
      addToDownload,
      removeFromDownload,
      resetList,
      toggleSelectAll,
      handleDownload
    } = useDataDownload()

    // Layout Sync Logic - MOVED UP
    const drawerHeaderHeight = ref(50)
    const drawerFooterHeight = ref(60)
    const drawerTotalHeight = ref(0)
    let layoutObserver: ResizeObserver | null = null

    const initLayoutSync = () => {
        const checkElements = () => {
            // Target specific 'th' for more accurate height
            const headerEl = document.querySelector('.fixedTable .s-table-thead th') || document.querySelector('.fixedTable thead th')
            const footerEl = document.querySelector('.fixedTable .s-table-pagination') || document.querySelector('.ant-pagination')
            // Use .fixedTable (the actual table) instead of .table-container-inner (which expands with drawer)
            const tableEl = document.querySelector('.fixedTable')
            
            if (headerEl && footerEl && tableEl) {
                // Initial set
                const borderCorrection = 1
                drawerHeaderHeight.value = headerEl.getBoundingClientRect().height + borderCorrection
                drawerFooterHeight.value = footerEl.getBoundingClientRect().height + borderCorrection
                drawerTotalHeight.value = tableEl.getBoundingClientRect().height

                // Observe elements
                layoutObserver = new ResizeObserver((entries) => {
                    for (const entry of entries) {
                        const target = entry.target as HTMLElement;
                        if (target === headerEl || target.closest('.s-table-thead')) {
                            drawerHeaderHeight.value = entry.contentRect.height + borderCorrection
                        } else if (target === footerEl || target.closest('.s-table-pagination')) {
                             drawerFooterHeight.value = entry.contentRect.height + borderCorrection
                        } else if (target === tableEl) {
                             drawerTotalHeight.value = entry.contentRect.height
                        }
                    }
                })
                layoutObserver.observe(headerEl)
                layoutObserver.observe(footerEl)
                layoutObserver.observe(tableEl)
            } else {
                setTimeout(checkElements, 500)
            }
        }
        setTimeout(checkElements, 200)
    }
    
    // Custom Row for Hover Effect & Click
    const customRow = (record) => {
      return {
        class: 'download-hover-row',
        onClick: () => {
           if (isDrawerOpen.value) {
             addToDownload(record)
           }
        }
      }
    }

    // Event Handlers
    const onTableChange = (pagination, filters, sorter) => {
      handleSort(sorter, originalFilteredDataSource)
    }

    const openDetail = (record: any) => {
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

    // Layout Sync Logic


    // Lifecycle
    onMounted(async () => {
      await loadData()
      sortedDataSource.value = originalFilteredDataSource.value
      
      if (route.query.search) {
        searchText.value = String(route.query.search)
      }
      
      // Init Layout Sync
      initLayoutSync()
    })

    onBeforeUnmount(() => {
      clearCache()
      if (layoutObserver) {
          layoutObserver.disconnect()
      }
    })

    return {
      // Data
      searchText,
      searchColumn,
      locale,
      loading,
      tableSize,
      pagination,
      columnColorMap,
      
      // Filtered/Transformed
      filteredDataSource,
      transformedData,
      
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
      
      // Download
      isDrawerOpen,
      downloadList,
      toggleDrawer,
      resetList,
      toggleSelectAll,
      handleDownload,
      customRow,
      addToDownload,
      removeFromDownload,
      
      // Layout Sync
      drawerHeaderHeight,
      drawerFooterHeight,
      drawerTotalHeight
    }
  },
})
</script>

<style>
.site--main {
  padding: 20px;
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

.size-controls,
.column-controls {
  display: flex;
  align-items: center;
}

.column-select {
  margin-left: 10px;
}

.column-select :deep(.el-input__wrapper) {
  padding-top: 4px;
  padding-bottom: 4px;
  min-height: 40px;
}

.column-select :deep(.el-input__inner) {
  font-size: 16px !important; 
  height: 40px !important;
  line-height: 40px !important;
  color: #606266;
}

.column-select :deep(.el-select__tags-text) {
  font-size: 16px !important;
}

.column-select :deep(.el-tag) {
  height: 32px;
  line-height: 30px;
  font-size: 14px;
}

.column-select :deep(.el-select__placeholder) {
  font-size: 16px !important;
  top: 50%;
  transform: translateY(-50%);
}

.card {
  border-radius: 16px;
  width: 100%;
  overflow: hidden;
  box-shadow: 0 8px 25px rgba(0, 0, 0, 0);
  background: white;
  transition: all 0.4s cubic-bezier(0.175, 0.885, 0.32, 1.275);
}

.container {
  max-width: 100%;
  width: 100%;
  margin: 0 auto;
}

.fixedTable {
  width: 100%;
}

.fixedTable :deep(.s-table) {
  width: 100%;
}

.fixedTable :deep(.s-table-content) {
  overflow-x: auto;
}

.fixedTable :deep(.s-table-body) {
  min-width: 100%;
  width: 100%;
}

.fixedTable :deep(.s-table-thead > tr > th),
.fixedTable :deep(.s-table-tbody > tr > td) {
  word-wrap: break-word;
}

.heatmap-card .heatmap-container {
  height: 500px;
  min-height: 500px;
}

.detail-btn {
  font-weight: 600;
  font-size: 14px;
  transition: all 0.3s ease;
  color: #3680ee;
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

/* Table Layout & Drawer */
.table-drawer-wrapper {
  display: flex !important;
  position: relative !important;
  width: 100% !important;
  overflow: hidden !important;
  align-items: stretch !important;
}

.table-container-inner {
  flex: 1 !important;
  min-width: 0 !important;
  transition: all 0.3s cubic-bezier(0.4, 0, 0.2, 1) !important;
  position: relative !important;
}

.download-drawer {
  width: 0;
  background: white;
  border-left: 1px solid #e0e0e0;
  display: flex;
  flex-direction: column;
  transition: width 0.3s cubic-bezier(0.4, 0, 0.2, 1);
  box-shadow: -2px 0 8px rgba(0,0,0,0.05);
  overflow: hidden;
}

.download-drawer.open {
  width: 250px;
}

/* Drawer Sections */
.drawer-header {
  height: 50px; 
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 0 16px;
  border-bottom: 1px solid #eee;
  background: #f8f9fa;
}

.drawer-title {
  font-weight: 600;
  font-size: 16px;
  color: #333;
}

.drawer-body {
  flex: 1;
  height: 0; /* Critical: forces flex item to respect container height instead of content height */
  overflow-y: auto;
}

.drawer-item {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 8px 16px;
  border-bottom: 1px solid #f5f5f5;
  font-size: 14px;
}

.drawer-item:hover {
  background-color: #f0f7ff;
}

.drawer-footer {
  padding: 8px 16px; /* Reduced padding for better alignment */
  border-top: 1px solid #eee;
  display: flex;
  align-items: center;
  gap: 10px;
  background: white;
  /* margin-top: auto; Removed as we control layout via JS heights */
  min-height: 50px; /* target standard row height */
}

.reset-btn {
  flex: 1;
  color: #1976D2;
  background: white;
  border: 1px solid #1976D2;
}

.download-btn {
  flex: 1;
  background: #1976D2;
  color: white;
}

/* Trigger Button */
.download-trigger-container {
  position: absolute;
  bottom: 14px;
  left: 20px;
  z-index: 5;
}

/* Hover Row Styles - Only active when drawer is visible */
.table-container.drawer-visible :deep(.s-table-tbody > tr) {
  cursor: pointer;
  transition: all 0.2s;
}

.table-container.drawer-visible :deep(.s-table-tbody > tr:hover > td) {
  background-color: #fafafa !important;
  border-top: 1px solid #ccc;
  border-bottom: 1px solid #ccc;
}

.table-container.drawer-visible :deep(.s-table-tbody > tr:hover > td:first-child) {
  border-left: 1px solid #ccc;
}

.table-container.drawer-visible :deep(.s-table-tbody > tr:hover > td:last-child) {
  border-right: 1px solid #ccc;
  position: relative;
}

.table-container.drawer-visible :deep(.s-table-tbody > tr:hover > td:last-child::after) {
  content: '>>';
  position: absolute;
  right: 8px;
  top: 50%;
  transform: translateY(-50%);
  color: #666;
  font-weight: bold;
  font-size: 16px;
  z-index: 10;
  pointer-events: none; /* prevent blocking clicks */
}

/* Pagination Adjustments */
:deep(.s-table-pagination), 
:deep(.ant-pagination) { 
  justify-content: flex-start !important;
  padding-left: 60px !important;
  width: 100%;
  display: flex;
}

:deep(.s-table-pagination-options),
:deep(.ant-pagination-options) {
  order: -1 !important;
  margin-left: 0 !important;
  margin-right: 16px !important;
}

.fixedTable {
  height: 100%;
  display: flex;
  flex-direction: column;
}

.fixedTable :deep(.s-table) {
  flex: 1;
}
</style>
