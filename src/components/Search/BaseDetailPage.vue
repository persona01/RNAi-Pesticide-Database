<template>
  <q-page class="detail-page" v-if="record">
    <h1 class="page-title">{{ title }}</h1>

    <div v-for="section in sections" :key="section.title" class="section-card">
      <h2 class="section-title">{{ section.title }}</h2>
      <table class="detail-table">
        <tbody>
          <tr
            v-for="field in section.fields"
            :key="field.key"
          >
            <th>{{ field.label }}</th>
            <td>
              <!-- 图片类型 -->
              <template
                v-if="
                  field.key.includes('Image') &&
                  getImagePath(record.ID, field.key)
                "
              >
                <img
                  :src="getImagePath(record.ID, field.key)"
                  :alt="field.label"
                  class="structure-image"
                  @error="handleImageError"
                  @load="handleImageLoad"
                />
              </template>
              <!-- RNA Structure 合并显示 (表格形式) -->
              <template
                v-else-if="
                  field.key === 'Secondary Structure' &&
                  (record['mRNA Sequence'] || record['mRNA  Sequence'])
                "
              >
                <RNAStructureTable
                  :sequence="record['mRNA Sequence'] || record['mRNA  Sequence']"
                  :MFE="record['MFE Secondary Structure']"
                  :Centroid="record['Centroid Secondary Structure']"
                />
              </template>
              <!-- 结构文本类型 -->
              <template
                v-else-if="field.key.includes('Structure') && record[field.key]"
              >
                <pre class="structure-text">{{ record[field.key] }}</pre>
              </template>
              <!-- Structure Image 类型 (合并显示, 动态渲染) -->
              <template v-else-if="field.key === 'Structure Image'">
                <div class="structure-images-container row q-col-gutter-md">
                  <div class="col-6 text-center">
                    <template v-if="record['MFE Secondary Structure'] && (record['mRNA Sequence'] || record['mRNA  Sequence'])">
                      <RNAStructureGraph
                        :sequence="record['mRNA Sequence'] || record['mRNA  Sequence']"
                        :structure="record['MFE Secondary Structure']"
                        :match-indices="matchIndices"
                        title="MFE"
                      />
                    </template>
                    <template v-else>
                      <img
                        :src="getImagePath(record.ID, 'MFE Secondary Structure Image')"
                        alt="MFE Secondary Structure Image"
                        class="structure-image"
                        @error="handleImageError"
                        @load="handleImageLoad"
                      />
                    </template>
                    <div class="q-mt-sm flex justify-center items-center">
                      <q-icon name="help_outline" size="24px" color="grey-6" class="q-mr-xs cursor-pointer">
                        <q-tooltip class="bg-grey-9 text-body2" anchor="top middle" self="bottom middle" :offset="[10, 10]">
                          Green: non-matching sequences; Red: matching sequences
                        </q-tooltip>
                      </q-icon>
                      MFE Secondary Structure
                    </div>
                  </div>
                  <div class="col-6 text-center">
                    <template v-if="record['Centroid Secondary Structure'] && (record['mRNA Sequence'] || record['mRNA  Sequence'])">
                      <RNAStructureGraph
                        :sequence="record['mRNA Sequence'] || record['mRNA  Sequence']"
                        :structure="record['Centroid Secondary Structure']"
                        :match-indices="matchIndices"
                        title="Centroid"
                      />
                    </template>
                    <template v-else>
                      <img
                        :src="getImagePath(record.ID, 'Centroid Secondary Structure Image')"
                        alt="Centroid Secondary Structure Image"
                        class="structure-image"
                        @error="handleImageError"
                        @load="handleImageLoad"
                      />
                    </template>
                    <div class="q-mt-sm flex justify-center items-center">
                      <q-icon name="help_outline" size="24px" color="grey-6" class="q-mr-xs cursor-pointer">
                        <q-tooltip class="bg-grey-9 text-body2" anchor="top middle" self="bottom middle" :offset="[10, 10]">
                          Green: non-matching sequences; Red: matching sequences
                        </q-tooltip>
                      </q-icon>
                      Centroid Secondary Structure
                    </div>
                  </div>
                </div>
              </template>

              <!-- RNA sequence 类型 (横向滚动) -->
              <template v-else-if="['RNA Sequence', 'mRNA Sequence', 'mRNA  Sequence'].includes(field.key) && record[field.key]">
                <div class="rna-sequence-container">
                  <span v-if="['mRNA Sequence', 'mRNA  Sequence'].includes(field.key) && highlightedmRNA" v-html="highlightedmRNA"></span>
                  <span v-else>{{ record[field.key] }}</span>
                </div>
              </template>
              <!-- Reference 链接类型 -->
              <template v-else-if="field.key === 'Reference' && record[field.key]">
                <a
                  v-if="record.DOI && record.DOI.trim()"
                  :href="record.DOI.trim().startsWith('http') ? record.DOI.trim() : 'https://doi.org/' + record.DOI.trim()"
                  target="_blank"
                  rel="noopener noreferrer"
                >
                  {{ record[field.key] }}
                </a>
                <template v-else>
                  {{ record[field.key] }}
                </template>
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
                <span
                  :class="{
                    'text-italic': [
                      'Target Pest',
                      'Pest Order',
                      'Transgenic Plant',
                      'Microbe',
                      'Virus',
                      'Plant Name',
                      'Microbe Name',
                      'Virus Name',
                    ].includes(field.key) ||
                    ['Plant Name', 'Microbe Name', 'Virus Name', 'plant name'].includes(
                      field.label
                    ),
                  }"
                >
                  {{
                    record[field.key] != null && record[field.key] !== ''
                      ? record[field.key]
                      : 'N/A'
                  }}
                </span>
              </template>
            </td>
          </tr>
        </tbody>
      </table>
    </div>

    <button @click="goBack" class="back-button">← Back</button>
  </q-page>
