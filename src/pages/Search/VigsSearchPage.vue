<template>
  <div class="site--main">
    <!-- 表格和搜索部分 -->
    <div class="container">
    <div class="q-pa-md row items-start q-gutter-md">
    <q-card class="card" flat bordered>
      <!-- 标题 -->
      <q-card-section>
          <div class="text-h4 text-blue q-ma-sm">Data Search</div>
      </q-card-section>

      <q-separator/>

      <!-- 搜索框 -->
      <q-card-section class="bg-grey-1">
      <div class="search-box">
        <el-select
          v-model="searchColumn"
          placeholder="Select column to search"
          class="search-column-select"
        >
          <el-option :key="'all'" :label="'All columns'" :value="''" />
          <el-option v-for="column in nonEmptyColumns" :key="column.key" :value="column.dataIndex" />
        </el-select>
        <input v-model="searchText" placeholder="Enter search content" class="search-input" @input="onSearchInput" />
        <q-btn icon="eco" label="Search" color="primary" rounded class="export-btn" @click="saveSearch(searchText)"/>
      </div>
      </q-card-section>

      <!-- 搜索历史 -->
      <q-card-section v-if="searchHistory.length > 0" class="q-pt-none">
          <div class="history-container">
            <div
              v-for="(item, index) in searchHistory"
              :key="index"
              class="history-tag record"
              @click="applySearch(item)"
            >
              {{ item }}
              <q-icon 
                name="close" 
                size="12px" 
                class="q-ml-xs cursor-pointer" 
                @click.stop="removeSearchHistory(index)"
              />
            </div>
          </div>
      </q-card-section>

      <!-- 顶部工具栏 -->
      <q-card-section>
      <div class="top-controls">
        <!-- 选择显示列 -->
        <div class="column-controls" style="margin-bottom: 10px">
          <el-select
            v-model="selectedColumns"
            multiple
            placeholder="Select columns to display"
            collapse-tags
            class="column-select"
          >
          <el-option
            v-for="column in nonEmptyColumns"
            :key="column.key"
            :label="column.title as string"
            :value="column.key"
          />
          </el-select>
        </div>
        <!-- 调整尺寸 -->
        <div class="size-controls" style="margin-bottom: 10px">
          <el-radio-group v-model="tableSize">
            <el-radio-button value="small">Small Size</el-radio-button>
            <el-radio-button value="default">Default Size</el-radio-button>
            <el-radio-button value="large">Large Size</el-radio-button>
          </el-radio-group>
        </div>
        <!-- 导出数据 -->
        <div class="row items-center q-pl-sm">
            <q-btn
              icon="download"
              label="Download"
              color="primary"
              rounded
              @click="exportData"
              class="export-btn"
            />
        </div>
      </div>
      </q-card-section>
      <!-- 表格正文 -->
      <q-card-section>
      <div class="custom-tag-styles">
        <s-table-provider :hover="true" :locale="locale">
          <s-table
            :columns="displayedColumns"
            :data-source="transformedData"
            :row-key="(record) => record.key"
            :stripe="true"
            :show-sorter-tooltip="true"
            :size="tableSize"
            :expand-row-by-click="true"
            v-model:expandedRowKeys="expandedRowKeys"
            @sorter-change="onSorterChange"
            :loading="loading"
            :pagination="pagination"
            class="fixedTable"
            :scroll="{ x: 'max-content' }"
            :table-layout="'fixed'"
          >
          <template #expandedRowRender>
            <div style="display: none"></div>
          </template>
          </s-table>
        </s-table-provider>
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
    <q-card class="card heatmap-card" flat bordered>
      <q-card-section>
        <div class="text-h4 text-blue q-ma-sm">Heatmap Visualization</div>
      </q-card-section>
      <q-card-section class="heatmap-container">
        <Heatmap />
      </q-card-section>
    </q-card>
    </div>
    </div>
  </div>
</template>

