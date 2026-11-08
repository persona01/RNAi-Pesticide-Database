<template>
  <div
    v-if="view"
    class="reading-progress"
    :class="[{ compact }, `tone-${view.tone}`]"
    role="status"
    aria-live="polite"
  >
    <div v-if="!compact" class="reading-head">
      <span class="reading-title">{{ title || 'Reading paper' }}</span>
      <span v-if="view.active" class="reading-elapsed">Elapsed {{ elapsed }}</span>
    </div>
    <div class="reading-state">
      <span class="reading-label">{{ view.label }}</span>
      <span v-if="view.detail" class="reading-detail">· {{ view.detail }}</span>
      <span v-if="!compact && view.percent !== null" class="reading-percent">{{ view.percent }}%</span>
    </div>
    <q-linear-progress
      class="reading-bar"
      size="6px"
      rounded
      track-color="green-1"
      color="primary"
      :value="(view.percent ?? 0) / 100"
      :indeterminate="view.active && view.percent === null"
    />
    <div v-if="!compact" class="reading-foot">
      <span class="reading-meta">{{ view.active ? 'updates every 2s' : 'finished' }}</span>
      <q-btn v-if="view.active" flat dense size="sm" label="Stop extraction" @click="emit('cancel')" />
    </div>
    <p v-if="autoReport && view.active" class="reading-hint">
      The report will start automatically when reading finishes.
    </p>
  </div>
</template>

<script setup>
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { describeTask, formatElapsed } from './readerProgress.js'

const props = defineProps({
  task: { type: Object, default: null },
  title: { type: String, default: '' },
  compact: Boolean,
  autoReport: Boolean,
})
const emit = defineEmits(['cancel'])

const view = computed(() => describeTask(props.task))
const startedAt = ref(null)
const now = ref(Date.now())
let timer = null

const elapsed = computed(() => (startedAt.value ? formatElapsed(now.value - startedAt.value) : '0s'))

function stopTimer() {
  if (timer) clearInterval(timer)
  timer = null
}

watch(
  () => Boolean(view.value?.active),
  (active) => {
    if (active) {
      if (!startedAt.value) startedAt.value = Date.now()
      now.value = Date.now()
      if (!timer) timer = setInterval(() => { now.value = Date.now() }, 1000)
      return
    }
    stopTimer()
  },
  { immediate: true },
)

watch(
  () => props.task?.submissionId,
  () => { startedAt.value = null },
)

onBeforeUnmount(stopTimer)
</script>

<style scoped>
.reading-progress {
  border: 1px solid var(--ui-border);
  border-radius: 10px;
  background: #f7fbf9;
  padding: 10px 12px;
  min-width: 0;
}
.reading-progress.compact {
  border: none;
  background: transparent;
  padding: 4px 0 0;
}
.reading-head {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 12px;
  margin-bottom: 4px;
}
.reading-title { font-size: 13px; font-weight: 600; color: var(--ui-text); overflow-wrap: anywhere; }
.reading-elapsed { font-size: 12px; color: #607487; white-space: nowrap; }
.reading-state { display: flex; align-items: baseline; gap: 6px; font-size: 13px; line-height: 1.6; color: var(--ui-text); }
.reading-percent { margin-left: auto; color: #2f6f4f; font-variant-numeric: tabular-nums; }
.reading-detail { color: var(--ui-text-muted); font-size: 12px; }
.reading-bar { margin-top: 6px; }
.reading-foot { display: flex; align-items: center; justify-content: space-between; gap: 8px; margin-top: 4px; }
.reading-meta { font-size: 11px; color: #71817c; }
.reading-hint { margin: 6px 0 0; font-size: 12px; color: var(--ui-text-muted); }
.compact .reading-state { font-size: 12px; }
.compact .reading-detail { font-size: 11px; }
.tone-negative .reading-label { color: #a54838; }
.tone-positive .reading-label { color: #2f6f4f; }
.tone-muted .reading-label { color: #607487; }
</style>
