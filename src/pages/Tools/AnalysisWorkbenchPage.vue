<template>
  <q-page class="workbench-page">
    <header class="workbench-header">
      <div class="workbench-heading">
        <q-input v-model="store.title" borderless dense class="workspace-title" aria-label="Workbench name" :disable="store.busy || !store.id" maxlength="160" />
      </div>
      <div class="row items-center q-gutter-sm">
        <q-btn flat icon="folder_open" label="Open" :disable="locked" @click="showWorkspaces" />
        <q-btn flat icon="add" label="New" :disable="locked" @click="replaceWorkspace(() => store.create())" />
        <q-btn outline color="primary" label="Load example" :disable="locked" @click="replaceWorkspace(() => store.loadFixture())" />
        <q-btn unelevated color="primary" icon="save" label="Save" :loading="store.busy" :disable="!store.id || !store.dirty || store.conflict || uploading" @click="attempt(() => store.save())" />
      </div>
    </header>

    <q-banner v-if="store.fixtureMode" rounded class="bg-amber-1 q-mb-md">
      This is a synthetic data example for checking material selection and evidence links. Refreshing restores the initial example; no database or model is connected.
    </q-banner>
    <q-banner v-if="store.error || localError" rounded class="bg-red-1 q-mb-md" role="alert">
      {{ localError || store.error }}
      <template #action><q-btn flat label="Dismiss" @click="store.error = ''; localError = ''" /></template>
    </q-banner>
    <q-banner v-if="store.conflict" rounded class="bg-amber-1 q-mb-md">
      Local edits are preserved. Reloading will discard them; copy anything you need first.
      <template #action><q-btn flat label="Reload server version" @click="replaceWorkspace(() => store.reload())" /></template>
    </q-banner>
    <q-banner v-if="store.connectionNotice" rounded class="bg-amber-1 q-mb-md" role="status">
      {{ store.connectionNotice }}
      <template #action><q-btn flat label="Refresh report status" :disable="!currentReportId" @click="attempt(() => store.readReport(currentReportId))" /></template>
    </q-banner>

    <div v-if="!store.id" class="empty-workspace">
      <q-icon name="science" size="48px" color="primary" />
      <h1>Bring materials and research questions together</h1>
      <p>Create a workbench to save papers, sequences, tables, and text, or load the interactive example to inspect reports and evidence.</p>
    </div>

    <div v-else class="workbench-grid" :class="{ 'association-expanded': resultTab === 'association' }">
      <aside class="material-column" :class="{ 'mobile-open': materialsOpen }">
        <q-btn class="workbench-mobile-toggle" flat icon="close" label="Hide materials" @click="materialsOpen = false" />
        <MaterialPanel
          :materials="store.materials" :requests="store.requests" :selection="store.selection"
          :viewing-id="store.viewingId" :reader-tasks="reader.tasks" :disabled="locked || submittingText" :fixture-mode="store.fixtureMode"
          @select-material="store.selectMaterial" @select-request="store.selectRequest" @view="viewMaterial"
          @update-material="store.updateMaterial" @remove-material="removeMaterial"
          @add-request="store.addRequest" @update-request="store.updateRequest" @remove-request="store.removeRequest"
          :submit-import="submitMaterials" @cancel-task="cancelReader" @retry-task="refreshReader"
          @error="localError = String($event)"
        />
        <SequenceShelf v-if="store.materials.some(item => item.kind === 'sequence')"
          :materials="store.materials" :disabled="store.busy || store.fixtureMode"
          @change-class="changeSequenceClass" @attach="attachSequenceToChat" />
      </aside>

      <main class="result-column">
        <div class="result-toolbar">
          <q-btn class="workbench-mobile-toggle" flat icon="inventory_2" label="Materials" @click="materialsOpen = true" />
          <q-tabs v-model="resultTab" dense active-color="primary" align="left">
            <q-tab name="extraction" label="Data extraction" />
            <q-tab name="report" label="Analysis report" />
            <q-tab name="association" label="Association analysis" />
          </q-tabs>
          <q-select :model-value="currentReportId" :options="reportOptions" dense outlined emit-value map-options
            label="Report history" class="history-select" :disable="store.busy" @update:model-value="openReport" />
        </div>

        <section v-show="resultTab === 'extraction'" class="result-body">
          <template v-if="store.viewedMaterial">
            <h2>{{ store.viewedMaterial.title }}</h2>
            <p class="text-grey-7">Viewing this material does not change the current selection. Source: {{ materialSourceLabel }}</p>
            <q-banner v-if="sourceFocus?.material_id === store.viewingId" class="bg-blue-1 q-mb-md">Source location: {{ formatReportValue(sourceFocus.locator) }}</q-banner>
            <template v-if="store.viewedMaterial.kind === 'paper'">
              <div class="row q-gutter-sm q-mb-md">
                <q-btn outline color="primary" icon="refresh" label="Refresh extraction" @click="refreshReader(store.viewingId)" />
                <q-btn outline color="primary" icon="picture_as_pdf" label="Open original PDF" :loading="sourceLoading" @click="openMaterialPdf(store.viewedMaterial)" />
              </div>
              <ReadingProgress v-if="currentTask" class="q-mb-md" :task="currentTask"
                :title="store.viewedMaterial?.title" :auto-report="Boolean(pendingSubmittedAnalysis)"
                @cancel="cancelReader(store.viewingId)" />
              <p v-else role="status" class="text-grey-7">Reading task status</p>
              <q-banner v-if="currentTask?.error || currentTask?.warning" class="bg-amber-1 q-mb-md">{{ currentTask.error || currentTask.warning }}</q-banner>
              <q-banner v-if="readerResultError" class="bg-amber-1 q-mb-md">{{ readerResultError }}</q-banner>
              <AIArticleSearchResultTable v-if="validReaderResult" :result-data="validReaderResult" />
              <p v-else class="text-grey-7">No extraction result is available. Reopen the saved paper reference after the task finishes.</p>
              <p v-if="currentTask?.completedSubmissionId" class="text-caption">Paper reference #{{ currentTask.completedSubmissionId }} is retained; extraction completion does not constitute manual verification.</p>
            </template>
            <template v-else-if="store.viewedMaterial.kind === 'table'">
              <p>Worksheet: {{ store.viewedMaterial.source.sheet }} · Raw cells and row/column positions are shown; empty values remain empty.</p>
              <div class="raw-table-scroll">
                <table class="raw-table">
                  <thead><tr><th>Source row</th><th v-for="(column, index) in store.viewedMaterial.source.columns" :key="index">{{ index + 1 }} · {{ column }}</th></tr></thead>
                  <tbody><tr v-for="row in store.viewedMaterial.source.rows" :key="row.row_number" :class="{ 'source-highlight': sourceFocus?.material_id === store.viewingId && sourceFocus.locator.row_number === row.row_number }"><th>{{ row.row_number }}</th><td v-for="cell in row.cells" :key="cell.column_number">{{ cell.value }}</td></tr></tbody>
                </table>
              </div>
              <p class="text-caption">The server stores cell contents; retain the original upload. Units and comparison ranges are checked during later analysis.</p>
            </template>
            <template v-else-if="store.viewedMaterial.kind === 'sequence'">
              <p class="text-grey-7">The original sequence is retained below. Species and gene labels come from user input; normalization follows the server result.</p>
              <p v-if="sequencePreview.error" class="text-negative">{{ sequencePreview.error }}</p>
              <template v-else>
                <p class="text-caption">{{ sequencePreview.normalization?.note }}</p>
                <div v-for="record in sequencePreview.records" :key="record.record" class="sequence-record q-mb-sm">
                  <strong>Record {{ record.record }} · {{ record.header || 'Label not provided' }}</strong>
                  <p>Length {{ record.length }} (excluding whitespace, including ambiguous and invalid characters); GC: {{ record.gc_fraction === null ? 'not calculable (zero denominator)' : `${(record.gc_fraction * 100).toFixed(2)}%` }} = {{ record.gc_count }} / {{ record.canonical_count }} (only A/C/G/T/U enter the denominator).</p>
                  <p>Ambiguous characters: {{ record.ambiguity_chars.length }}; invalid characters: {{ record.invalid_chars.length }}.</p>
                  <p v-if="!record.length" class="text-negative">This record is empty.</p>
                  <p v-if="record.invalid_chars.length" class="text-negative">First 20 invalid-character positions: {{ record.invalid_chars.slice(0, 20).map((item) => `${item.char} @ ${item.position}`).join(', ') }} (1-based within the record).</p>
                </div>
              </template>
              <pre class="raw-content">{{ store.viewedMaterial.source.raw_text }}</pre>
              <pre v-if="store.viewedMaterial.normalized" class="raw-content">{{ JSON.stringify(store.viewedMaterial.normalized, null, 2) }}</pre>
            </template>
            <template v-else-if="store.viewedMaterial.kind === 'text'">
              <p class="text-caption">Text range: 0–{{ store.viewedMaterial.source.raw_text?.length || 0 }} (characters, end exclusive)</p>
              <pre class="raw-content">{{ store.viewedMaterial.source.raw_text }}</pre>
            </template>
            <template v-else>
              <p>Saved database reference; access and analysis are verified by the server.</p>
              <pre class="raw-content">{{ JSON.stringify(store.viewedMaterial.source, null, 2) }}</pre>
            </template>
          </template>
          <p v-else class="text-grey-7 q-pa-lg">Select a material from the list to view it, or add a new material.</p>
        </section>

        <section v-show="resultTab === 'report'" class="result-body">
          <q-banner v-if="store.reportStale" class="bg-amber-1 q-mb-md">This report uses earlier inputs; current edits apply to the next analysis.</q-banner>
          <div v-if="reportStream.isStreaming.value" class="q-mb-md" role="status">
            <q-linear-progress indeterminate color="primary" />
            <p>{{ reportStream.progress.value.status }} {{ reportStream.progress.value.detail }}</p>
            <p class="text-caption">This run continues if you switch pages; reopen this workbench to read the saved result.</p>
            <q-btn flat color="negative" label="Stop report" @click="stopReport" />
          </div>
          <AnalysisReport v-if="store.artifact?.report" :artifact="store.artifact" :model="reportModel" />
          <div v-else class="report-empty">
            <q-icon name="description" size="40px" color="grey-5" />
            <p>{{ store.artifact ? `Report status: ${reportStatusLabel(store.artifact.status)}` : 'Select materials and requests to generate a traceable analysis report.' }}</p>
            <p class="text-caption">This request runs over a live connection. Refreshing, leaving the workbench, or disconnecting may interrupt it; reopen the workbench to read the saved state.</p>
            <q-btn v-if="currentReportId" flat label="Refresh report status" @click="attempt(() => store.readReport(currentReportId))" />
          </div>
        </section>

        <section v-show="resultTab === 'association'" class="result-body">
          <AssociationAnalysis v-if="store.artifact?.report" :model="reportModel" :network="matchNetwork" :selected-paper-id="selectedPaperId"
            :network-error="networkError" :analysis-busy="networkAnalysisBusy" :analysis-error="networkAnalysisError"
            @retry-network="loadMatchNetwork" @retry-analysis="analyzeMatchNetwork"
            @open-database="openNetworkDatabaseRecord"
            @select-paper="selectMatchPaper"
            @use-in-next-analysis="(id) => attempt(() => store.addSourceFinding(id))" />
          <div v-else class="report-empty"><p>The database match overview will appear here after a report is generated.</p></div>
        </section>

      </main>

      <aside v-if="store.id" class="assistant-column" aria-label="AI assistant">
        <WorkbenchAssistant :key="store.id" ref="assistantRef"
          :workbench-context="{ workspace_id: store.id, report_id: store.artifact?.status === 'completed' && store.artifact?.report ? currentReportId : '', evidence_unit_ids: store.selectedEvidenceIds }"
          :materials="store.materials" :save-workspace="store.saveWhenReady" :workspace-dirty="store.dirty"
          @busy-change="assistantBusy = $event" />
      </aside>

      <aside v-if="evidenceOpen" class="evidence-column">
        <EvidenceDrawer :entries="selectedEntries" :findings="supportedStatements"
          @close="evidenceOpen = false" @open-source="openEvidenceSource" @add-case="addCase"
          @use-in-next-analysis="(id) => attempt(() => store.addSourceEvidence(id))" />
      </aside>
    </div>

    <footer v-if="store.id" class="request-bar">
      <div class="selection-tags" aria-label="Current analysis input">
        <span class="text-caption">Current input</span>
        <q-chip v-for="material in store.selectedMaterials" :key="material.id" removable color="green-1" @remove="store.selectMaterial(material.id, false)">{{ material.title }}</q-chip>
        <q-chip v-for="request in store.selectedRequests" :key="request.id" removable color="blue-1" @remove="store.selectRequest(request.id, false)">{{ request.text }}</q-chip>
        <q-chip v-if="store.sourceReportSelection.report_id" removable color="amber-2" @remove="store.clearSourceReportSelection()">Previous report: {{ store.sourceReportSelection.finding_ids.length }} findings, {{ store.sourceReportSelection.evidence_unit_ids.length }} evidence entries</q-chip>
        <span v-if="!store.selectedMaterials.length" class="text-caption">No materials selected · the overall request can query the database alone</span>
      </div>
      <div class="request-actions" :class="{ 'drop-active': dropActive }" @dragover.prevent="dropActive = true" @dragleave="dropActive = false" @drop.prevent="dropSequence">
        <q-input v-model="chatDraft" outlined autogrow type="textarea" rows="2" maxlength="8000" label="Enter a question or report request" :disable="locked" @keydown.enter.exact.prevent="askAssistant" />
        <div class="request-controls">
          <q-chip v-if="attachedSequence" removable color="green-1" @remove="attachedSequence = null">Sequence: {{ attachedSequenceLabel }}</q-chip>
          <q-btn unelevated color="primary" icon="send" label="Ask" :loading="assistantBusy" :disable="locked || !chatDraft.trim()" @click="askAssistant" />
          <q-btn unelevated color="primary" icon="auto_awesome" label="Generate report" :disable="locked || store.conflict" @click="prepareReport" />
        </div>
      </div>
      <p v-if="assistantError" class="text-negative q-mt-sm" role="alert">{{ assistantError }}</p>
    </footer>

    <q-dialog v-model="sourcesOpen">
      <q-card class="sources-dialog">
        <q-card-section><h2>Evidence sources</h2></q-card-section>
        <q-list separator>
          <q-item v-for="entry in sourceEntries" :key="entry.evidence_unit_id">
            <q-item-section>
              <q-item-label>{{ entry.title || entry.evidence_unit_id }}</q-item-label>
              <q-item-label caption>{{ evidenceSummary(entry) }}</q-item-label>
            </q-item-section>
            <q-item-section side>
              <div class="row no-wrap q-gutter-xs">
                <q-btn v-if="getDatabaseCaseSource(entry)" flat dense label="Record details" @click="openEvidenceRecord(entry)" />
                <q-btn v-else flat dense label="Open source" @click="openEvidenceSource(entry)" />
                <q-btn v-if="getDatabaseCaseSource(entry)" flat dense label="Add to next comparison" @click="addCase(getDatabaseCaseSource(entry))" />
              </div>
            </q-item-section>
          </q-item>
        </q-list>
        <q-card-section v-if="!sourceEntries.length">No displayable sources in this section.</q-card-section>
        <q-card-actions align="right"><q-btn v-close-popup flat label="Close" /></q-card-actions>
      </q-card>
    </q-dialog>

    <q-dialog v-model="snapshotOpen">
      <q-card class="snapshot-card">
        <q-card-section><h2>Confirm analysis input</h2><p>The following materials and requests will be fixed in the new report.</p></q-card-section>
        <q-card-section>
          <ul><li v-for="material in store.selectedMaterials" :key="material.id">{{ material.title }}</li></ul>
          <p v-if="!store.selectedMaterials.length">Only public database references will be used; no sequence or experimental material was provided.</p>
          <ul><li v-for="request in store.selectedRequests" :key="request.id">{{ request.text }}</li></ul>
          <p v-if="store.sourceReportSelection.report_id">Prior report {{ store.sourceReportSelection.report_id }}: {{ store.sourceReportSelection.finding_ids.length }} findings and {{ store.sourceReportSelection.evidence_unit_ids.length }} evidence entries will guide the new analysis; the underlying sources remain subject to the existing evidence checks.</p>
          <p>{{ store.question || 'Analyze the selected materials and local requests.' }}</p>
          <p v-if="blockedPapers.length" class="text-negative">The following papers do not yet have usable extraction results: {{ blockedPapers.map((m) => m.title).join(', ') }}</p>
        </q-card-section>
        <q-card-actions align="right"><q-btn v-close-popup flat label="Back to edit" /><q-btn color="primary" label="Fix input and start" :disable="!!blockedPapers.length || locked" @click="generateReport" /></q-card-actions>
      </q-card>
    </q-dialog>

    <q-dialog v-model="workspacesOpen"><q-card class="snapshot-card">
      <q-card-section><h2>Saved workbenches</h2><p>Only workbenches accessible to this anonymous session are listed.</p></q-card-section>
      <q-list separator><q-item v-for="workspace in store.workspaces" :key="workspace.id" clickable @click="openWorkspace(workspace.id)"><q-item-section>{{ workspace.title || workspace.id }}</q-item-section></q-item></q-list>
      <q-card-section v-if="!store.workspaces.length">No saved workbenches.</q-card-section>
      <q-card-actions align="right"><q-btn v-close-popup flat label="Close" /></q-card-actions>
    </q-card></q-dialog>

    <q-dialog v-model="pdfOpen" maximized @hide="pdfBlob = null"><q-card>
      <q-toolbar><q-toolbar-title>{{ pdfTitle }}</q-toolbar-title><q-btn v-close-popup flat round icon="close" aria-label="Close PDF" /></q-toolbar>
      <p v-if="pdfLocator" class="q-px-md">Source location: {{ pdfLocator }}. Use the PDF page controls to navigate.</p>
      <AsyncPdfViewer v-if="pdfBlob" :key="pdfVersion" :file="pdfBlob" @document-error="localError = $event.message" />
    </q-card></q-dialog>
  </q-page>
