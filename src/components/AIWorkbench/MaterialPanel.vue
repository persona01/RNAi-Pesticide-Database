<template>
  <section class="material-panel" aria-label="Materials and local requests">
    <div class="row items-center justify-between q-mb-xs">
      <h2 class="text-h6 q-my-none">Materials</h2>
    </div>
    <div class="row q-col-gutter-xs q-mb-sm material-entries">
      <div class="col">
        <q-btn class="full-width" dense outline icon="description" label="Paper" :disable="disabled" :aria-expanded="panel === 'paper'" @click="openAdd" />
      </div>
      <div class="col">
        <q-btn class="full-width" dense outline icon="science" label="Experiment" :disable="disabled" :aria-expanded="panel === 'experiment'" @click="openExperiment" />
      </div>
    </div>
    <p class="text-caption text-grey-7">
      Select the materials and requests for the next analysis. Viewing a material does not change the current selection.
    </p>

    <div v-if="panel" class="material-entry q-mb-sm" :aria-label="panel === 'paper' ? 'Add a paper' : 'Add your experiment'">
      <div class="row items-center justify-between q-mb-xs">
        <span class="text-subtitle2">{{ panel === 'paper' ? 'Add a paper' : 'Add your experiment' }}</span>
        <q-btn flat dense icon="close" aria-label="Close" :disable="uploading" @click="closeEntry" />
      </div>
      <template v-if="panel === 'paper'">
        <p class="text-caption text-grey-7">Upload a PDF to extract its experimental records.</p>
        <AIArticleSearchUploader
          v-if="!fixtureMode"
          :show-example="false"
          select-only
          :disabled="busy || uploading"
          :aria-busy="uploading"
          @pdf-selected="rememberPdf"
          @extraction-error="uploadError"
        />
        <p v-else>PDF upload is unavailable in example mode.</p>
        <div v-if="latestPdfFile" class="row items-center q-gutter-sm q-mt-xs">
          <span class="text-caption ellipsis">{{ latestPdfFile.name }}</span>
          <q-btn flat dense label="Remove" :disable="busy || uploading" @click="rememberPdf(null)" />
        </div>
        <p v-if="pdfError" role="alert" class="text-negative text-caption q-mb-none">{{ pdfError }}</p>
        <div v-if="dialogError" role="alert" class="text-negative text-caption q-mb-none">{{ dialogError }}</div>
        <q-btn class="full-width q-mt-sm" color="primary" label="Submit" :loading="uploading" :disable="busy || uploading || !latestPdfFile" @click="submitMaterials" />
      </template>
      <ExperimentForm
        v-else
        :saving="uploading"
        :disabled="busy"
        @submit="handleExperimentSubmit"
        @cancel="closeEntry"
      />
    </div>
    <p v-if="panel" class="text-grey-7 list-collapsed">{{ listSummary }}</p>

    <template v-if="!panel">
    <p v-if="!materials.length" class="text-grey-7">Add a paper to begin.</p>
    <q-card
      v-for="material in materials"
      :key="material.id"
      flat
      bordered
      class="q-mb-sm"
      :class="{ 'material-viewing': viewingId === material.id }"
    >
      <q-card-section class="q-pa-sm">
        <div class="row items-start no-wrap">
          <q-checkbox
            :model-value="selection.material_ids.includes(material.id)"
            :disable="disabled"
            :aria-label="`Include ${material.title} in the analysis`"
            @update:model-value="(checked) => emit('select-material', material.id, checked)"
          />
          <div class="col material-heading">
            <div class="text-subtitle2">{{ material.title }}</div>
            <div class="text-caption text-grey-7">
              {{ kindLabel(material.kind) }} · {{ sourceLabel(material) }}
            </div>
            <div v-if="viewingId === material.id" class="text-caption text-primary">Currently viewing</div>
          </div>
          <q-btn flat dense label="View" :disable="disabled" @click="emit('view', material.id)" />
        </div>
        <div v-if="readerTasks[material.id]" class="q-ml-sm q-mt-sm" aria-live="polite">
          <ReadingProgress compact :task="readerTasks[material.id]" />
          <div v-if="readerTasks[material.id].completedSubmissionId" class="text-caption">
            Submission ID {{ readerTasks[material.id].completedSubmissionId }}
          </div>
          <div v-if="readerTasks[material.id].error" class="text-negative text-caption">
            {{ readerTasks[material.id].error }}
          </div>
          <q-btn
            v-if="isActiveTask(material.id)"
            flat
            dense
            label="Cancel extraction"
            :disable="disabled"
            @click="emit('cancel-task', material.id)"
          />
          <q-btn
            v-if="
              !readerTasks[material.id].polling && !['done', 'reviewed'].includes(readerTasks[material.id].status)
            "
            flat
            dense
            :label="['failed', 'cancelled'].includes(readerTasks[material.id].status) ? 'Continue extraction' : 'Refresh extraction'"
            :disable="disabled || fixtureMode"
            @click="emit('retry-task', material.id)"
          />
        </div>
        <div class="row q-gutter-xs q-mt-xs">
          <q-btn
            flat
            dense
            label="Edit title"
            :disable="disabled"
            @click="openEdit('title', material)"
          />
          <q-btn
            v-if="material.kind === 'text'"
            flat
            dense
            label="Edit source text"
            :disable="disabled"
            @click="openEdit('source', material)"
          />
          <q-btn
            v-if="material.kind === 'table'"
            flat
            dense
            label="Edit column mapping"
            :disable="disabled"
            @click="openMappings(material)"
          />
          <q-btn
            flat
            dense
            label="Add request"
            :disable="disabled"
            @click="openEdit('add-request', material)"
          />
          <q-btn
            flat
            dense
            label="Remove"
            color="negative"
            :disable="disabled"
            @click="emit('remove-material', material.id)"
          />
        </div>
        <div
          v-for="request in requests.filter((item) => item.material_id === material.id)"
          :key="request.id"
          class="request-row q-ml-sm q-mt-sm"
        >
          <q-checkbox
            :model-value="selection.request_ids.includes(request.id)"
            :disable="disabled"
            :aria-label="`Include request: ${request.text}`"
            @update:model-value="(checked) => emit('select-request', request.id, checked)"
          />
          <div class="col request-text">{{ request.text }}</div>
          <q-btn
            flat
            dense
            icon="edit"
            aria-label="Edit request"
            :disable="disabled"
            @click="openEdit('request', request)"
          />
          <q-btn
            flat
            dense
            icon="delete_outline"
            aria-label="Remove request"
            :disable="disabled"
            @click="emit('remove-request', request.id)"
          />
        </div>
      </q-card-section>
    </q-card>
    </template>

    <q-dialog v-model="editDialog">
      <q-card class="material-dialog">
        <q-card-section class="q-gutter-md">
          <h3 class="text-h6 q-my-none">
            {{
              editMode === 'title'
                ? 'Edit material title'
                : editMode === 'mappings'
                  ? 'Edit column mapping'
                  : editMode === 'source'
                    ? 'Edit material source'
                    : 'Local request'
            }}
          </h3>
          <template v-if="editMode === 'mappings'">
            <p class="text-caption">
              Optional: enter a field name and explicitly select its source column. Mapping is not inferred from headers.
            </p>
            <div
              v-for="(entry, index) in mappingEntries"
              :key="index"
              class="row items-center q-gutter-sm"
            >
              <q-input v-model="entry.field" class="col" label="Field name" :disable="disabled" />
              <q-select
                v-model="entry.column"
                class="col"
                label="Source column"
                :options="mappingOptions"
                emit-value
                map-options
                :disable="disabled"
              />
              <q-btn
                flat
                icon="delete_outline"
                aria-label="Remove mapping"
                :disable="disabled"
                @click="mappingEntries.splice(index, 1)"
              />
            </div>
            <q-btn
              flat
              label="Add mapping"
              :disable="disabled"
              @click="mappingEntries.push({ field: '', column: null })"
            />
          </template>
          <template v-else-if="editMode === 'source'">
            <q-input
              v-model="editText"
              type="textarea"
              label="Material source text"
              :maxlength="IMPORT_LIMITS.textChars"
              :disable="disabled"
            />
            <p class="text-caption">
              Applying this updates the material; original whitespace and case are preserved. Existing reports are not regenerated automatically.
            </p>
          </template>
          <q-input
            v-else
            v-model="editText"
            :type="editMode === 'title' ? 'text' : 'textarea'"
            :label="editMode === 'title' ? 'Title' : 'Request text'"
            :maxlength="editMode === 'title' ? 300 : IMPORT_LIMITS.textChars"
            :disable="disabled"
          />
          <div v-if="editError" role="alert" class="text-negative">{{ editError }}</div>
        </q-card-section>
        <q-card-actions align="right"
          ><q-btn flat label="Cancel" v-close-popup /><q-btn
            color="primary"
            label="Apply"
            :disable="disabled"
            @click="applyEdit"
        /></q-card-actions>
      </q-card>
    </q-dialog>
  </section>
