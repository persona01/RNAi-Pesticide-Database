<!-- src/pages/higs/HigsDetail.vue -->
<template>
  <div class="detail-page" v-if="record">
    <h1 class="page-title">MIGS Record Details</h1>

    <div v-for="section in sections" :key="section.title" class="section-card">
      <h2 class="section-title">{{ section.title }}</h2>
      <table class="detail-table">
        <tbody>
          <tr v-for="field in section.fields" :key="field.key" v-show="shouldShowField(field, record)">
            <th>{{ field.label }}</th>
            <td>
              <!-- 图片类型 -->
              <template v-if="field.key.includes('Image') && getImagePath(record.ID, field.key)">
                <img
                  :src="getImagePath(record.ID, field.key)"
                  :alt="field.label"
                  class="structure-image"
                  @error="handleImageError"
                  @load="handleImageLoad"
                />
              </template>
              <!-- 结构文本类型 -->
              <template v-else-if="field.key.includes('Structure') && record[field.key]">
                <pre class="structure-text">{{ record[field.key] }}</pre>
              </template>
              <!-- 链接类型 -->
              <template v-else-if="field.type === 'link' && record[field.key]">
                <a
                  :href="field.prefix + record[field.key]"
                  target="_blank"
                  rel="noopener noreferrer"
                >
                  {{ record[field.key] }}
                </a>
              </template>
              <!-- 默认文本 -->
              <template v-else>
                {{
                  record[field.key] != null && record[field.key] !== '' ? record[field.key] : '—'
                }}
              </template>
            </td>
          </tr>
        </tbody>
      </table>
    </div>

    <button @click="goBack" class="back-button"> ← Back </button>
  </div>
</template>

<script lang="ts">
import { defineComponent, computed, onMounted, onBeforeUnmount } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useTableData } from '../../utils/useTableData.js'
import { processCSVData } from '../../utils/processCSVData.js'
import type { DataType } from './Migscolumn.js'
import { clearCache } from '../../utils/cacheManager.js'

export default defineComponent({
  name: 'MigsDetail',
  setup() {
    const route = useRoute()
    const router = useRouter()
    const key = route.params.key as string

    const { filteredDataSource, loadData } = useTableData<DataType>('/data/MIGS.csv', (data) =>
      processCSVData(data, [
        'Codon for readthrough',
        'Noncanonical charged amino acids',
        'Readthrough mechanism',
      ]),
    )

    onMounted(async () => {
      await loadData()
    })

    // 组件卸载前清除缓存
    onBeforeUnmount(() => {
      clearCache();
    })

    const record = computed(
      () => filteredDataSource.value.find((r) => r.key === key) || ({} as DataType),
    )

    // 返回到对应的搜索页面
    const goBack = () => {
      router.push('/migs')
    }

    // 图片加载错误处理
    const handleImageError = (event: any) => {
      console.error('图片加载失败:', event.target.src);
    };

    // 图片加载成功处理
    const handleImageLoad = (event: any) => {
      console.log('图片加载成功:', event.target.src);
    };

    // 判断字段是否应该显示（解决空值隐藏问题）
    const shouldShowField = (field: any, record: DataType) => {
      // 对于图片字段，即使record[field.key]为空也应该显示，因为我们要显示图片
      if (field.key.includes('Image') || field.key.includes('Structure')) {
        // 检查是否有图片路径
        const imagePath = getImagePath(record.ID, field.key);
        // 如果有图片路径或者有文本内容，则显示该字段
        return imagePath || (record[field.key] !== null && record[field.key] !== undefined && record[field.key] !== '');
      }

      // 对于其他字段，保持原有的空值隐藏逻辑
      return record[field.key] !== null && record[field.key] !== undefined && record[field.key] !== '';
    };

    // 获取图片路径
    const getImagePath = (id: string, fieldName: string) => {
      // 只处理图像字段
      if (!fieldName.includes('Image')) {
        return '';
      }

      // 根据字段名确定图片类型
      let imageType = '';
      if (fieldName.includes('MFE') && fieldName.includes('Image')) {
        imageType = 'MFE';
      } else if (fieldName.includes('Centroid') && fieldName.includes('Image')) {
        imageType = 'Centroid';
      }

      // 如果无法确定图片类型，则返回空
      if (!imageType) {
        return '';
      }

      // 构建图片路径 (使用完整的public路径)
      // 修复ID中的空格问题
      const cleanId = id ? id.trim() : '';
      const imagePath = `/picture/prediction/MIGS/${cleanId}-${imageType}.png`;
      return imagePath;
    };

    // 每个 section 里 fields 用对象，支持自定义 label、type、prefix 等
    const sections = [
      {
        title: 'Microbe',
        fields: [
          { key: 'ID', label: 'ID' },
          { key: 'Microbe', label: 'Microbe Name' },
          { key: 'Microbe Category', label: 'Microbe Category'},
          { key: 'Expression Vector', label: 'Vector'},
          { key: 'Yield', label: 'Yield'},
        ],
      },
      {
        title: 'Target Pest',
        fields: [
          { key: 'Target Pest', label: 'Pest Name' },
          { key: 'Target Pest Order', label: 'Pest Order' },
          { key: 'Pest Developmental Stage', label: 'Developmental Stage' },
        ],
      },
      {
        title: 'dsRNA',
        fields: [
          { key: 'RNA Length (nt)', label: 'RNA Length (nt)' },
          { key: 'RNA Sequence', label: 'RNA Sequence' },
          { key: 'RNA Type', label: 'RNA Type' },
          { key: 'RNA Production Method', label: 'Production Method' },
        ],
      },
      {
        title: 'Target Gene',
        fields: [
          { key: 'Target Gene', label: 'Gene Name' },
          { key: 'Gene Type', label: 'Gene Type' },
          { key: 'Gene ID', label: 'Gene ID' },
        ],
      },
      {
        title: 'RNA prediction',
        fields: [
          { key: 'MFE Secondary Structure', label: 'MFE Secondary Structure' },
          { key: 'MFE Secondary Structure Image', label: 'MFE Secondary Structure Image' },
          { key: 'Centroid Secondary Structure', label: 'Centroid Secondary Structure' },
          { key: 'Centroid Secondary Structure Image', label: 'Centroid Secondary Structure Image' },
        ],
      },
      {
        title: 'Experimental Conditions',
        fields: [
          { key: 'Application Methods', label: 'Application Methods' },
          { key: 'Experimental Material', label: 'Experimental Material'},
          { key: 'Experimental Environment', label: 'Experimental Environment' },
          { key: 'Optimal Concentration', label: 'Optimal Concentration' },
          { key: 'Time to Onset', label: 'Time to Onset' },
          { key: 'Duration of Efficacy', label: 'Duration of Efficacy' },
        ],
      },
      {
        title: 'RNAi Effect',
        fields: [
          { key: 'Effect', label: 'Observed Effect' },
          {
            key: 'Efficiency（Low：＜40%；Medium：40%-80%；High：＞80%）',
            label: 'Efficiency',
          },
          {
            key: 'Experimental Result', label: 'Experimental Result',
          }
        ],
      },
      {
        title: 'Other',
        fields: [
          {
            key: 'Reference PMID',
            label: 'PubMed ID',
            type: 'link',
            prefix: 'https://pubmed.ncbi.nlm.nih.gov/',
          },
        ],
      },
    ]

    return {
      record,
      sections,
      goBack,
      getImagePath,
      shouldShowField,
      handleImageError,
      handleImageLoad
    }
  },
})
</script>