<script lang="tsx">
import { defineComponent, ref, onMounted, computed, watch, onBeforeUnmount } from 'vue'
import { ElSelect, ElOption } from 'element-plus'
import { useTableData } from '../../utils/useTableData.js'
import VueEasyLightbox from 'vue-easy-lightbox'
import { processCSVData } from '../../utils/processCSVData.js'
import { allColumns, selectedColumns, DataType } from './Vigscolumn.tsx'
import { sortData } from '../../utils/sort.js'
import { pagination } from '../../utils/table'
import { useRouter } from 'vue-router'
import { useQuasar, exportFile } from 'quasar'
import { clearCache } from '../../utils/cacheManager.js'
// 导入热力图组件
import Heatmap from '../../components/charts/heatmap.vue'

import en from '@shene/table/dist/locale/en'
const locale = ref(en)

export default defineComponent({
  name: 'VIGS',
  components: {
    ElSelect,
    ElOption,
    VueEasyLightbox,
    Heatmap, // 注册热力图组件
  },
  setup() {
    // 从 CSV 加载数据
    const {
      searchText,
      filteredDataSource: originalFilteredDataSource,
      searchColumn,
      loadData,
    } = useTableData<DataType>('data/VIGS.csv', (data) =>
      processCSVData(data, [
        'Codon for readthrough',
        'Noncanonical charged amino acids',
        'Readthrough mechanism',
      ]),
    )

    const $q = useQuasar()
    // 各种响应式状态
    const tableSize = ref('default')
    const loading = ref(false)
    const sortedDataSource = ref<DataType[]>([])
    const visible = ref(false)
    const lightboxImgs = ref<string[]>([])
    const lightboxKey = ref(0)
    // 记录当前哪些行展开
    const expandedRowKeys = ref<string[]>([])
    const router = useRouter()

    // 搜索历史记录
    const searchHistory = ref<string[]>([])
    // 防抖定时器
    const debounceTimer = ref<NodeJS.Timeout | null>(null)

    // 点击图片打开 Lightbox
    const showLightbox = (pictureid: string) => {
      const imgUrl = `https://minio.lumoxuan.cn/ensure/picture/${pictureid}.png`
      lightboxImgs.value = [imgUrl]
      lightboxKey.value += 1
      visible.value = true
    }
    const hideLightbox = () => {
      visible.value = false
    }

    // 组件挂载后加载数据
    onMounted(async () => {
      await loadData()
      sortedDataSource.value = originalFilteredDataSource.value
    })

    // 组件卸载前清除缓存
    onBeforeUnmount(() => {
      clearCache();
      // 清除定时器
      if (debounceTimer.value) {
        clearTimeout(debounceTimer.value);
      }
    })

    // 计算非空列
    const nonEmptyColumns = computed(() => {
      // 如果没有数据，返回所有列
      if (!originalFilteredDataSource.value.length) {
        return allColumns;
      }

      // 检查每列是否有非空值
      return allColumns.filter(column => {
        const dataIndex = column.dataIndex || column.key;
        // 检查是否至少有一行数据在该列上有非空值
        return originalFilteredDataSource.value.some(record => {
          const value = record[dataIndex as keyof DataType];
          return value !== null && value !== undefined && value !== '';
        });
      });
    });

    // 计算哪些列要显示
    const displayedColumns = computed(() => {
      const cols = nonEmptyColumns.value.filter((c) => selectedColumns.value.includes(c.key as string));
      
      // 如果列数较少，调整列宽以填充表格
      if (cols.length <= 6) {
        // 获取表格容器的实际宽度
        const tableContainer = document.querySelector('.fixedTable');
        if (tableContainer) {
          const containerWidth = tableContainer.clientWidth;
          const totalCurrentWidth = cols.reduce((sum, col) => sum + (col.width as number || 120), 0);
          
          // 如果当前总宽度小于容器宽度，则等比例放大每列宽度
          if (totalCurrentWidth < containerWidth) {
            const scale = containerWidth / totalCurrentWidth;
            return cols.map(col => ({
              ...col,
              width: Math.floor((col.width as number || 120) * scale)
            }));
          }
        }
      }
      
      return cols;
    });

    // 计算过滤后的数据
    const filteredDataSource = computed(() => {
      if (!searchText.value) return sortedDataSource.value
      return sortedDataSource.value.filter((record) => {
        if (!searchColumn.value) {
          return Object.values(record).some((val) =>
            String(val).toLowerCase().includes(searchText.value.toLowerCase()),
          )
        }
        return String(record[searchColumn.value])
          .toLowerCase()
          .includes(searchText.value.toLowerCase())
      })
    })

    const transformedData = computed(() => {
      return filteredDataSource.value.map(item =>{
        const newItem = { ...item };
        Object.keys(newItem).forEach(key => {
          if (newItem[key] === null || newItem[key] === undefined || newItem[key] === '') {
            newItem[key] = 'N/A';
          }
        });
        return newItem;
      })
    })

    // 排序回调
    function onSorterChange(params: any) {
      const sorter = Array.isArray(params) ? params[0] : params
      loading.value = true
      setTimeout(() => {
        sortedDataSource.value = sortData(originalFilteredDataSource.value, sorter)
        loading.value = false
      }, 300)
    }

    // 搜索输入处理函数
    const onSearchInput = () => {
      // 清除之前的定时器
      if (debounceTimer.value) {
        clearTimeout(debounceTimer.value);
      }

      // 设置新的定时器
      debounceTimer.value = setTimeout(() => {
        if (searchText.value.trim()) {
          saveSearch(searchText.value);
        }
      }, 3000); // 3秒延迟
    };

    const saveSearch = (text = null) => {
      const searchValue = text || searchText.value.trim();

      if (!searchValue) return;

      searchText.value = searchValue;

      if (searchHistory.value.includes(searchValue)) {
        searchHistory.value = searchHistory.value.filter(item => item !== searchValue);
      }

      searchHistory.value.unshift(searchValue);

      if (searchHistory.value.length > 5) {
        searchHistory.value.pop();
      }
    };

    const applySearch = (text) => {
      searchText.value = text;
    };

    // 删除指定的搜索历史记录
    const removeSearchHistory = (index) => {
      searchHistory.value.splice(index, 1);
    };

    // 侦听 expandedRowKeys，只要用户点击 "+" 就会跳转到详情页面
    watch(expandedRowKeys, (keys) => {
      if (keys.length) {
        const key = keys[0]
        router.push({ name: 'vigs-detail', params: { key } })
        expandedRowKeys.value = []
      }
    })

    // 在新标签页打开详情
    function openDetailPage(record: DataType) {
      console.log('openDetailPage record=', record)
      const rows = Object.entries(record)
        .map(([key, val]) => `<p><strong>${key}:</strong> ${val != null ? val : ''}</p>`)
        .join('\n')
      const html = `
        <!doctype html>
        <html><head>
          <meta charset="utf-8">
          <title>Record Details</title>
          <style>
            body { font-family: Arial, sans-serif; padding: 20px; }
            p { margin: 6px 0; }
            strong { color: #333; }
          </style>
        </head>
        <body>
          <h1>Details: ${record['Virus'] || ''}</h1>
          ${rows}
        </body>
        </html>`
      const blob = new Blob([html], { type: 'text/html' })
      const url = URL.createObjectURL(blob)
      window.open(url, '_blank')
      // 1 分钟后释放 URL
      setTimeout(() => URL.revokeObjectURL(url), 60_000)
    }

    //数据下载
     // 导出数据功能
    const exportData = () => {
      // 准备导出数据
      const exportColumns = displayedColumns.value
        .filter(col => col.key !== 'actions')
        .map(col => ({
          label: col.title,
          field: col.dataIndex || col.key
        }));

      // 准备数据内容
      const content = [exportColumns.map(col => col.label).join(',')];
      filteredDataSource.value.forEach(row => {
        content.push(
          exportColumns.map(col =>
            JSON.stringify(row[col.field] || '')
          ).join(',')
        );
      });

      // 生成CSV文件
      const status = exportFile(
        'vigs-data.csv',
        content.join('\r\n'),
        'text/csv'
      );

      if (status !== true) {
        $q.notify({
          message: '浏览器拒绝文件下载',
          color: 'negative',
          icon: 'warning'
        });
      }

    }

    return {
      allColumns,
      nonEmptyColumns,
      displayedColumns,
      filteredDataSource,
      tableSize,
      searchText,
      searchColumn,
      locale,
      selectedColumns,
      loading,
      visible,
      lightboxImgs,
      lightboxKey,
      showLightbox,
      hideLightbox,
      onSorterChange,
      expandedRowKeys, // v-model:expandedRowKeys 绑定
      pagination,
      openDetailPage,
      exportData,
      saveSearch,
      searchHistory,
      applySearch,
      removeSearchHistory, // 新添加的删除方法
      transformedData,
      onSearchInput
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
  justify-content: space-between;
  align-items: center;
}

.search-column-select {
  width: 180px;
  border-right: 1px solid #dcdfe6;
  border-radius: 0;
}

.size-controls,
.column-controls {
  display: flex;
  align-items: center;
}

.column-select {
  margin-left: 10px;
  width: 200px;
}

.chart-section-wrapper {
  /* 横向滚动的外层不用改 */
  overflow-x: auto;
  padding: 10px 0;
}

/* 把原来的横向 flex 换成纵向 flex */
.chart-row {
  display: flex;
  flex-direction: column; /* 改成纵向堆叠 */
  gap: 20px; /* 每行间距 */
}

/* 每个图表占满整行 */
.chart-col {
  width: 100%; /* 撑满父容器宽度 */
  /* 删除或注释掉原来的 flex 相关设置：
     flex: 0 0 auto;
     width: 1000px;
  */
}

/* HIGS 介绍卡片 */
.card{
  border-radius: 16px;
  width: 100%;
  overflow: hidden;
  box-shadow: 0 8px 25px rgba(0, 0, 0, 0);
  background:white;
  transition: all 0.4s cubic-bezier(0.175,0.885,0.32,1.275);
}

.container{
  max-width: 100%;
  width: 100%;
  margin: 0 auto;
}

.a{
  text-decoration : none;
}

.rounded-border {
  border: 1px solid #e0e0e0;
  border-radius: 10px;
  box-shadow: 0 4px 6px rgba(0, 0, 0, 0.05);
}

.PictureContainer{
  width:80%;
  height:80%;
  margin:0 auto
}

.export-btn {
  padding: 6px 16px;
  font-weight: 500;
}


/* 搜索历史与记录 */

.history-container {
  display: flex;
  gap: 15px;
  flex-wrap: wrap;
  position: relative;
  min-height: 20px;
  padding: 10px 0 20px 0;
}

.item-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 10px;
}

.search-type {
  font-weight: 600;
  font-size: 1.1rem;
  color: #2e7d32;
}

.search-content {
  font-size: 1.1rem;
  line-height: 1.6;
  color: #1b5e20;
}



.history-tag {
  padding: 6px 16px;
  border-radius: 12px;
  font-size: 12px;
  font-weight: 500;
  transition: all 0.3s;
  cursor: pointer;
  display: flex;
  align-items: center;
  justify-content: center;
  box-shadow: 0 3px 8px rgba(0, 0, 0, 0.1);
}

.history-tag.label {
  background: #2e7d32;
  color: white;
  position: relative;
  padding-right: 45px;
}

.history-tag.label::after {
  content: "›";
  position: absolute;
  right: 20px;
  font-size: 24px;
  font-weight: 600;
}

.history-tag.record {
  background: #f5f5f5;
  color: #333;
  border: 1px solid #e0e0e0;
}

.history-tag.record:hover {
  background: #eeeeee;
  transform: translateY(-3px);
  box-shadow: 0 5px 12px rgba(0, 0, 0, 0.15);
}

.history-tag .q-icon {
  margin-left: 8px;
  opacity: 0.7;
  transition: opacity 0.3s;
}

.history-tag .q-icon:hover {
  opacity: 1;
}

.info-item {
  position: relative;
  padding-left: 30px;
  margin-bottom: 18px;
  font-size: 1.05rem;
  line-height: 1.6;
  color: #444;
}

.search-input {
  padding: 8px 12px;
  border: 1px solid #dcdfe6;
  border-radius: 4px;
  outline: none;
}

.search-input:focus {
  border-color: #409eff;
}

/* 表格自适应样式 */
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

/* 为热力图容器添加明确的高度设置 */
.heatmap-card .heatmap-container {
  height: 500px;
  min-height: 500px;
}
</style>