</template>

<script setup>
import { computed, ref, shallowRef } from 'vue'
import AIArticleSearchUploader from '../AIArticleSearch/AIArticleSearchUploader.vue'
import ExperimentForm from './ExperimentForm.vue'
import ReadingProgress from './ReadingProgress.vue'
import {
  IMPORT_LIMITS,
  createColumnMapping,
  createTextSource,
} from './materialImport.js'

const props = defineProps({
  materials: { type: Array, default: () => [] },
  requests: { type: Array, default: () => [] },
  selection: { type: Object, default: () => ({ material_ids: [], request_ids: [] }) },
  viewingId: { type: String, default: '' },
  readerTasks: { type: Object, default: () => ({}) },
  disabled: { type: Boolean, default: false },
  fixtureMode: { type: Boolean, default: false },
  submitImport: { type: Function, required: true },
  submitExperiment: { type: Function, default: null },
})
const emit = defineEmits([
  'select-material',
  'select-request',
  'view',
  'update-material',
  'remove-material',
  'add-request',
  'update-request',
  'remove-request',
  'cancel-task',
  'retry-task',
  'error',
])
const panel = ref('')
const editDialog = ref(false)
const uploading = ref(false)
const busy = computed(() => props.disabled)
const latestPdfFile = shallowRef(null)
const importDraft = shallowRef(null)
const pdfError = ref('')
const dialogError = ref('')
const editMode = ref('title')
const editId = ref('')
const editText = ref('')
const editError = ref('')
const mappingEntries = ref([])
const editingMaterial = computed(() => props.materials.find((item) => item.id === editId.value))
const mappingOptions = computed(() =>
  (editingMaterial.value?.source?.columns || []).map((label, index) => ({
    label: `${index + 1}: ${label || '(empty header)'}`,
    value: index + 1,
  })),
)