</template>

<script lang="ts">
import {
  defineComponent,
  shallowRef,
  ref,
  onMounted,
  onBeforeUnmount,
  nextTick,
  PropType,
} from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { fetchRecord, highlightSequence } from '../../api/api.js'
import { clearCache } from '../../utils/cacheManager.js'
import RNAStructureTable from './composables/RNAStructureTable.vue'
import RNAStructureGraph from './composables/RNAStructureGraph.vue'

// 通用的 DataType 定义
type DataType = { [key: string]: any }

export default defineComponent({
  name: 'BaseDetailPage',
  components: {
    RNAStructureTable,
    RNAStructureGraph,
  },
  props: {
    title: {
      type: String,
      required: true,
    },
    tableName: {
      type: String,
      required: true,
    },
    sections: {
      type: Array as PropType<any[]>,
      required: true,
    },
    backRoute: {
      type: String,
      required: true,
    },
    imageTypePrefix: {
      type: String,
      required: true, // e.g., 'HIGS', 'MIGS'
    },
  },
  setup(props) {
    const route = useRoute()
    const router = useRouter()
    const key = route.params.key as string

    // 使用 shallowRef 存储单条记录以跳过 Vue 的深层响应式代理（极大提升长序列渲染性能）
    const record = shallowRef<DataType>({} as DataType)
    const highlightedmRNA = ref<string>('')
    const matchIndices = ref<{ start: number, end: number } | null>(null)

    onMounted(async () => {
      try {
        const result = await fetchRecord(props.tableName, parseInt(key))
        if (result.data) {
          record.value = { key, ...result.data }
          
          // 如果同时存在 RNA Sequence 和 mRNA Sequence，请求高亮 API
          const rnaSeq = record.value['RNA Sequence']
          const mrnaSeq = record.value['mRNA Sequence'] || record.value['mRNA  Sequence']
          if (rnaSeq && mrnaSeq) {
            try {
              const highlightRes = await highlightSequence(rnaSeq, mrnaSeq);
              if (highlightRes) {
                if (highlightRes.highlighted_sequence) {
                  highlightedmRNA.value = highlightRes.highlighted_sequence;
                }
                
                if (highlightRes.match_start !== -1) {
                  matchIndices.value = {
                    start: highlightRes.match_start,
                    end: highlightRes.match_end
                  };
                }

                // 等待 DOM 更新后，自动滚动到红色高亮位置
                nextTick(() => {
                  const highlightedSpan = document.getElementById('highlighted-seq')
                  if (highlightedSpan) {
                    const container = highlightedSpan.closest('.rna-sequence-container')
                    if (container) {
                      // 计算高亮 span 在容器内的偏移，居中显示
                      const spanLeft = highlightedSpan.offsetLeft
                      const spanWidth = highlightedSpan.offsetWidth
                      const containerWidth = container.clientWidth
                      const scrollTarget = spanLeft - containerWidth / 2 + spanWidth / 2
                      container.scrollTo({
                        left: Math.max(0, scrollTarget),
                        behavior: 'smooth'
                      })
                    }
                  }
                })
              }
            } catch (blurErr) {
              console.error('[BaseDetailPage] Failed to fetch highlighted sequence:', blurErr)
            }
          }
        }
      } catch (err) {
        console.error(`[BaseDetailPage] Failed to load record ${key}:`, err)
      }
    })

    // 返回上一页
    const goBack = () => {
      // 优先返回历史记录上一页，兼容从 BLAST 或直接 URL 进入的场景
      if (window.history.length > 1) {
        router.back()
      } else {
        router.push(props.backRoute)
      }
    }

    // 图片加载错误处理
    const handleImageError = (event: any) => {
      console.error('图片加载失败:', event.target.src)
    }

    // 图片加载成功处理
    const handleImageLoad = (event: any) => {
      console.log('图片加载成功:', event.target.src)
    }

    // 获取图片路径
    const getImagePath = (id: string, fieldName: string) => {
      // 只处理图像字段
      if (!fieldName.includes('Image')) {
        return ''
      }

      // 根据字段名确定图片类型
      let imageType = ''
      if (fieldName.includes('MFE') && fieldName.includes('Image')) {
        imageType = 'MFE'
      } else if (
        fieldName.includes('Centroid') &&
        fieldName.includes('Image')
      ) {
        imageType = 'Centroid'
      }

      // 如果无法确定图片类型，则返回空
      if (!imageType) {
        return ''
      }

      // 构建图片路径 (使用完整的public路径)
      // 修复ID中的空格问题
      const cleanId = id ? id.trim() : ''
      const imagePath = `/picture/prediction/${props.imageTypePrefix}/${cleanId}-${imageType}.png`
      return imagePath
    }

    return {
      record,
      highlightedmRNA,
      matchIndices,
      goBack,
      getImagePath,
      handleImageError,
      handleImageLoad,
    }
  },
})
</script>

