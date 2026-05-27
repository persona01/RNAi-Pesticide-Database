<template>
  <div
    ref="scrollContainer"
    class="rna-structure-table-container"
    @scroll="handleScroll"
    v-if="sequence && (MFE || Centroid)"
  >
    <div :style="contentStyle">
      <table class="rna-structure-table">
        <tbody>
          <!-- mRNA Row -->
          <tr>
            <td class="row-header">mRNA</td>
            <td
              v-if="startIndex > 0"
              :style="{ minWidth: `${startIndex * CELL_WIDTH}px`, padding: 0, border: 'none' }"
            ></td>
            <td
              v-for="(char, index) in visibleSequence"
              :key="`seq-${startIndex + index}`"
              class="seq-char"
              :class="{ 'seq-char--matched': isMatched(startIndex + index + 1) }"
            >
              {{ char }}
            </td>
            <td
              v-if="endIndex < sequence.length"
              :style="{ minWidth: `${(sequence.length - endIndex) * CELL_WIDTH}px`, padding: 0, border: 'none' }"
            ></td>
          </tr>
          <!-- MFE Row -->
          <tr>
            <td class="row-header">MFE</td>
            <td
              v-if="startIndex > 0"
              :style="{ minWidth: `${startIndex * CELL_WIDTH}px`, padding: 0, border: 'none' }"
            ></td>
            <td
              v-for="(char, index) in visibleMFE"
              :key="`str-mfe-${startIndex + index}`"
              class="str-char"
            >
              {{ char }}
            </td>
            <td
              v-if="endIndex < MFE.length"
              :style="{ minWidth: `${(MFE.length - endIndex) * CELL_WIDTH}px`, padding: 0, border: 'none' }"
            ></td>
          </tr>
          <!-- Centroid Row -->
          <tr>
            <td class="row-header">Centroid</td>
            <td
              v-if="startIndex > 0"
              :style="{ minWidth: `${startIndex * CELL_WIDTH}px`, padding: 0, border: 'none' }"
            ></td>
            <td
              v-for="(char, index) in visibleCentroid"
              :key="`str-centroid-${startIndex + index}`"
              class="str-char"
            >
              {{ char }}
            </td>
            <td
              v-if="endIndex < Centroid.length"
              :style="{ minWidth: `${(Centroid.length - endIndex) * CELL_WIDTH}px`, padding: 0, border: 'none' }"
            ></td>
          </tr>
        </tbody>
      </table>
    </div>
  </div>
</template>

<script lang="ts">
import { defineComponent, ref, computed, onMounted, onUnmounted, PropType } from 'vue'

export default defineComponent({
  name: 'RNAStructureTable',
  props: {
    sequence: {
      type: String,
      required: true,
    },
    matchIndices: {
      type: Object as PropType<{ start: number; end: number } | null>,
      default: null,
    },
    MFE: {
      type: String,
      required: true,
    },
    Centroid: {
      type: String,
      required: true,
    },
  },
  setup(props) {
    const CELL_WIDTH = 36 // 20px min-width + 16px padding
    const BUFFER = 10 // Extra cells to render outside view

    const scrollContainer = ref<HTMLElement | null>(null)
    const scrollLeft = ref(0)
    const containerWidth = ref(0)

    const handleScroll = () => {
      if (scrollContainer.value) {
        scrollLeft.value = scrollContainer.value.scrollLeft
      }
    }

    const updateContainerWidth = () => {
      if (scrollContainer.value) {
        containerWidth.value = scrollContainer.value.clientWidth
      }
    }

    onMounted(() => {
      updateContainerWidth()
      window.addEventListener('resize', updateContainerWidth)
    })

    onUnmounted(() => {
      window.removeEventListener('resize', updateContainerWidth)
    })

    const startIndex = computed(() => {
      return Math.max(0, Math.floor(scrollLeft.value / CELL_WIDTH) - BUFFER)
    })

    const endIndex = computed(() => {
      const visibleCount = Math.ceil(containerWidth.value / CELL_WIDTH)
      return Math.min(props.sequence.length, startIndex.value + visibleCount + BUFFER * 2)
    })

    const visibleSequence = computed(() => (props.sequence || '').slice(startIndex.value, endIndex.value))
    const visibleMFE = computed(() => (props.MFE || '').slice(startIndex.value, endIndex.value))
    const visibleCentroid = computed(() => (props.Centroid || '').slice(startIndex.value, endIndex.value))

    const isMatched = (cellIndex: number) => {
      if (!props.matchIndices) {
        return false
      }

      return cellIndex >= props.matchIndices.start && cellIndex <= props.matchIndices.end
    }

    const contentStyle = computed(() => ({
      width: `${props.sequence.length * CELL_WIDTH + 80}px`, // +80 for row-header offset
      position: 'relative' as const
    }))

    return {
      scrollContainer,
      handleScroll,
      startIndex,
      endIndex,
      visibleSequence,
      visibleMFE,
      visibleCentroid,
      isMatched,
      contentStyle,
      CELL_WIDTH
    }
  },
})
</script>

<style scoped>
.rna-structure-table-container {
  overflow-x: auto;
  max-width: 100%;
  padding: 8px 0;
  position: relative;
}

.rna-structure-table {
  border-collapse: collapse;
  white-space: nowrap;
  table-layout: fixed; /* Crucial for virtualization stability */
}

.rna-structure-table td {
  padding: 4px 8px;
  border: 1px solid #ddd;
  text-align: center;
  box-sizing: border-box;
}

.rna-structure-table .row-header {
  font-weight: bold;
  background-color: #f5f5f5;
  position: sticky;
  left: 0;
  z-index: 10;
  width: 80px;
  min-width: 80px;
}

.rna-structure-table .seq-char,
.rna-structure-table .str-char {
  background-color: #d1f2eb;
  width: 36px;
  min-width: 36px;
  max-width: 36px;
  font-family: monospace;
}

.rna-structure-table .seq-char--matched {
  color: red;
  font-weight: bold;
}
</style>