</template>

<script setup>
import { computed, defineAsyncComponent, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { onBeforeRouteLeave, useRoute, useRouter } from 'vue-router'
import { useQuasar } from 'quasar'
import MaterialPanel from 'src/components/AIWorkbench/MaterialPanel.vue'
import AnalysisReport from 'src/components/AIWorkbench/AnalysisReport.vue'
import ReadingProgress from 'src/components/AIWorkbench/ReadingProgress.vue'
import EvidenceDrawer from 'src/components/AIWorkbench/EvidenceDrawer.vue'
import AssociationAnalysis from 'src/components/AIWorkbench/AssociationAnalysis.vue'
import SequenceShelf from 'src/components/AIWorkbench/SequenceShelf.vue'
import WorkbenchAssistant from 'src/components/AIWorkbench/WorkbenchAssistant.vue'
import AIArticleSearchResultTable from 'src/components/AIArticleSearch/AIArticleSearchResultTable.vue'
import { getAIReaderDisplayModel } from 'src/components/AIArticleSearch/aiReaderResultAdapter.js'
import { useAnalysisWorkbench, LAST_WORKSPACE_KEY } from 'src/stores/analysisWorkbench.js'
import { createMaterialSubmitter } from 'src/composables/materialSubmission.js'
import { useReaderTask } from 'src/composables/useReaderTask.js'
import { clearReportIntent, readReportIntent, writeReportIntent } from 'src/composables/reportIntent.js'
import {
  cancelWorkbenchReport,
  isWorkbenchReportRunning,
  reportStream,
  startWorkbenchReport,
} from 'src/composables/workbenchReportRunner.js'
import { readerApi, workbenchApi, workbenchError } from 'src/api/workbench.js'
import { previewSequence } from 'src/components/AIWorkbench/materialImport.js'
import { buildReportView, evidenceSummary, formatReportValue, getDatabaseCaseSource } from 'src/components/AIWorkbench/reportView.js'

const AsyncPdfViewer = defineAsyncComponent(() => import('src/components/PdfViewer/PdfViewer.vue'))
const store = useAnalysisWorkbench()
const reader = useReaderTask()
const $q = useQuasar()
const route = useRoute()
const router = useRouter()
const localError = ref('')
const resultTabs = ['extraction', 'report', 'association']
const resultTab = ref(resultTabs.includes(route.query.tab) ? route.query.tab : 'extraction')
const materialsOpen = ref(false)
const evidenceOpen = ref(false)
const sourcesOpen = ref(false)
const sourceEvidenceIds = ref([])
const snapshotOpen = ref(false)
const workspacesOpen = ref(false)
const uploading = ref(false)
const submittingText = ref(false)
const pendingSubmittedAnalysis = ref(null)
const assistantBusy = ref(false)
const assistantRef = ref(null)
const chatDraft = ref('')
const attachedSequence = ref(null)
const assistantError = ref('')
const dropActive = ref(false)
const pdfOpen = ref(false)
const pdfBlob = ref(null)
const pdfTitle = ref('')
const pdfLocator = ref('')
const pdfVersion = ref(0)
const sourceLoading = ref(false)
const sourceFocus = ref(null)
const matchNetwork = ref(null)
const networkError = ref('')
const networkAnalysisError = ref('')
const networkAnalysisBusy = ref(false)
let networkGeneration = 0
const selectedPaperId = ref('')
let sourceGeneration = 0
let disposed = false
const locked = computed(() => store.busy || uploading.value || reportStream.isStreaming.value || assistantBusy.value)
const currentReportId = computed(() => store.artifact?.id || store.artifact?.report_id || '')
const currentTask = computed(() => reader.tasks[store.viewingId])
const reportStatusLabel = (status) => ({ pending: 'Pending', running: 'Running; no saved result yet', completed: 'Completed', failed: 'Failed; can retry', cancelled: 'Cancelled', interrupted: 'Interrupted; can retry' }[status] || status)
const reportOptions = computed(() => store.reports.map((r, index) => ({ value: r.id || r.report_id, label: `${r.created_at ? new Date(r.created_at).toLocaleString() : `Report ${store.reports.length - index}`} · ${reportStatusLabel(r.status)}` })))
const materialSourceLabel = computed(() => store.viewedMaterial?.kind === 'paper' ? `Paper #${store.viewedMaterial.source.submission_id}` : store.viewedMaterial?.source?.sheet || store.viewedMaterial?.source?.format || store.viewedMaterial?.kind)
const resultCheck = computed(() => {
  const result = currentTask.value?.result
  if (!result) return { result: null, error: '' }
  try { getAIReaderDisplayModel(result); return { result, error: '' } }
  catch { return { result: null, error: 'The saved Reader result format is not supported for display; the paper reference is retained.' } }
})
const validReaderResult = computed(() => resultCheck.value.result)
const readerResultError = computed(() => resultCheck.value.error)
const sequencePreview = computed(() => {
  if (store.viewedMaterial?.kind !== 'sequence') return {}
  try { return previewSequence(store.viewedMaterial.source) }
  catch (error) { return { error: error.message } }
})
function changeSequenceClass(reference, value) {
  if (!['auto', 'siRNA', 'dsRNA', 'unclassified'].includes(value)) return
  const material = store.materials.find(item => item.id === reference.material_id && item.kind === 'sequence')
  if (!material) return
  const recordTypes = { ...(material.source.record_types || {}) }
  if (value === 'auto') delete recordTypes[reference.record_id]
  else recordTypes[reference.record_id] = value
  store.updateMaterial(material.id, { source: { ...material.source, record_types: recordTypes } })
}
const attachedSequenceLabel = computed(() => {
  const material = store.materials.find(item => item.id === attachedSequence.value?.material_id)
  return `${material?.title || attachedSequence.value?.material_id} · ${attachedSequence.value?.record_id}`
})
function attachSequenceToChat(reference) {
  if (!reference || typeof reference.material_id !== 'string' || typeof reference.record_id !== 'string') return
  attachedSequence.value = { material_id: reference.material_id, record_id: reference.record_id }
  assistantError.value = ''
}
function dropSequence(event) {
  dropActive.value = false
  try { attachSequenceToChat(JSON.parse(event.dataTransfer.getData('application/x-workbench-sequence'))) }
  catch { assistantError.value = 'Could not read the dropped sequence record.' }
}
async function askAssistant() {
  const question = chatDraft.value.trim()
  if (!question || locked.value) return
  assistantError.value = ''
  const paper = resultTab.value === 'extraction' && store.viewedMaterial?.kind === 'paper' && !store.fixtureMode
    ? { material_id: store.viewedMaterial.id } : undefined
  const result = await assistantRef.value?.askQuestion(question, { sequence: attachedSequence.value, paper })
  if (result?.error) assistantError.value = result.content || 'The question could not be answered. Please try again.'
  else if (result) { chatDraft.value = ''; attachedSequence.value = null }
}
const blockedPapers = computed(() => store.fixtureMode ? [] : store.selectedMaterials.filter((m) => m.kind === 'paper' && (!['done', 'completed', 'reviewed'].includes(reader.tasks[m.id]?.status) || !reader.tasks[m.id]?.result)))
const reportModel = computed(() => buildReportView(store.artifact, { showHypotheses: true }))
const sourceEntries = computed(() => sourceEvidenceIds.value.map((id) => reportModel.value.report.evidence_index[id]).filter(Boolean))
const selectedEntries = computed(() => {
  const index = reportModel.value.report.evidence_index
  const ids = store.selectedEvidenceIds.length ? store.selectedEvidenceIds : Object.keys(index)
  return ids.map((id) => index[id]).filter(Boolean)
})
const supportedStatements = computed(() => {
  const report = reportModel.value.report
  return [...(report.overview.conclusions || []), ...report.findings]
})
watch(() => [store.id, store.artifact?.id || store.artifact?.report_id, store.artifact?.status, !!store.artifact?.report, store.fixtureMode].join('|'), () => {
  sourcesOpen.value = false
  matchNetwork.value = null
  selectedPaperId.value = ''
  void loadMatchNetwork()
})

watch(() => route.query.tab, (tab) => {
  if (resultTabs.includes(tab)) resultTab.value = tab
})

watch(() => route.query.report, async (reportId) => {
  if (typeof reportId !== 'string' || !store.id || store.fixtureMode || store.id !== route.query.workspace) return
  const report = await attempt(() => store.readReport(reportId))
  if (report?.input_snapshot?.question) store.question = report.input_snapshot.question
})

watch(() => route.query.evidence, (evidenceId) => {
  if (reportModel.value.report.evidence_index?.[evidenceId]?.source_kind === 'reader') void selectMatchPaper(evidenceId)
})

watch(() => [store.id, store.fixtureMode, ...store.materials.filter((m) => m.kind === 'paper').map((m) => `${m.id}:${m.source.submission_id}`)], () => {
  if (store.fixtureMode) { reader.stopAll(); return }
  const papers = store.materials.filter((m) => m.kind === 'paper')
  Object.keys(reader.tasks).filter((id) => !papers.some((m) => m.id === id)).forEach((id) => { reader.stop(id); delete reader.tasks[id] })
  papers.forEach((m) => {
    if (reader.tasks[m.id]?.submissionId !== Number(m.source.submission_id)) void reader.track(m.id, m.source.submission_id)
  })
}, { immediate: true })

async function attempt(action) {
  localError.value = ''
  try { return await action() } catch (error) { localError.value = workbenchError(error); return null }
}
function selectMatchPaper(evidenceUnitId) {
  const legacy = reportModel.value.report.evidence_index?.[evidenceUnitId]
  selectedPaperId.value = matchNetwork.value?.nodes.find((node) => node.id === evidenceUnitId ||
    (legacy?.subject_ref && node.source_ref?.object_id === legacy.subject_ref.object_id))?.id || ''
}
async function loadMatchNetwork() {
  const generation = ++networkGeneration
  networkError.value = ''
  networkAnalysisError.value = ''
  networkAnalysisBusy.value = false
  matchNetwork.value = null
  if (store.fixtureMode) {
    matchNetwork.value = { nodes: [], edges: [], total_sources: 0, total_candidates: 0, content_hash: 'fixture-no-papers' }
    return
  }
  if (!store.id || !currentReportId.value || !store.artifact?.report) return
  try {
    const result = await workbenchApi.getMatchNetwork(store.id, currentReportId.value)
    if (generation !== networkGeneration) return
    matchNetwork.value = result
    if (route.query.evidence) selectMatchPaper(route.query.evidence)
    if (result.analysis?.model_status === 'not_requested') void analyzeMatchNetwork()
  } catch (error) {
    if (generation === networkGeneration) networkError.value = workbenchError(error)
  }
}
async function analyzeMatchNetwork() {
  if (!matchNetwork.value?.content_hash || networkAnalysisBusy.value) return
  const generation = networkGeneration
  networkAnalysisBusy.value = true
  networkAnalysisError.value = ''
  try {
    const result = await workbenchApi.analyzeNetwork(store.id, currentReportId.value, matchNetwork.value.content_hash)
    if (generation === networkGeneration) matchNetwork.value = { ...matchNetwork.value, analysis: result }
  } catch (error) {
    if (generation === networkGeneration) networkAnalysisError.value = workbenchError(error)
  } finally {
    if (generation === networkGeneration) networkAnalysisBusy.value = false
  }
}
function confirmDiscard() {
  if (!store.id || !store.dirty) return Promise.resolve(true)
  return new Promise((resolve) => $q.dialog({ title: 'Unsaved changes', message: 'Continuing will discard local edits to the current materials and requests.', cancel: { label: 'Return to save' }, ok: { label: 'Discard and continue' }, persistent: true }).onOk(() => resolve(true)).onCancel(() => resolve(false)))
}
async function replaceWorkspace(action) {
  if (locked.value || !await confirmDiscard()) return
  const completed = await attempt(async () => { await action(); return true })
  if (completed) {
    evidenceOpen.value = false
    resultTab.value = store.fixtureMode ? 'report' : 'extraction'
    await router.replace({ query: store.fixtureMode ? { fixture: '1' } : { workspace: store.id } })
  }
}
async function showWorkspaces() { if (await attempt(() => store.list())) workspacesOpen.value = true }
async function openWorkspace(id) { workspacesOpen.value = false; await replaceWorkspace(() => store.open(id)) }
async function openReport(id) { resultTab.value = 'report'; evidenceOpen.value = false; await attempt(() => store.readReport(id)) }
function viewMaterial(id) { sourceFocus.value = null; store.viewingId = id; resultTab.value = 'extraction'; materialsOpen.value = false }
function removeMaterial(id) { reader.stop(id); store.removeMaterial(id) }
const submitImport = createMaterialSubmitter({
  upload: (file) => readerApi.upload(file),
  addMaterial: (material) => store.addMaterial(material),
  save: () => store.saveWhenReady(),
  viewMaterial,
})
async function submitMaterials(draft) {
  if (locked.value || submittingText.value) throw new Error('Wait for the current operation to finish.')
  submittingText.value = true
  uploading.value = true
  localError.value = ''
  try {
    await submitImport(draft)
    // Persist the intent before any further interaction: switching pages, reloading
    // or closing the tab must not lose the request to analyze this upload.
    writeReportIntent(store.id, {
      materialIds: [...store.selection.material_ids],
      question: '',
      reportId: '',
      attempts: 0,
    })
    pendingSubmittedAnalysis.value = { workspaceId: store.id }
  } catch (error) {
    throw new Error(workbenchError(error))
  } finally {
    uploading.value = false
    submittingText.value = false
  }
}
// A submitted PDF starts analysis only after every selected paper has usable data.
watch(() => [pendingSubmittedAnalysis.value, store.id, locked.value, submittingText.value,
  blockedPapers.value.map((m) => [m.id, reader.tasks[m.id]?.status, reader.tasks[m.id]?.polling])], async () => {
  const pending = pendingSubmittedAnalysis.value
  if (!pending || disposed) return
  if (pending.workspaceId !== store.id) { pendingSubmittedAnalysis.value = null; return }
  const failed = blockedPapers.value.find((m) => {
    const task = reader.tasks[m.id]
    return task && (['failed', 'cancelled'].includes(task.status) || !task.polling)
  })
  if (failed) {
    pendingSubmittedAnalysis.value = null
    clearReportIntent(store.id)
    localError.value = reader.tasks[failed.id]?.error || 'Paper extraction stopped. Refresh its status before starting analysis.'
    return
  }
  if (locked.value || submittingText.value || blockedPapers.value.length) return
  pendingSubmittedAnalysis.value = null
  await generateReport()
}, { flush: 'post' })
async function refreshReader(id) {
  const material = store.materials.find((m) => m.id === id)
  if (material?.kind === 'paper' && !store.fixtureMode) await attempt(async () => {
    const task = await readerApi.get(material.source.submission_id)
    if (['failed', 'cancelled'].includes(task.status)) await readerApi.retry(material.source.submission_id)
    await reader.track(id, material.source.submission_id)
  })
}
async function cancelReader(id) { await attempt(() => reader.cancel(id)) }
async function prepareReport() {
  if (store.dirty && !await attempt(() => store.save())) return
  store.question = chatDraft.value.trim()
  snapshotOpen.value = true
}
async function generateReport() {
  if (blockedPapers.value.length || locked.value || isWorkbenchReportRunning(store.id)) return
  snapshotOpen.value = false
  const workspaceId = store.id
  const created = await attempt(() => store.createReport())
  if (!created || disposed || store.id !== workspaceId) return
  chatDraft.value = ''
  resultTab.value = 'report'
  const reportId = created.report_id
  const previous = readReportIntent(workspaceId) || {}
  writeReportIntent(workspaceId, {
    reportId,
    materialIds: [...store.selection.material_ids],
    question: store.question,
    attempts: Number(previous.attempts || 0) + 1,
  })
  if (store.fixtureMode) {
    await attempt(() => store.readReport(reportId))
    clearReportIntent(workspaceId)
    return
  }
  store.activeReportId = reportId
  store.connectionNotice = ''
  // The runner owns the stream, so leaving this page cannot abort the run.
  const result = await startWorkbenchReport({
    workspaceId,
    reportId,
    messages: [{ role: 'user', content: store.question || 'Analyze the selected materials and local requests.' }],
  })
  if (store.id !== workspaceId) return
  store.activeReportId = ''
  const metadata = result?.metadata
  if (metadata && (metadata.artifact_kind !== 'analysis_report' || metadata.report_id !== reportId || metadata.workspace_id !== workspaceId)) {
    store.connectionNotice = 'The final report reference did not match. Checking the saved result using the preassigned report ID.'
  }
  const savedReport = await attempt(() => store.readReport(reportId, { activate: currentReportId.value === reportId }))
  if (!savedReport || ['pending', 'running'].includes(savedReport.status)) {
    store.connectionNotice = 'The run did not confirm a saved result. Reopen this workbench to resume or retry the report.'
    return
  }
  if (savedReport.status === 'completed') clearReportIntent(workspaceId)
  else if (result?.error) store.connectionNotice = result.content || 'The report was not completed and can be regenerated.'
}
function stopReport() {
  const workspaceId = store.id
  const reportId = readReportIntent(workspaceId)?.reportId
  if (cancelWorkbenchReport(workspaceId)) clearReportIntent(workspaceId)
  store.connectionNotice = 'Stop requested; checking the server report status.'
  if (reportId) void attempt(() => store.readReport(reportId, { activate: true }))
}
function openEvidenceRecord(entry) {
  const source = getDatabaseCaseSource(entry)
  if (!source) return
  evidenceOpen.value = false
  sourcesOpen.value = false
  router.push({ name: `${String(source.table).toLowerCase()}-detail`, params: { key: String(source.record_id) } })
}
function openNetworkDatabaseRecord(source) {
  if (!['sigs', 'higs', 'migs', 'vigs', 'others'].includes(source?.table) || !/^\d+$/.test(String(source.row_id))) return
  router.push({ name: `${source.table}-detail`, params: { key: String(source.row_id) } })
}
async function addCase(source) {
  await attempt(async () => { store.addCase(source); await store.save() })
}
async function openMaterialPdf(material, locator = '') {
  if (store.fixtureMode) { localError.value = 'The interactive example does not include an accessible real PDF.'; return }
  const generation = ++sourceGeneration
  sourceLoading.value = true
  const blob = await attempt(() => readerApi.source(material.source.submission_id))
  if (generation === sourceGeneration && !disposed && blob) {
    pdfTitle.value = material.title
    pdfLocator.value = locator
    pdfBlob.value = blob
    pdfVersion.value += 1
    pdfOpen.value = true
  }
  if (generation === sourceGeneration) sourceLoading.value = false
}
async function openEvidenceSource(entry) {
  const source = entry.source_ref || entry.source || {}
  const locator = entry.source_locator || entry.source_locators?.[0] || entry.locators?.[0] || entry.locator || {}
  sourcesOpen.value = false
  const materialId = entry.material_id || source.material_id || locator.material_id || (entry.material_ids?.length === 1 ? entry.material_ids[0] : '')
  if (materialId && store.materials.some((m) => m.id === materialId)) {
    viewMaterial(materialId)
    sourceFocus.value = { material_id: materialId, locator }
    await nextTick()
    document.querySelector('.source-highlight')?.scrollIntoView({ block: 'nearest' })
    return
  }
  const url = entry.url || source.url || locator.url || (typeof locator === 'string' ? locator : '') || entry.source_details?.find((item) => item.url)?.url
  try {
    const parsed = new URL(url)
    if (['http:', 'https:'].includes(parsed.protocol)) { window.open(parsed.href, '_blank', 'noopener,noreferrer'); return }
  } catch { /* Missing source URLs are rendered as a gap, never guessed. */ }
  localError.value = 'This evidence has no openable source file or link; its saved location and conditions remain available in the detail panel.'
}
function beforeUnload(event) {
  if ((store.id && store.dirty) || store.busy || uploading.value || reportStream.isStreaming.value || assistantBusy.value) { event.preventDefault(); event.returnValue = '' }
}
onBeforeRouteLeave(async () => {
  if (store.busy || assistantBusy.value) { localError.value = 'A workbench or assistant request is still running. Wait for it to finish before leaving.'; return false }
  if (uploading.value) { localError.value = 'The PDF is uploading. Wait until the material reference is saved before leaving.'; return false }
  if (!await confirmDiscard()) return false
  store.discardEdits()
  // A running report is deliberately left alone: it belongs to the module-level
  // runner and the persisted intent, not to this page.
  return true
})
async function waitForReportRun(reportId, timeoutMs = 120000) {
  const deadline = Date.now() + timeoutMs
  const terminalStatuses = ['completed', 'failed', 'cancelled', 'interrupted']
  while (Date.now() < deadline) {
    let report = null
    try { report = await workbenchApi.getReport(store.id, reportId) } catch { /* A transient read failure does not end the run. */ }
    if (report && terminalStatuses.includes(report.status)) return report
    await new Promise((resolve) => setTimeout(resolve, 2500))
  }
  return null
}
// Re-arms the report for an upload that happened in an earlier visit: wait for the
// extraction to finish (the watcher below starts the run), or adopt a run that is
// already in flight instead of creating a duplicate report.
async function resumeReportIntent() {
  const workspaceId = store.id
  if (!workspaceId || store.fixtureMode) return
  const intent = readReportIntent(workspaceId)
  if (!intent) return
  if (Number(intent.attempts || 0) >= 2) {
    clearReportIntent(workspaceId)
    store.connectionNotice = 'The analysis report stopped twice. Press GENERATE REPORT to try again.'
    return
  }
  if (intent.reportId) {
    const current = await attempt(() => workbenchApi.getReport(workspaceId, intent.reportId))
    if (current?.status === 'completed') {
      await attempt(() => store.readReport(intent.reportId))
      resultTab.value = 'report'
      clearReportIntent(workspaceId)
      return
    }
    if (current || isWorkbenchReportRunning(workspaceId)) {
      store.connectionNotice = 'The analysis report is still running; it continues independently of this page.'
      const settled = await waitForReportRun(intent.reportId)
      if (store.id !== workspaceId) return
      if (settled?.status === 'completed') {
        await attempt(() => store.readReport(intent.reportId))
        resultTab.value = 'report'
        clearReportIntent(workspaceId)
        return
      }
    }
    if (isWorkbenchReportRunning(workspaceId)) return
    writeReportIntent(workspaceId, { reportId: '' })
  }
  pendingSubmittedAnalysis.value = { workspaceId }
  store.connectionNotice = 'Finishing the analysis report for the uploaded paper…'
}
onMounted(async () => {
  window.addEventListener('beforeunload', beforeUnload)
  if (['1', 'contract'].includes(route.query.fixture)) { store.loadFixture(route.query.fixture); resultTab.value = 'report'; return }
  let lastId = ''
  try { lastId = window.localStorage.getItem(LAST_WORKSPACE_KEY) || '' } catch { /* Server list is still available. */ }
  const workspaceId = typeof route.query.workspace === 'string' ? route.query.workspace : lastId
  if (workspaceId && (!store.id || store.id !== workspaceId)) await attempt(() => store.open(workspaceId))
  if (store.id && !store.fixtureMode) {
    // Resume observing saved Reader references, never resubmit an extraction.
    await Promise.all(store.materials.filter((m) => m.kind === 'paper').map((m) => reader.track(m.id, m.source.submission_id)))
    const latest = store.reports.find((item) => item.status === 'completed') || store.reports[0]
    const reportId = typeof route.query.report === 'string' ? route.query.report : latest?.id || latest?.report_id
    if (reportId) await attempt(async () => {
      const report = await store.readReport(reportId)
      if (report?.input_snapshot?.question) store.question = report.input_snapshot.question
      if (report?.status === 'completed' && !resultTabs.includes(route.query.tab)) resultTab.value = 'report'
    })
    // Resume without blocking the rest of the page: a pending extraction may take
    // minutes and the user should keep their materials and tabs available.
    void resumeReportIntent()
  }
})
onBeforeUnmount(() => {
  disposed = true
  networkGeneration += 1
  sourceGeneration += 1
  window.removeEventListener('beforeunload', beforeUnload)
  // Never cancel the report stream here: it keeps running while the user is away.
  assistantRef.value?.cancel()
  pdfBlob.value = null
})
</script>

<style scoped>
.workbench-page { padding: 24px; background: #f3f6f5; color: #213b35; }
.workbench-header { display: flex; align-items: center; justify-content: space-between; gap: 20px; margin-bottom: 20px; flex-wrap: wrap; }
.workbench-heading { flex: 1 1 360px; min-width: 0; }
.workspace-title { width: 100%; min-width: 0; font-size: clamp(20px, 2vw, 24px); font-weight: 650; }
.workspace-title :deep(.q-field__control), .workspace-title :deep(.q-field__native) { min-width: 0; }
.workbench-grid { display: flex; align-items: stretch; gap: 16px; height: calc(100vh - 380px); min-height: 420px; }
.workbench-grid.association-expanded { height: calc(100vh - 170px); min-height: 820px; }
.material-column { display: flex; flex-direction: column; flex: 0 0 300px; min-width: 0; overflow: hidden; }
.material-column :deep(.material-panel) { flex: 1; min-height: 120px; overflow: auto; }
.material-column :deep(.sequence-shelf) { flex: 0 0 auto; max-height: 54%; overflow: auto; }
.result-column { display: flex; flex-direction: column; flex: 1; min-width: 0; background: white; border: 1px solid #dfe8e3; border-radius: 16px; overflow: hidden; }
.assistant-column { display: flex; flex: 0 0 clamp(320px, 27vw, 380px); min-width: 0; height: 100%; padding: 16px; background: white; border: 1px solid #dfe8e3; border-radius: 16px; overflow: hidden; }
.assistant-column :deep(.workbench-assistant) { min-height: 0; }
.evidence-column { flex: 0 0 330px; min-width: 0; background: white; border: 1px solid #dfe8e3; border-radius: 16px; padding: 16px; max-height: 80vh; overflow: auto; }
.result-toolbar { display: flex; align-items: center; justify-content: space-between; gap: 12px; padding: 12px; border-bottom: 1px solid #e7ece9; flex-wrap: wrap; }
.history-select { width: 230px; }
.result-body { padding: 22px; flex: 1; overflow: auto; }
h1 { font-size: 26px; line-height: 1.5; }
h2 { font-size: 20px; line-height: 1.4; margin: 0 0 12px; }
.empty-workspace, .report-empty { padding: 50px 20px; text-align: center; }
.raw-content { white-space: pre-wrap; overflow-wrap: anywhere; background: #f6f8f7; padding: 16px; border-radius: 10px; max-height: 520px; overflow: auto; }
.raw-table-scroll { max-height: 520px; overflow: auto; }
.raw-table { border-collapse: collapse; width: 100%; font-size: 13px; }
.raw-table th, .raw-table td { border: 1px solid #dfe8e3; padding: 8px; text-align: left; min-width: 80px; white-space: pre-wrap; }
.source-highlight { background: #e0f2f1; outline: 2px solid #268575; outline-offset: -2px; }
.request-bar { background: white; border: 1px solid #dfe8e3; border-radius: 16px; margin-top: 16px; padding: 16px; }
.selection-tags { display: flex; align-items: center; flex-wrap: wrap; gap: 4px; margin-bottom: 12px; }
.selection-tags :deep(.q-chip__content) { max-width: 330px; overflow: hidden; text-overflow: ellipsis; }
.request-actions { display: flex; flex-direction: column; gap: 10px; }
.request-actions > .q-field { width: 100%; }
.request-controls { display: flex; align-items: center; justify-content: flex-end; flex-wrap: wrap; gap: 10px; }
.request-controls .q-chip { margin-right: auto; }
.drop-active { background: #e4f4ed; outline: 2px dashed #268575; }
.snapshot-card { width: 620px; max-width: 94vw; }
.sources-dialog { width: 820px; max-width: 94vw; }
.sources-dialog :deep(.q-item__label--caption) { white-space: pre-wrap; overflow-wrap: anywhere; }
.workbench-mobile-toggle { display: none; }
@media (max-width: 1300px) {
  .evidence-column { position: fixed; z-index: 2400; right: 12px; top: 75px; bottom: 12px; width: min(380px, calc(100vw - 24px)); box-shadow: 0 10px 45px #203c3430; max-height: none; }
}
@media (max-width: 1150px) {
  .workbench-page { padding: 12px; }
  .workbench-mobile-toggle { display: inline-flex; }
  .material-column { display: none; }
  .material-column.mobile-open { display: flex; position: fixed; z-index: 2300; left: 12px; top: 75px; bottom: 12px; width: min(350px, calc(100vw - 24px)); background: white; border-radius: 14px; padding: 12px; box-shadow: 0 10px 45px #203c3430; }
}
@media (max-width: 800px) {
  .request-bar { padding: 12px; }
  .request-controls { justify-content: flex-start; }
  .request-controls .q-chip { flex-basis: 100%; margin-right: 0; }
  .result-body { padding: 14px; }
  .workbench-grid, .workbench-grid.association-expanded { height: auto; min-height: 0; }
  .workbench-grid { flex-wrap: wrap; }
  .result-column { flex: 1 1 100%; min-height: 560px; }
  .assistant-column { flex: 1 1 100%; height: 560px; }
}
</style>