<style scoped>
.detail-page {
  width: 85%;
  margin: 0 auto;
  padding: 24px;
  font-size: 1.25rem;
}

.page-title {
  font-size: 2.5rem;
  text-align: center;
  margin-bottom: 1.5rem;
}

.section-card {
  background: #fff;
  border: 1px solid #e0e0e0;
  border-radius: 8px;
  padding: 8px 16px 16px;
  margin-bottom: 1.5rem;
  box-shadow: 0 2px 4px rgba(0, 0, 0, 0.05);
}

.section-title {
  font-size: 1.56rem;
  font-weight: bold;
  margin-top: 0;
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
  font-size: 17.5px;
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
  background-color: #f8f8f8;
  padding: 10px;
  border-radius: 4px;
  max-height: 300px;
  overflow: auto;
  font-size: 15px;
  white-space: pre-wrap;
  word-break: break-all;
  width: 100%;
  box-sizing: border-box;
}

.rna-sequence-container {
  overflow-x: auto;
  white-space: nowrap;
  max-width: 100%;
  padding: 8px 0;
  scroll-behavior: smooth;
}

/* 自定义滚动条样式 */
.rna-sequence-container::-webkit-scrollbar {
  height: 4px; /* 默认高度 */
}

.rna-sequence-container:hover::-webkit-scrollbar {
  height: 12px; /* 悬浮时高度变为 3 倍 */
}

.rna-sequence-container::-webkit-scrollbar-track {
  background: #f1f1f1;
  border-radius: 6px;
}

.rna-sequence-container::-webkit-scrollbar-thumb {
  background: #ccc;
  border-radius: 6px;
  border: 2px solid transparent; /* 保持内容间距 */
  background-clip: content-box;
}

.rna-sequence-container::-webkit-scrollbar-thumb:hover {
  background: #666; /* 悬浮时变为深灰色 */
}
</style>