function kindLabel(kind) {
  return (
    {
      paper: 'Paper',
      text: 'Text',
      table: 'Table',
      database_case: 'Database reference',
      experiment: 'Experiment',
    }[kind] || kind
  )
}
function sourceLabel(material) {
  const source = material.source || {}
  if (material.kind === 'paper')
    return source.submission_id ? `Submission ID ${source.submission_id}` : 'Waiting for extraction'
  if (material.kind === 'table') return `${source.sheet || 'Table'} · ${source.rows?.length || 0} rows`
  if (material.kind === 'experiment') {
    const parts = [
      source.rna_type,
      source.sequence ? `${source.sequence.replace(/\s+/g, '').length} nt` : '',
      source.efficacy?.endpoint,
    ].filter(Boolean)
    return parts.length ? `Entered by you · ${parts.join(' · ')}` : 'Entered by you'
  }
  return source.format === 'text' ? 'Plain text' : 'Source reference'
}
function isActiveTask(id) {
  return ['queued', 'pending', 'running', 'processing', 'extracting', 'retrying'].includes(
    props.readerTasks[id]?.status,
  )
}
function resetImport() {
  latestPdfFile.value = null
  importDraft.value = null
  dialogError.value = ''
}
function openAdd() {
  if (props.disabled) return
  pdfError.value = ''
  resetImport()
  panel.value = 'paper'
}
function openExperiment() {
  if (props.disabled) return
  pdfError.value = ''
  resetImport()
  panel.value = 'experiment'
}
function closeEntry() {
  if (uploading.value) return
  panel.value = ''
  resetImport()
}
async function handleExperimentSubmit(payload) {
  if (busy.value || uploading.value || !props.submitExperiment) return
  dialogError.value = ''
  uploading.value = true
  try {
    await props.submitExperiment(payload)
    panel.value = ''
    resetImport()
  } catch (error) {
    reportError(error)
  } finally {
    uploading.value = false
  }
}
const listSummary = computed(() => {
  const count = props.materials.length
  return `${count} material${count === 1 ? '' : 's'} · ${props.selection.material_ids.length} selected · list hidden while adding`
})
function reportError(error, target = dialogError) {
  target.value = error instanceof Error ? error.message : String(error)
  emit('error', target.value)
}
async function submitMaterials() {
  if (busy.value || uploading.value || !latestPdfFile.value) return
  dialogError.value = ''
  pdfError.value = ''
  try {
    // Reuse the receipt after a failed save, without uploading the same PDF again.
    if (!importDraft.value || importDraft.value.file !== latestPdfFile.value) {
      importDraft.value = { file: latestPdfFile.value }
    }
    uploading.value = true
    await props.submitImport(importDraft.value)
    panel.value = ''
    resetImport()
  } catch (error) {
    reportError(error)
  } finally {
    uploading.value = false
  }
}
function rememberPdf(file) {
  if (busy.value || uploading.value) return
  latestPdfFile.value = file
  pdfError.value = ''
}
function uploadError(message) {
  reportError(message, pdfError)
}
function openEdit(mode, item) {
  if (props.disabled) return
  editMode.value = mode
  editId.value = item.id
  editText.value =
    mode === 'title'
      ? item.title
      : mode === 'request'
        ? item.text
        : mode === 'source'
          ? item.source?.raw_text || ''
          : ''
  editError.value = ''
  editDialog.value = true
}
function openMappings(material) {
  openEdit('mappings', material)
  mappingEntries.value = Object.entries(material.source?.column_mapping || {}).map(
    ([field, column]) => ({ field, column }),
  )
}
function applyEdit() {
  if (props.disabled) return
  try {
    if (editMode.value === 'source') {
      const material = editingMaterial.value
      if (!material || material.kind !== 'text') {
        throw new Error('This text material is no longer available.')
      }
      const changed = createTextSource(editText.value, 'text')
      emit('update-material', editId.value, { source: { ...material.source, ...changed } })
    } else if (editMode.value === 'mappings') {
      const source = editingMaterial.value?.source
      if (!source) throw new Error('This material is no longer available.')
      emit('update-material', editId.value, {
        source: {
          ...source,
          column_mapping: createColumnMapping(mappingEntries.value, source.columns.length),
        },
      })
    } else {
      if (!editText.value.trim()) throw new Error('Enter a nonempty value.')
      if (editMode.value === 'title')
        emit('update-material', editId.value, { title: editText.value.trim() })
      else
        emit(
          editMode.value === 'request' ? 'update-request' : 'add-request',
          editId.value,
          editText.value,
        )
    }
    editDialog.value = false
  } catch (error) {
    reportError(error, editError)
  }
}
</script>

<style scoped>
.material-panel {
  min-width: 0;
}
.material-viewing {
  border-color: var(--q-primary);
}
.material-heading,
.request-text {
  min-width: 0;
  overflow-wrap: anywhere;
  white-space: pre-wrap;
}
.request-row {
  display: flex;
  align-items: center;
}
.material-dialog {
  width: 680px;
  max-width: 95vw;
}
.material-import-section {
  display: grid;
  gap: 12px;
}
.material-import-section h4,
.material-import-section p {
  margin: 0;
}
.material-import-section h4 {
  font-size: 24px;
  font-weight: 600;
}
.material-entry {
  padding: 10px;
  border: 1px solid var(--ui-border);
  border-radius: 10px;
  background: #f7faf9;
}
.list-collapsed {
  margin: 4px 0 0;
  font-size: 12px;
}
.table-preview {
  max-height: 240px;
  overflow: auto;
}
.table-preview table {
  border-collapse: collapse;
  font-size: 12px;
}
.table-preview th,
.table-preview td {
  border: 1px solid #ddd;
  padding: 5px;
  white-space: pre-wrap;
  min-width: 60px;
  max-width: 240px;
  overflow-wrap: anywhere;
}
</style>
