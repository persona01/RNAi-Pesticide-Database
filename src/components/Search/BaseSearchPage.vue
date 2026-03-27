<template>
  <div class="site--main">
    <!-- 表格和搜索部分 -->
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

          <!-- 顶部工具栏 -->
          <q-card-section class="q-px-none">
            <div class="top-controls">
              <div class="search-section-wrapper" ref="searchWrapperRef">
                  <div class="row items-center search-container">
                     <input
                       type="text"
                       v-model="searchText"
                       :placeholder="searchPlaceholder"
                       class="custom-square-input"
                       @keyup.enter="saveSearch(null)"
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
          </q-card-section>
          <!-- 表格正文 -->
          <q-card-section class="q-pa-none">
            <div class="custom-tag-styles table-drawer-wrapper">
                <div class="table-container-inner">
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
                    </s-table>
                  </s-table-provider>
                  
                   <!-- Export Button -->
                   <div class="absolute-bottom-left q-pa-md pointer-events-none" style="z-index: 10; bottom: 0px; left: 0px;">
                      <q-btn
                        flat
                        round
                        color="black"
                        icon="download"
                        class="pointer-events-auto"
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
        <q-card class="card heatmap-card">
          <q-card-section>
            <div class="custom-title-container">
              <div class="custom-title-pill">
                Heatmap Visualization
              </div>
              <div class="custom-title-line"></div>
            </div>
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
import { defineComponent, ref, watch, onMounted, onBeforeUnmount, PropType } from 'vue'
import { ElSelect, ElOption } from 'element-plus'
import { useTableData } from '../../utils/useTableData.js'
import VueEasyLightbox from 'vue-easy-lightbox'
import { pagination } from '../../utils/table'
import { useRouter, useRoute } from 'vue-router'
import { clearCache } from '../../utils/cacheManager.js'
import Heatmap from '../../components/charts/heatmap.vue'
import en from '@shene/table/dist/locale/en'

// Composables
import { useSearchHistory } from './composables/useSearchHistory'
import { useColumnManager } from './composables/useColumnManager'
import { useTableResize } from './composables/useTableResize'
import { useAdvancedFiltering } from './composables/useAdvancedFiltering'
import { useDataDownload } from './composables/useDataDownload'


type DataType = { [key: string]: any }

export default defineComponent({
  name: 'BaseSearchPage',
  components: { ElSelect, ElOption, VueEasyLightbox, Heatmap },
  props: {
    pageTitle: { type: String, required: true },
    tableName: { type: String, required: true },
    columns: { type: Array as PropType<any[]>, required: true },
    defaultSelectedColumns: { type: Array as PropType<string[]>, default: () => [] },
    detailRouteName: { type: String, required: true },
    exportFileName: { type: String, default: 'data.csv' },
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
    } = useTableData(props.tableName)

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
    const { handleExport } = useDataDownload()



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

      // 同步搜索词到 URL
      watch(searchText, (newVal) => {
        const currentQuerySearch = route.query.search ? String(route.query.search) : ''
        const newSearch = newVal ? String(newVal) : ''
        
        if (currentQuerySearch !== newSearch) {
          router.replace({ 
            query: { ...route.query, search: newSearch || undefined } 
          }).catch(err => {
             if (err.name !== 'NavigationDuplicated') console.warn(err)
          })
        }
      })
    })

    onBeforeUnmount(() => {
      clearCache()

    })

    // Export Menu Logic
    const exportMenuOpen = ref(false)
    const isMouseOverMenu = ref(false)
    const isMouseOverButton = ref(false)
    const menuCloseTimer = ref<any>(null)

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
        const fileName = props.exportFileName 
          ? props.exportFileName.replace(/\.(csv|xlsx)$/, '') 
          : 'data'
          
        await handleExport(filteredDataSource.value, { format, fileName })
    }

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

      // Export
      handleExportData,
      exportMenuOpen,
      handleExportMouseLeave,
      handleMenuMouseEnter,
      handleMenuMouseLeave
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

.search-page-container {
  max-width: 100%;
  width: 100%;
  margin: 0 auto;
}

.fixedTable {
  width: 100%;
  height: 100%;
  display: flex;
  flex-direction: column;
}

.fixedTable :deep(.s-table) {
  width: 100%;
  flex: 1;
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
.fixedTable :deep(.s-table-body::-webkit-scrollbar) {
  width: 10px;
  height: 10px;
}

.fixedTable :deep(.s-table-body::-webkit-scrollbar-track) {
  background: transparent;
}

.fixedTable :deep(.s-table-body::-webkit-scrollbar-thumb) {
  background-color: #c1c1c1;
  border-radius: 6px;
  background-clip: content-box;
  border: 4px solid transparent;
}

.fixedTable :deep(.s-table-body::-webkit-scrollbar-thumb:hover) {
  background-color: #a8a8a8;
  border: 0;
}

/* Filter Dropdown Scrollbar Fix */
.table-container-inner .s-table__filter-dropdown-content {
  max-height: 300px;
  overflow-y: auto !important;
}

.table-container-inner .s-table__filter-group {
  overflow-y: visible !important;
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
