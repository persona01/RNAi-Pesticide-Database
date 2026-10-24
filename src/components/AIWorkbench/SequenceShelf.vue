<template>
  <section class="sequence-shelf" aria-label="Sequence list">
    <h2>Sequences</h2>
    <p v-if="!records.length" class="empty">Imported sequences will appear here.</p>
    <div v-for="item in pageRecords" :key="item.key" class="sequence-item"
      :draggable="!disabled && !item.invalid" @dragstart="startDrag($event, item)">
      <div class="sequence-heading">
        <span class="sequence-id">{{ item.material.title }} · {{ item.record.record }}</span>
        <q-btn flat dense size="sm" icon="add_comment" aria-label="Add to chat"
          :disable="disabled || item.invalid" @click="emit('attach', item.ref)" />
      </div>
      <div class="sequence-preview">{{ item.record.normalized_sequence.slice(0, 10) }}{{ item.record.length > 10 ? '…' : '' }}</div>
      <div class="sequence-details">
        <span>{{ item.record.length }} nt</span>
        <q-select :model-value="item.chosen" :options="classOptions" emit-value map-options dense borderless
          label="Unclassified" :disable="disabled || item.invalid"
          @update:model-value="value => emit('change-class', item.ref, value)" />
      </div>
      <div v-if="item.userSelected" class="class-note">Set by user{{ item.chosen !== item.inferred ? '; differs from length-based classification' : '' }}</div>
      <div v-else-if="item.chosen !== 'unclassified'" class="class-note">Tentative classification based on length only</div>
      <div v-if="item.invalid" class="class-note error">Sequence contains invalid characters and cannot be added to chat.</div>
    </div>
    <q-pagination v-if="records.length > 10" v-model="page" :max="Math.ceil(records.length / 10)"
      :max-pages="5" boundary-numbers size="sm" class="q-mt-sm" />
  </section>
</template>

<script setup>
import { computed, ref, watch } from 'vue'
import { previewSequence } from './materialImport.js'

const props = defineProps({ materials: { type: Array, required: true }, disabled: Boolean })
const emit = defineEmits(['change-class', 'attach'])
const page = ref(1)
const classOptions = [
  { label: 'Use length-based classification', value: 'auto' },
  { label: 'siRNA', value: 'siRNA' },
  { label: 'dsRNA', value: 'dsRNA' },
  { label: 'Unclassified', value: 'unclassified' },
]
const records = computed(() => props.materials.filter(material => material.kind === 'sequence').flatMap(material => {
  try {
    return previewSequence(material.source).records.map(record => {
      const inferred = record.length >= 18 && record.length <= 50 ? 'siRNA' : record.length > 100 ? 'dsRNA' : 'unclassified'
      return {
        key: `${material.id}:${record.record}`, material, record, inferred,
        chosen: material.source.record_types?.[String(record.record)] || inferred,
        userSelected: Object.hasOwn(material.source.record_types || {}, String(record.record)),
        invalid: !record.length || record.invalid_chars.length > 0,
        ref: { material_id: material.id, record_id: String(record.record) },
      }
    })
  } catch { return [] }
}))
const pageRecords = computed(() => records.value.slice((page.value - 1) * 10, page.value * 10))
watch(() => records.value.length, count => { if ((page.value - 1) * 10 >= count) page.value = 1 })
function startDrag(event, item) {
  if (props.disabled || item.invalid) { event.preventDefault(); return }
  event.dataTransfer.effectAllowed = 'copy'
  event.dataTransfer.setData('application/x-workbench-sequence', JSON.stringify(item.ref))
}
</script>

<style scoped>
.sequence-shelf { margin-top: 14px; padding: 14px; background: white; border: 1px solid #dfe8e3; border-radius: 16px; }
.sequence-shelf h2 { margin: 0 0 8px; font-size: 18px; }
.empty, .class-note { color: #60756c; font-size: 12px; }
.sequence-item { border-top: 1px solid #e7ece9; padding: 9px 0; cursor: grab; }
.sequence-heading, .sequence-details { display: flex; align-items: center; justify-content: space-between; gap: 8px; }
.sequence-id { overflow: hidden; white-space: nowrap; text-overflow: ellipsis; font-weight: 600; }
.sequence-preview { font-family: monospace; letter-spacing: .04em; }
.sequence-details :deep(.q-field) { min-width: 125px; }
.error { color: #b42318; }
</style>