<style scoped>
.detail-page {
  max-width: 800px;
  margin: 0 auto;
  padding: 24px;
}

.page-title {
  font-size: 2rem;
  text-align: center;
  margin-bottom: 1.5rem;
}

.section-card {
  background: #fff;
  border: 1px solid #e0e0e0;
  border-radius: 8px;
  padding: 16px;
  margin-bottom: 1.5rem;
  box-shadow: 0 2px 4px rgba(0, 0, 0, 0.05);
}

.section-title {
  font-size: 1.25rem;
  margin-bottom: 0.75rem;
  color: #333;
  border-bottom: 1px solid #ddd;
  padding-bottom: 4px;
}

.detail-table {
  width: 100%;
  border-collapse: collapse;
  table-layout: fixed;
}

.detail-table th,
.detail-table td {
  padding: 8px 12px;
  border-bottom: 1px solid #f0f0f0;
}

.detail-table th {
  width: 30%;
  background-color: #fafafa;
  font-weight: 600;
  text-align: left;
}

.detail-table tr:last-child td {
  border-bottom: none;
}

.back-button {
  display: block;
  margin: 2rem auto 0;
  background-color: white;
  color: black;
  border-radius: 8px;
  box-shadow: 0 2px 4px rgba(0, 0, 0, 0.1);
  border: none;
  padding: 8px 16px;
  cursor: pointer;
  font-size: 14px;
}

.back-button:hover {
  box-shadow: 0 4px 8px rgba(0, 0, 0, 0.15);
}

.detail-table td {
  word-break: break-all;
  word-wrap: break-word;
  white-space: pre-wrap;
  overflow-wrap: break-word;
}

.structure-image {
  max-width: 100%;
  height: auto;
  display: block;
  margin: 10px 0;
  border-radius: 4px;
}

.structure-text {
  font-family: monospace;
  background-color: #f8f8f8;
  padding: 10px;
  border-radius: 4px;
  max-height: 300px;
  overflow: auto;
  font-size: 12px;
  white-space: pre-wrap;
  word-break: break-all;
  width: 100%;
  box-sizing: border-box;
}
</style>
