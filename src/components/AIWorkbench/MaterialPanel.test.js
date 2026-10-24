import { readFileSync } from 'node:fs'
import { describe, expect, it, vi } from 'vitest'
import { compileScript, compileTemplate, parse } from '@vue/compiler-sfc'
import * as Vue from 'vue'
import * as helpers from './materialImport.js'

// Exercise the SFC setup without a browser, network calls or mounting the real uploader.
const source = readFileSync(new URL('./MaterialPanel.vue', import.meta.url), 'utf8')
const { descriptor } = parse(source)
const compiled = compileScript(descriptor, { id: 'material-panel-test' })
const script = compiled.content
  .replace(/import \{([^}]+)\} from 'vue'/, 'const {$1} = Vue')
  .replace(/import AIArticleSearchUploader from '[^']+'/, 'const AIArticleSearchUploader = {}')
  .replace(/import ReadingProgress from '[^']+'/, 'const ReadingProgress = {}')
  .replace(/import \{([^}]+)\} from '\.\/materialImport.js'/, 'const {$1} = helpers')
  .replace('export default', 'return')
const component = new Function('Vue', 'helpers', script)(Vue, helpers)
function setup(overrides = {}) {
  const props = Vue.reactive({
    materials: [],
    requests: [],
    selection: { material_ids: [], request_ids: [] },
    viewingId: '',
    readerTasks: {},
    disabled: false,
    fixtureMode: false,
    submitImport: vi.fn().mockResolvedValue({}),
    ...overrides,
  })
  const emit = vi.fn()
  return { props, emit, state: component.setup(props, { expose: () => {}, emit }) }
}

