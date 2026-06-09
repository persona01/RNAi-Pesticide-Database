<template>
  <q-page class="detail-page" v-if="record">
    <h2 class="page-title">{{ title }}</h2>
    <div class="record-id-block">ID: {{ record.ID || 'N/A' }}</div>

    <div v-for="section in displaySections" :key="section.title" class="section-card">
      <h2 class="section-title">{{ section.title }}</h2>
      <table class="detail-table">
        <tbody>
          <tr
            v-for="field in section.fields"
            :key="field.key"
          >
            <th>
              <q-icon
                v-if="['Knockdown Efficiency', 'RNAi Efficiency on Phenotype'].includes(field.key)"
                name="help_outline"
                size="24px"
                color="grey-6"
                class="q-mr-xs cursor-pointer"
              >
                <q-tooltip :delay="0" class="bg-grey-9 text-body2" anchor="top middle" self="bottom middle" :offset="[10, 10]">
                  Low??40%?Medium?40%-80%?High??80%
                </q-tooltip>
              </q-icon>

              <!-- Sequence/Accession Tooltip -->
              <q-icon
                v-if="['RNA Pesticide sequence', 'Target mRNA Sequence', 'GenBank/Accession'].includes(field.label)"
                name="help_outline"
                size="24px"
                color="grey-6"
                class="q-mr-xs cursor-pointer"
              >
                <q-tooltip :delay="0" class="bg-grey-9 text-body2" anchor="top middle" self="bottom middle" :offset="[10, 10]">
                  *?The paper does not provide the relevant information, which was retrieved and obtained by the database staff
                </q-tooltip>
              </q-icon>

              <q-icon
                v-if="['Target mRNA Sequence', 'mRNA Sequence', 'mRNA  Sequence'].includes(field.key)"
                name="help_outline"
                size="24px"
                color="grey-6"
                class="q-mr-xs cursor-pointer"
              >
                <q-tooltip :delay="0" class="bg-grey-9 text-body2" anchor="top middle" self="bottom middle" :offset="[10, 10]">
                  The red part represents the region matched with the RNA Pesticide sequence.
                </q-tooltip>
              </q-icon>

              {{ field.label }}
            </th>
            <td>

              
              <template
                v-if="
                  field.key === 'Secondary Structure' &&
                  getMrnaSequence(record)
                "
              >
                <RNAStructureTable
                  :sequence="normalizeSequenceDisplay(getMrnaSequence(record))"
                  :match-indices="matchIndices"
                  :MFE="record['MFE Secondary Structure']"
                  :Centroid="record['Centroid Secondary Structure']"
                />
              </template>
              
              <template
                v-else-if="field.key.includes('Structure') && record[field.key]"
              >
                <pre class="structure-text">{{ record[field.key] }}</pre>
              </template>
              
              <template v-else-if="field.key === 'Structure Image'">
                <div class="structure-images-container row q-col-gutter-md">
                  <div class="col-6 text-center">
                    <template v-if="record['MFE Secondary Structure'] && getMrnaSequence(record)">
                      <div class="structure-graph-shell">
                        <RNAStructureGraph
                          v-if="graphRenderStates.mfe.isVisible"
                          :sequence="normalizeSequenceDisplay(getMrnaSequence(record))"
                          :structure="record['MFE Secondary Structure']"
                          :match-indices="matchIndices"
                          title="MFE"
                        />
                        <button
                          v-if="shouldShowGraphOverlay('mfe')"
                          type="button"
                          class="structure-overlay"
                          @click="revealGraph('mfe')"
                        >
                          {{ graphOverlayMessage }}
                        </button>
                      </div>
                    </template>
                    <template v-else>
                      <div class="q-pa-md text-grey-6 text-caption">No structural data available for dynamic visualization</div>
                    </template>
                    <div class="q-mt-sm flex justify-center items-center">
                      <q-icon name="help_outline" size="24px" color="grey-6" class="q-mr-xs cursor-pointer">
                        <q-tooltip :delay="0" class="bg-grey-9 text-body2" anchor="top middle" self="bottom middle" :offset="[10, 10]">
                          Green: siRNA targeting sequences; Red: un-targeting sequences
                        </q-tooltip>
                      </q-icon>
                      MFE Secondary Structure
                    </div>
                  </div>
                  <div class="col-6 text-center">
                    <template v-if="record['Centroid Secondary Structure'] && getMrnaSequence(record)">
                      <div class="structure-graph-shell">
                        <RNAStructureGraph
                          v-if="graphRenderStates.centroid.isVisible"
                          :sequence="normalizeSequenceDisplay(getMrnaSequence(record))"
                          :structure="record['Centroid Secondary Structure']"
                          :match-indices="matchIndices"
                          title="Centroid"
                        />
                        <button
                          v-if="shouldShowGraphOverlay('centroid')"
                          type="button"
                          class="structure-overlay"
                          @click="revealGraph('centroid')"
                        >
                          {{ graphOverlayMessage }}
                        </button>
                      </div>
                    </template>
                    <template v-else>
                      <div class="q-pa-md text-grey-6 text-caption">No structural data available for dynamic visualization</div>
                    </template>
                    <div class="q-mt-sm flex justify-center items-center">
                      <q-icon name="help_outline" size="24px" color="grey-6" class="q-mr-xs cursor-pointer">
                        <q-tooltip :delay="0" class="bg-grey-9 text-body2" anchor="top middle" self="bottom middle" :offset="[10, 10]">
                          Green: non-matching sequences; Red: matching sequences
                        </q-tooltip>
                      </q-icon>
                      Centroid Secondary Structure
                    </div>
                  </div>
                </div>
              </template>

              
              <template v-else-if="['RNA Pesticide sequence', 'Target mRNA Sequence', 'mRNA Sequence', 'mRNA  Sequence'].includes(field.key) && record[field.key]">
                <div class="rna-sequence-container">
                  <span
                    v-if="field.key === 'RNA Pesticide sequence'"
                    class="rna-pesticide-sequence"
                  >
                    {{ normalizeSequenceDisplay(record[field.key]) }}
                  </span>
                  <SequenceHighlightText
                    v-else-if="['Target mRNA Sequence', 'mRNA Sequence', 'mRNA  Sequence'].includes(field.key)"
                    :sequence="record[field.key]"
                    :match-indices="matchIndices"
                    highlight-id="highlighted-seq"
                  />
                </div>
              </template>
              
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
              
              <template v-else-if="field.type === 'link' && record[field.key]">
                <a
                  :href="field.prefix + record[field.key]"
                  target="_blank"
                  rel="noopener noreferrer"
                >
                  {{ record[field.key] }}
                </a>
              </template>
              
              <template v-else>
                <span
                  :class="{
                    'text-italic': [
                      'Target Pest',
                      'Target Gene',
                      'Pest Order',
                      'Transgenic Plant',
                      'Microbe',
                      'Virus',
                      'Plant Name',
                      'Microbe Name',
                      'Virus Name',
                    ].includes(field.key) ||
                    ['Plant Name', 'Microbe Name', 'Virus Name', 'plant name', 'Target Gene Name', 'Gene Name'].includes(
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

    <button @click="goBack" class="back-button">? Back</button>
  </q-page>
</template>

<script lang="ts">
import {
  defineComponent,
  shallowRef,
  computed,
  ref,
  reactive,
  onMounted,
  nextTick,
  PropType,
} from 'vue'
import { useRoute, useRouter, onBeforeRouteLeave } from 'vue-router'
import { fetchRecord, fetchTableSchema, highlightSequence } from '../../api/api.js'
import { measureAsync } from 'src/utils/perfTracker.js'
import RNAStructureTable from './RNAStructureTable.vue'
import RNAStructureGraph from './RNAStructureGraph.vue'
import SequenceHighlightText from './SequenceHighlightText.vue'

type DataType = { [key: string]: any }
type GraphKind = 'mfe' | 'centroid'
type GraphRenderState = {
  estimatedMs: number
  shouldAutoRender: boolean
  isVisible: boolean
}

const RNA_SEQUENCE_KEYS = ['RNA Pesticide sequence', 'Target mRNA Sequence', 'mRNA Sequence', 'mRNA  Sequence']
const AUTO_RENDER_THRESHOLD_MS = 1000

export default defineComponent({
  name: 'BaseDetailPage',
  components: {
    RNAStructureTable,
    RNAStructureGraph,
    SequenceHighlightText,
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
      default: () => [],
    },
    backRoute: {
      type: String,
      required: true,
    },
  },
  setup(props) {
    const route = useRoute()
    const router = useRouter()
    const key = route.params.key as string

    const schemaSections = shallowRef<any[]>([])
    const record = shallowRef<DataType | null>(null)
    const matchIndices = ref<{ start: number, end: number } | null>(null)
    const graphOverlayMessage = 'Sequence is too long, click to generate the structure graph.'
    const graphRenderStates = reactive<Record<GraphKind, GraphRenderState>>({
      mfe: {
        estimatedMs: 0,
        shouldAutoRender: false,
        isVisible: false,
      },
      centroid: {
        estimatedMs: 0,
        shouldAutoRender: false,
        isVisible: false,
      },
    })

    const normalizeSequenceDisplay = (value: unknown): string =>
      typeof value === 'string' ? value.toUpperCase() : ''

    const getSequence = (source: DataType, keys = RNA_SEQUENCE_KEYS): string | undefined => {
      for (const key of keys) {
        const value = source?.[key]
        if (typeof value === 'string' && value !== '') {
          return value
        }
      }
      return undefined
    }

    const getMrnaSequence = (source: DataType) =>
      getSequence(source, ['Target mRNA Sequence', 'mRNA Sequence', 'mRNA  Sequence'])

    const resetGraphRenderStates = () => {
      graphRenderStates.mfe = {
        estimatedMs: 0,
        shouldAutoRender: false,
        isVisible: false,
      }
      graphRenderStates.centroid = {
        estimatedMs: 0,
        shouldAutoRender: false,
        isVisible: false,
      }
    }

    const estimateStructureRenderMs = (sequence: unknown, structure: unknown) => {
      const normalizedSequence = typeof sequence === 'string' ? sequence.replace(/\s+/g, '') : ''
      const normalizedStructure = typeof structure === 'string' ? structure.replace(/\s+/g, '') : ''
      const sequenceLength = normalizedSequence.length
      const structureLength = normalizedStructure.length
      const effectiveLength = Math.max(sequenceLength, structureLength)

      if (!effectiveLength) {
        return 0
      }

      const baseCost = 120
      const linearCost = effectiveLength * 0.25
      const longSequencePenalty = Math.max(0, effectiveLength - 500) * 0.18
      const veryLongSequencePenalty = Math.max(0, effectiveLength - 2000) * 0.42
      return Math.round(baseCost + linearCost + longSequencePenalty + veryLongSequencePenalty)
    }

    const configureGraphRenderState = (kind: GraphKind, sequence: unknown, structure: unknown) => {
      const estimatedMs = estimateStructureRenderMs(sequence, structure)
      const shouldAutoRender = estimatedMs > 0 && estimatedMs <= AUTO_RENDER_THRESHOLD_MS

      graphRenderStates[kind] = {
        estimatedMs,
        shouldAutoRender,
        isVisible: shouldAutoRender,
      }
    }

    const revealGraph = (kind: GraphKind) => {
      if (graphRenderStates[kind].estimatedMs > 0) {
        graphRenderStates[kind].isVisible = true
      }
    }

    const shouldShowGraphOverlay = (kind: GraphKind) =>
      graphRenderStates[kind].estimatedMs > AUTO_RENDER_THRESHOLD_MS && !graphRenderStates[kind].isVisible

    const displaySections = computed(() =>
      (schemaSections.value.length ? schemaSections.value : props.sections)
        .map((section) => ({
          ...section,
          fields: (section.fields || []).filter((field) => field.key !== 'ID'),
        }))
        .filter((section) => section.fields.length > 0),
    )

    onMounted(async () => {
      try {
        const schemaResult = await measureAsync('detail schema', () => fetchTableSchema(props.tableName).catch((schemaErr) => {
          console.error(`[BaseDetailPage] Failed to load schema for ${props.tableName}:`, schemaErr)
          return null
        }), {
          metric: 'dataRequest',
          route: `${props.tableName}-detail`,
          scope: 'detail-init',
          label: 'detail schema',
          detail: 'detail schema loaded',
        })
        if (schemaResult?.sections?.length) {
          schemaSections.value = schemaResult.sections
        }

        const result = await measureAsync('detail record', () => fetchRecord(props.tableName, parseInt(key)), {
          metric: 'dataRequest',
          route: `${props.tableName}-detail`,
          scope: 'detail-init',
          label: 'detail record',
          detail: 'detail record loaded',
        })
        if (result.data) {
          record.value = { key, ...result.data }

          const rnaSeq = normalizeSequenceDisplay(getSequence(record.value))
          const mrnaSeq = normalizeSequenceDisplay(getMrnaSequence(record.value))

          configureGraphRenderState('mfe', mrnaSeq, record.value['MFE Secondary Structure'])
          configureGraphRenderState('centroid', mrnaSeq, record.value['Centroid Secondary Structure'])

          if (rnaSeq && mrnaSeq) {
            try {
              const highlightRes = await highlightSequence(rnaSeq, mrnaSeq);
              if (highlightRes) {
                if (highlightRes.match_start !== -1) {
                  matchIndices.value = {
                    start: highlightRes.match_start,
                    end: highlightRes.match_end
                  };
                } else {
                  matchIndices.value = null
                }

                nextTick(() => {
                  const highlightedSpan = document.getElementById('highlighted-seq')
                  if (highlightedSpan) {
                    const container = highlightedSpan.closest('.rna-sequence-container')
                    if (container) {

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

    onBeforeRouteLeave(() => {
      record.value = null
      resetGraphRenderStates()
    })

    const goBack = () => {

      if (window.history.length > 1) {
        router.back()
      } else {
        router.push(props.backRoute)
      }
    }



    return {
      record,
      matchIndices,
      displaySections,
      normalizeSequenceDisplay,
      getMrnaSequence,
      graphOverlayMessage,
      graphRenderStates,
      revealGraph,
      shouldShowGraphOverlay,
      goBack,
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
  font-weight: 600;
  text-align: center;
  margin-bottom: 0.5rem;
}

.record-id-block {
  text-align: center;
  font-size: 1.5rem;
  color: #808080;
  margin-bottom: 1.25rem;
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

.structure-graph-shell {
  position: relative;
  width: 100%;
  min-height: 400px;
}

.structure-overlay {
  position: absolute;
  inset: 0;
  display: flex;
  align-items: center;
  justify-content: center;
  width: 100%;
  min-height: 400px;
  padding: 24px;
  border: 1px solid #d7e0d0;
  border-radius: 8px;
  background:
    linear-gradient(135deg, rgba(235, 244, 228, 0.96), rgba(246, 249, 242, 0.98));
  color: #29422a;
  font-size: 1rem;
  line-height: 1.6;
  text-align: center;
  cursor: pointer;
  transition: background-color 0.2s ease, transform 0.2s ease, box-shadow 0.2s ease;
}

.structure-overlay:hover {
  background:
    linear-gradient(135deg, rgba(226, 238, 216, 0.98), rgba(241, 246, 235, 1));
  box-shadow: 0 12px 24px rgba(63, 95, 57, 0.12);
  transform: translateY(-1px);
}

.rna-sequence-container {
  overflow-x: auto;
  white-space: nowrap;
  max-width: 100%;
  padding: 8px 0;
  scroll-behavior: smooth;
}

.rna-pesticide-sequence {
  color: #000;
  white-space: nowrap;
}


.rna-sequence-container::-webkit-scrollbar {
  height: 4px; 
}

.rna-sequence-container:hover::-webkit-scrollbar {
  height: 12px; 
}

.rna-sequence-container::-webkit-scrollbar-track {
  background: #f1f1f1;
  border-radius: 6px;
}

.rna-sequence-container::-webkit-scrollbar-thumb {
  background: #ccc;
  border-radius: 6px;
  border: 2px solid transparent; 
  background-clip: content-box;
}

.rna-sequence-container::-webkit-scrollbar-thumb:hover {
  background: #666; 
}
</style>
