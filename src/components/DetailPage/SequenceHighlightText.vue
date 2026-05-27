<template>
  <span class="sequence-highlight">
    <template v-for="(segment, index) in segments" :key="`${index}-${segment.matched ? 'matched' : 'plain'}`">
      <span
        v-if="segment.matched"
        :id="highlightId && index === matchedSegmentIndex ? highlightId : undefined"
        class="sequence-highlight__matched"
      >
        {{ segment.text }}
      </span>
      <span v-else>
        {{ segment.text }}
      </span>
    </template>
  </span>
</template>

<script setup lang="ts">
import { computed, PropType } from 'vue'
import { buildSequenceSegments, type SequenceMatchRange } from '../../utils/sequenceHighlight'

const props = defineProps({
  sequence: {
    type: [String, null] as PropType<string | null>,
    default: ''
  },
  matchIndices: {
    type: Object as PropType<SequenceMatchRange>,
    default: null
  },
  highlightAll: {
    type: Boolean,
    default: false
  },
  highlightId: {
    type: String,
    default: ''
  }
})

const segments = computed(() => buildSequenceSegments(props.sequence, props.matchIndices, props.highlightAll))

const matchedSegmentIndex = computed(() => segments.value.findIndex((segment) => segment.matched))
</script>

<style scoped>
.sequence-highlight {
  display: inline-block;
  white-space: nowrap;
  word-break: normal;
  overflow-wrap: normal;
}

.sequence-highlight__matched {
  color: red;
  font-weight: bold;
}
</style>