describe('MaterialPanel local interactions', () => {
  it('compiles its template and declares the requested event surface', () => {
    expect(
      compileTemplate({
        source: descriptor.template.content,
        filename: 'MaterialPanel.vue',
        id: 'test',
        compilerOptions: { bindingMetadata: compiled.bindings },
      }).errors,
    ).toEqual([])
    expect(component.emits).toEqual([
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
  })

  it('stages, replaces and removes PDFs without submitting or closing the dialog', () => {
    const { state, props, emit } = setup()
    state.openAdd()
    state.rememberPdf({ name: 'first.pdf' })
    state.rememberPdf({ name: 'second.pdf' })
    expect(state.latestPdfFile.value.name).toBe('second.pdf')
    expect(state.addDialog.value).toBe(true)
    expect(props.submitImport).not.toHaveBeenCalled()
    expect(emit).not.toHaveBeenCalled()
    state.rememberPdf(null)
    expect(state.latestPdfFile.value).toBe(null)
  })

  it('submits the PDF once and closes after acceptance', async () => {
    let accept
    const submitImport = vi.fn(() => new Promise(resolve => { accept = resolve }))
    const { state } = setup({ submitImport })
    state.openAdd()
    const file = { name: 'paper.pdf' }
    state.rememberPdf(file)
    const submission = state.submitMaterials()
    await state.submitMaterials()
    expect(submitImport).toHaveBeenCalledTimes(1)
    expect(submitImport.mock.calls[0][0]).toMatchObject({ file })
    expect(state.addDialog.value).toBe(true)
    state.rememberPdf({ name: 'other.pdf' })
    expect(state.latestPdfFile.value).toBe(file)
    accept()
    await submission
    expect(state.addDialog.value).toBe(false)
  })

  it('retains the file and the same draft receipt for a failed submission retry', async () => {
    const submitImport = vi.fn().mockRejectedValueOnce(new Error('Save failed')).mockResolvedValueOnce({})
    const { state } = setup({ submitImport })
    state.openAdd()
    const file = { name: 'paper.pdf' }
    state.rememberPdf(file)
    await state.submitMaterials()
    expect(state.addDialog.value).toBe(true)
    expect(state.latestPdfFile.value).toBe(file)
    expect(state.dialogError.value).toBe('Save failed')
    await state.submitMaterials()
    expect(submitImport.mock.calls[0][0]).toBe(submitImport.mock.calls[1][0])
    expect(state.addDialog.value).toBe(false)
  })

  it('requires a PDF and rejects empty or disabled submissions', async () => {
    const { state, props } = setup()
    await state.submitMaterials()
    expect(props.submitImport).not.toHaveBeenCalled()
    state.rememberPdf({ name: 'paper.pdf' })
    await state.submitMaterials()
    expect(props.submitImport).toHaveBeenLastCalledWith(expect.objectContaining({ file: { name: 'paper.pdf' } }))
    props.submitImport.mockClear()
    props.disabled = true
    await state.submitMaterials()
    expect(props.submitImport).not.toHaveBeenCalled()
  })

  it('treats reviewed as terminal while retaining its completed submission', () => {
    const task = { status: 'reviewed', completedSubmissionId: 42, result: { entries: [] } }
    const { state, props } = setup({ readerTasks: { m1: task } })
    expect(state.isActiveTask('m1')).toBe(false)
    expect(props.readerTasks.m1.completedSubmissionId).toBe(42)
    expect(props.readerTasks.m1.result).toEqual({ entries: [] })
    expect(state.isActiveTask('missing')).toBe(false)
    props.readerTasks.m1.status = 'running'
    expect(state.isActiveTask('m1')).toBe(true)
  })

  it('edits title and requests via events without mutating props or changing selection', () => {
    const material = { id: 'm1', title: 'Before' }
    const { state, props, emit } = setup({ materials: [material] })
    state.openEdit('title', material)
    state.editText.value = 'After'
    state.applyEdit()
    expect(emit).toHaveBeenCalledWith('update-material', 'm1', { title: 'After' })
    expect(material.title).toBe('Before')
    state.openEdit('add-request', material)
    state.editText.value = 'Compare this sequence'
    state.applyEdit()
    expect(emit).toHaveBeenCalledWith('add-request', 'm1', 'Compare this sequence')
    state.openEdit('request', { id: 'r1', text: 'Old request' })
    state.editText.value = 'New request'
    state.applyEdit()
    expect(emit).toHaveBeenCalledWith('update-request', 'r1', 'New request')
    expect(props.selection).toEqual({ material_ids: [], request_ids: [] })
    expect(emit.mock.calls.some(([name]) => name.startsWith('select-') || name === 'view')).toBe(
      false,
    )
  })

  it('edits mappings immutably and preserves all source cells', () => {
    const material = { id: 'm1', kind: 'table', source: helpers.parseDelimited('dose,unit\n0,ng') }
    const { state, emit } = setup({ materials: [material] })
    state.openMappings(material)
    state.mappingEntries.value = [{ field: 'dosage', column: 1 }]
    state.applyEdit()
    const [, id, patch] = emit.mock.calls[0]
    expect(id).toBe('m1')
    expect(patch.source.column_mapping).toEqual({ dosage: 1 })
    expect(patch.source.rows).toEqual(material.source.rows)
    expect(material.source.column_mapping).toEqual({})
  })

  it.each(['text', 'sequence'])(
    'edits %s source with a source-only patch preserving metadata and original input',
    (kind) => {
      const material = {
        id: 'm1',
        kind,
        title: 'Stable title',
        source: {
          format: kind === 'sequence' ? 'fasta' : 'text',
          raw_text: 'old',
          label: 'user-provided',
        },
      }
      const { state, props, emit } = setup({ materials: [material] })
      state.openEdit('source', material)
      expect(state.editText.value).toBe('old')
      expect(state.editFormat.value).toBe(material.source.format)
      const rawText = kind === 'sequence' ? '>new\r\n aCgU n \r\n' : ' Text 2 ng/µL \r\n'
      state.editText.value = rawText
      state.applyEdit()
      expect(emit).toHaveBeenCalledExactlyOnceWith('update-material', 'm1', {
        source: { ...material.source, raw_text: rawText },
      })
      expect(material.source.raw_text).toBe('old')
      expect(props.selection).toEqual({ material_ids: [], request_ids: [] })
      expect(state.editDialog.value).toBe(false)
    },
  )

  it('validates source edits and respects disabled state', () => {
    const material = { id: 'm1', kind: 'sequence', source: { format: 'text', raw_text: 'ACGU' } }
    const { state, props, emit } = setup({ materials: [material] })
    state.openEdit('source', material)
    state.editText.value = ' '
    state.applyEdit()
    expect(emit).toHaveBeenCalledWith('error', expect.any(String))
    expect(state.editDialog.value).toBe(true)
    emit.mockClear()
    state.editText.value = '>changed\nUUT'
    state.editFormat.value = 'fasta'
    props.disabled = true
    state.applyEdit()
    expect(emit).not.toHaveBeenCalled()
    props.disabled = false
    state.applyEdit()
    expect(emit).toHaveBeenCalledWith('update-material', 'm1', {
      source: { format: 'fasta', raw_text: '>changed\nUUT' },
    })
    expect(state.kindLabel('sequence')).toBe('Sequence')
  })

  it('starts a new empty draft when the dialog is reopened', () => {
    const { state } = setup()
    state.openAdd()
    state.rememberPdf({ name: 'old.pdf' })
    state.addDialog.value = false
    state.openAdd()
    expect(state.latestPdfFile.value).toBe(null)
  })
})
